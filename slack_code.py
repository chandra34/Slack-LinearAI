# slack_events.py
import os
import re
import asyncio
import time
import difflib
from linear_Client import get_linear_client, get_top_linear_tasks, close_linear_task, create_linear_task
from ai_service import generate_draft_with_ai, suggest_tags_with_ai
from slack_sdk.socket_mode.request import SocketModeRequest
from slack_sdk.socket_mode.response import SocketModeResponse
from dotenv import load_dotenv
load_dotenv()
SLACK_CHANNEL_ID = os.environ.get("SLACK_CHANNEL_ID")
conversation_states = {}

INACTIVITY_TIMEOUT = 600  
INACTIVITY_CHECK_INTERVAL = 60  

async def start_inactivity_monitor(web_client):
    while True:
        now = time.time()
        for thread_ts, state in list(conversation_states.items()):
            if state.get("stage") == "brain_dump":
                last_activity = state.get("last_activity", now)
                if now - last_activity > INACTIVITY_TIMEOUT and not state.get("reminder_sent"):
                    await web_client.chat_postMessage(
                        channel=SLACK_CHANNEL_ID,
                        thread_ts=thread_ts,
                        text="⏰ Just a nudge! Don't forget to finish your brain dump for this post idea."
                    )
                    state["reminder_sent"] = True
        await asyncio.sleep(INACTIVITY_CHECK_INTERVAL)

async def send_daily_prompt(web_client):
    linear = get_linear_client()
    tasks = get_top_linear_tasks(linear)
    blocks = [
        {"type": "section", "text": {"type": "mrkdwn", "text": "*Time to create! Which post idea do you want to work on?*"}},
        {"type": "divider"}
    ]
    for task in tasks:
        print(f"[DEBUG] Sending task: {task.title} (id: {task.id})")
        blocks.append({
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"*{task.title}*"},
            "accessory": {"type": "button", "text": {"type": "plain_text", "text": "Select"}, "action_id": "select_idea", "value": task.id}
        })
    blocks.extend([
        {"type": "divider"},
        {"type": "actions", "elements": [{"type": "button", "text": {"type": "plain_text", "text": "✨ Create New Idea"}, "action_id": "create_new_idea", "style": "primary"}]}
    ])
    await web_client.chat_postMessage(channel=SLACK_CHANNEL_ID, blocks=blocks, text="Choose a post idea to start.")

def get_current_timestamp():
    return int(time.time())

def update_state_status(state, new_stage):
    timestamp = get_current_timestamp()
    if "status_history" not in state:
        state["status_history"] = []
    state["status_history"].append({"stage": new_stage, "timestamp": timestamp})
    state["stage"] = new_stage
    state["last_activity"] = timestamp
    if new_stage == "brain_dump":
        state["reminder_sent"] = False

async def process(client, req: SocketModeRequest):
    if req.type == "events_api":
        response = SocketModeResponse(envelope_id=req.envelope_id)
        await client.send_socket_mode_response(response)
        event = req.payload.get("event", {})
        # Handle app_mention event
        if event.get("type") == "app_mention":
            text = event.get("text", "")
            if "start daily" in text.lower():
                linear = get_linear_client()
                tasks = get_top_linear_tasks(linear)
                blocks = [
                    {"type": "section", "text": {"type": "mrkdwn", "text": "*Time to create! Which post idea do you want to work on?*"}},
                    {"type": "divider"}
                ]
                for task in tasks:
                    blocks.append({
                        "type": "section",
                        "text": {"type": "mrkdwn", "text": f"*{task.title}*"},
                        "accessory": {"type": "button", "text": {"type": "plain_text", "text": "Select"}, "action_id": "select_idea", "value": task.id}
                    })
                blocks.extend([
                    {"type": "divider"},
                    {"type": "actions", "elements": [{"type": "button", "text": {"type": "plain_text", "text": "✨ Create New Idea"}, "action_id": "create_new_idea", "style": "primary"}]}
                ])
                await client.web_client.chat_postMessage(channel=SLACK_CHANNEL_ID, blocks=blocks, text="Choose a post idea to start.")

        # Handle message events for workflow
        if event.get("type") == "message" and "bot_id" not in event:
            thread_ts = event.get("thread_ts") or event.get("ts")
            user_input = event.get("text", "")
            channel = event.get("channel")
            message_ts = event.get("ts")  # Unique message timestamp
            
            print(f"[DEBUG] === MESSAGE RECEIVED ===")
            print(f"[DEBUG] Message TS: {message_ts}")
            print(f"[DEBUG] User input: '{user_input}'")
            print(f"[DEBUG] Thread TS: {thread_ts}")
            print(f"[DEBUG] Channel: {channel}")
            print(f"[DEBUG] Available states: {list(conversation_states.keys())}")
            
            # Initialize processed messages set if it doesn't exist
            if not hasattr(process, 'processed_messages'):
                process.processed_messages = set()
            
            # Check if this message was already processed
            if message_ts in process.processed_messages:
                print(f"[DEBUG] Message {message_ts} already processed, skipping")
                return
            
            # Mark this message as processed
            process.processed_messages.add(message_ts)
            
            # Add a small delay to prevent immediate processing
            await asyncio.sleep(2)
            
            # Check if we have a valid thread and state
            # For creating_idea stage, we need to handle both thread_ts and message_ts
            state_found = False
            if thread_ts and thread_ts in conversation_states:
                state = conversation_states[thread_ts]
                state_found = True
                print(f"[DEBUG] Found state using thread_ts: {thread_ts}")
            elif message_ts in conversation_states:
                # Fallback: check if message_ts itself is a state key (for new threads)
                state = conversation_states[message_ts]
                state_found = True
                print(f"[DEBUG] Found state using message_ts: {message_ts}")
            
            if state_found:
                print(f"[DEBUG] Thread is at stage: {state['stage']}")
                
                # Brain dump stage
                if state["stage"] == "brain_dump":
                    print(f"[DEBUG] Processing brain_dump stage with input: '{user_input}'")
                    
                    # Check for transition command
                    if re.search(r"(done dump|start drafting)", user_input, re.IGNORECASE):
                        print(f"[DEBUG] Transitioning from brain_dump to drafting_questions")
                        state["stage"] = "drafting_questions"
                        state["last_activity"] = get_current_timestamp()
                        
                        # Add delay before sending response
                        await asyncio.sleep(5)
                        
                        await client.web_client.chat_postMessage(
                            channel=channel,
                            thread_ts=thread_ts,
                            text="*Brain dump complete!* What should be the tone? (e.g., funny, serious, professional)"
                        )
                    else:
                        # Add to brain dump
                        state["dump"] += user_input + "\n"
                        state["last_activity"] = get_current_timestamp()
                        print(f"[DEBUG] Added to brain dump: '{user_input}'")
                        
                        # Add delay before sending response
                        await asyncio.sleep(5)
                        
                        await client.web_client.chat_postMessage(
                            channel=channel,
                            thread_ts=thread_ts,
                            text=f"✅ Added to brain dump. Type 'done dump' when you're ready to move to the next step."
                        )
                
                # Creating idea stage
                elif state["stage"] == "creating_idea":
                    print(f"[DEBUG] === PROCESSING CREATING_IDEA STAGE ===")
                    print(f"[DEBUG] User input: '{user_input}'")
                    print(f"[DEBUG] Thread TS: {thread_ts}")
                    print(f"[DEBUG] Message TS: {message_ts}")
                    print(f"[DEBUG] Available states: {list(conversation_states.keys())}")
                    
                    # Check if this is a command that should trigger stage transition, not task creation
                    if re.search(r"(done dump|start drafting|@slack_agent)", user_input, re.IGNORECASE):
                        print(f"[DEBUG] Ignoring command '{user_input}' in creating_idea stage")
                        return
                    
                    # Guard against blank titles
                    if not user_input.strip():
                        await asyncio.sleep(5)
                        await client.web_client.chat_postMessage(
                            channel=channel,
                            thread_ts=thread_ts,
                            text="🚫 The title can't be empty. Please enter a valid title for your new post idea."
                        )
                        return
                    
                    # Create Linear task
                    try:
                        print(f"[DEBUG] Creating Linear task with title: '{user_input}'")
                        linear = get_linear_client()
                        new_task = await create_linear_task(linear, user_input)
                        state["issue_id"] = new_task.id
                        state["stage"] = "brain_dump"
                        state["last_activity"] = get_current_timestamp()
                        
                        await asyncio.sleep(5)
                        
                        await client.web_client.chat_postMessage(
                            channel=channel,
                            thread_ts=thread_ts,
                            text=f"*Perfect! Created a new Linear task: '{user_input}'* ✅\n\nNow let's start the Brain Dump for this idea. 🧠\nDump all your raw thoughts below."
                        )
                    except Exception as e:
                        await asyncio.sleep(5)
                        await client.web_client.chat_postMessage(
                            channel=channel,
                            thread_ts=thread_ts,
                            text=f"Sorry, I had trouble creating the Linear task: {e}"
                        )
                        del conversation_states[thread_ts]
                
                # Drafting questions stage
                elif state["stage"] == "drafting_questions":
                    print(f"[DEBUG] Processing drafting_questions stage with input: '{user_input}'")
                    
                    # Ask tone
                    if "tone" not in state:
                        state["tone"] = user_input
                        state["last_activity"] = get_current_timestamp()
                        print(f"[DEBUG] Set tone to: '{user_input}'")
                        
                        await asyncio.sleep(5)
                        
                        await client.web_client.chat_postMessage(
                            channel=channel,
                            thread_ts=thread_ts,
                            text="What should be the Call to Action (CTA) for this post?"
                        )
                    
                    # Ask CTA
                    elif "cta" not in state:
                        state["cta"] = user_input
                        state["last_activity"] = get_current_timestamp()
                        print(f"[DEBUG] Set CTA to: '{user_input}'")
                        
                        prompt_for_tags = f"Brain dump: {state['dump']}\nTone: {state['tone']}\nCTA: {state['cta']}"
                        
                        await asyncio.sleep(5)
                        
                        await client.web_client.chat_postMessage(
                            channel=channel,
                            thread_ts=thread_ts,
                            text="Suggesting relevant tags for your post... 🏷️"
                        )
                        
                        tags = await suggest_tags_with_ai(prompt_for_tags)
                        state["tags"] = tags
                        
                        await asyncio.sleep(5)
                        
                        await client.web_client.chat_postMessage(
                            channel=channel,
                            thread_ts=thread_ts,
                            text=f"Here are some suggested tags: {tags}\n\nType 'ok' to generate the first draft, or suggest your own tags."
                        )
                    
                    # Confirm tags and proceed to draft
                    elif "final_tags" not in state:
                        if user_input.strip().lower() == "ok":
                            state["final_tags"] = state["tags"]
                        else:
                            state["final_tags"] = user_input
                        
                        state["last_activity"] = get_current_timestamp()
                        print(f"[DEBUG] Set final tags to: '{state['final_tags']}'")
                        
                        state["stage"] = "drafting"
                        prompt = f"Create a LinkedIn post with a {state['tone']} tone and the following call to action: {state['cta']}. Use these tags: {state['final_tags']}.\n\nBrain dump:\n{state['dump']}"
                        
                        await asyncio.sleep(5)
                        
                        await client.web_client.chat_postMessage(
                            channel=channel,
                            thread_ts=thread_ts,
                            text="*Got it. Generating the first draft...* ⏳"
                        )
                        
                        draft = await generate_draft_with_ai(prompt)
                        state["draft"] = draft
                        state["stage"] = "revision"
                        state["last_activity"] = get_current_timestamp()
                        
                        await asyncio.sleep(5)
                        
                        await client.web_client.chat_postMessage(
                            channel=channel,
                            thread_ts=thread_ts,
                            text=f"*Here's the first draft:*\n\n---\n{draft}\n\n---\n\nWhat do you think? Give me feedback or say 'Mark done' to approve."
                        )
                
                # Revision stage
                elif state["stage"] == "revision":
                    print(f"[DEBUG] Processing revision stage with input: '{user_input}'")
                    
                    # Check if user wants to trigger revision or just mark done
                    if re.search(r"(I'm happy|mark done)", user_input, re.IGNORECASE):
                        # Handle finalization
                        state["stage"] = "finalized"
                        state["last_activity"] = get_current_timestamp()
                        
                        try:
                            print(f"[DEBUG] === FINALIZATION TRIGGERED ===")
                            print(f"[DEBUG] thread_ts: {thread_ts}")
                            print(f"[DEBUG] state keys: {list(conversation_states.keys())}")
                            print(f"[DEBUG] issue_id: {state.get('issue_id')}")
                            print(f"[DEBUG] draft length: {len(state.get('draft', ''))}")
                            
                            # Validate issue_id exists
                            if not state.get('issue_id'):
                                raise Exception("No issue_id found in state")
                            
                            linear = get_linear_client()
                            await close_linear_task(linear, state["issue_id"], state["draft"])
                            
                            await asyncio.sleep(5)
                            
                            await client.web_client.chat_postMessage(
                                channel=channel,
                                thread_ts=thread_ts,
                                text="*Excellent!* The final draft has been attached and the Linear task is now closed. ✅"
                            )
                            
                            await asyncio.sleep(5)
                            
                            await client.web_client.chat_postMessage(
                                channel=channel,
                                text="🎉 Another great post is ready to go! 🎉"
                            )
                            del conversation_states[thread_ts]
                        except Exception as e:
                            print(f"[ERROR] Failed to close Linear task: {e}")
                            await asyncio.sleep(5)
                            await client.web_client.chat_postMessage(
                                channel=channel,
                                thread_ts=thread_ts,
                                text=f"Sorry, I had trouble closing the Linear task: {e}"
                            )
                    
                    elif re.search(r"(revise|update|change|edit|fix|improve)", user_input, re.IGNORECASE) or len(user_input.strip()) > 20:
                        # User explicitly wants revision or provided substantial feedback
                        prompt = f"Revise this LinkedIn draft based on the user's feedback.\n\n**Current Draft:**\n{state['draft']}\n\n**User Feedback:**\n{user_input}\n\n**Revised Draft:**"
                        prev_draft = state["draft"]
                        revised_draft = await generate_draft_with_ai(prompt)
                        state["draft"] = revised_draft
                        state["last_activity"] = get_current_timestamp()
                        
                        diff = '\n'.join(difflib.unified_diff(
                            prev_draft.splitlines(),
                            revised_draft.splitlines(),
                            fromfile='Previous Draft',
                            tofile='Revised Draft',
                            lineterm=''
                        ))
                        diff_block = f"```diff\n{diff}\n```" if diff else "(No changes detected)"
                        
                        await asyncio.sleep(5)
                        
                        await client.web_client.chat_postMessage(
                            channel=channel,
                            thread_ts=thread_ts,
                            text=f"*Here is the revised draft:*\n\n---\n{revised_draft}\n\n---\n\n*Diff with previous draft:*\n{diff_block}\n\nMore changes, or 'Mark done'?"
                        )
                    
                    else:
                        # User just commented without wanting revision
                        await asyncio.sleep(5)
                        await client.web_client.chat_postMessage(
                            channel=channel,
                            thread_ts=thread_ts,
                            text=f"Thanks for your feedback! If you want me to revise the draft, just say 'revise' or provide specific changes you'd like. Otherwise, say 'Mark done' to approve the current draft."
                        )

    if req.type == "interactive":
        payload = req.payload
        if payload.get("type") == "block_actions":
            actions = payload.get("actions", [])
            for action in actions:
                if action.get("action_id") == "select_idea":
                    issue_id = action["value"]
                    thread_ts = payload["message"]["ts"]
                    now = get_current_timestamp()
                    
                    print(f"[DEBUG] === TASK SELECTED ===")
                    print(f"[DEBUG] Selected issue_id: {issue_id}")
                    print(f"[DEBUG] thread_ts: {thread_ts}")
                    
                    # Add delay before sending response
                    await asyncio.sleep(5)
                    
                    response = await client.web_client.chat_postMessage(
                        channel=payload["channel"].get("id", SLACK_CHANNEL_ID),
                        thread_ts=thread_ts,
                        text="*Great! Let's start the Brain Dump for this idea.* 🧠\nDump all your raw thoughts below."
                    )
                    # Fix: use thread_ts (original message) instead of response["ts"] (bot's reply)
                    conversation_states[thread_ts] = {
                        "stage": "brain_dump",
                        "issue_id": issue_id,
                        "dump": "",
                        "last_activity": now,
                        "reminder_sent": False
                    }
                    update_state_status(conversation_states[thread_ts], "brain_dump")
                    print(f"[DEBUG] Created state for thread {thread_ts} with stage: brain_dump")
                elif action.get("action_id") == "create_new_idea":
                    parent_ts = payload["message"]["ts"]
                    now = get_current_timestamp()

                    print(f"[DEBUG] === CREATE NEW IDEA CLICKED ===")
                    print(f"[DEBUG] Parent TS: {parent_ts}")

                    # Add delay before sending response
                    await asyncio.sleep(5)

                    # Post the bot's reply and get its ts (which becomes the new thread_ts)
                    response = await client.web_client.chat_postMessage(
                        channel=payload["channel"].get("id", SLACK_CHANNEL_ID),
                        thread_ts=parent_ts,  # Reply in thread under user's click
                        text="*Creating a new post idea!* ✨\nPlease enter the title for your new post idea:"
                    )
                    new_thread_ts = response["ts"]

                    print(f"[DEBUG] Bot response TS: {new_thread_ts}")

                    # Start new conversation state under this new thread_ts
                    conversation_states[new_thread_ts] = {
                        "stage": "creating_idea",
                        "dump": "",
                        "last_activity": now,
                        "reminder_sent": False
                    }
                    update_state_status(conversation_states[new_thread_ts], "creating_idea")
                    print(f"[DEBUG] Created state for thread {new_thread_ts} with stage: creating_idea")
                    
                    # Also store the state under the parent_ts as a fallback
                    conversation_states[parent_ts] = {
                        "stage": "creating_idea",
                        "dump": "",
                        "last_activity": now,
                        "reminder_sent": False
                    }
                    update_state_status(conversation_states[parent_ts], "creating_idea")
                    print(f"[DEBUG] Also created state for parent thread {parent_ts} with stage: creating_idea")
def register_slack_events(socket_mode_client, loop=None):
    socket_mode_client.socket_mode_request_listeners.append(process)