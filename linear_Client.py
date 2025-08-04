# linear_service.py
import asyncio
from linear_api import LinearIssueInput,LinearIssueUpdateInput
from dotenv import load_dotenv
import os

load_dotenv()

LINEAR_API_KEY = os.environ.get("LINEAR_API_KEY")
LINEAR_TEAM_NAME = os.environ.get("LINEAR_TEAM_NAME")

from linear_api import LinearClient


def get_linear_client():
    """Initializes and returns a Linear client."""
    return LinearClient(LINEAR_API_KEY)
    
def get_project_id_by_name(client: LinearClient, project_name: str):
    projects = client.projects.list()
    for project in projects:
        if project.name == project_name:
            return project.id
    raise Exception(f"Project '{project_name}' not found.")


# def get_top_linear_tasks(client: LinearClient):
#     project_name = os.environ.get("LINEAR_PROJECT_NAME")
#     project_id = get_project_id_by_name(client, project_name)

#     issues = client.issues.list(filter={"project": {"id": project_id}})
#     todo_issues = [issue for issue in issues if issue.state.name.lower() == "todo"][:5]

#     print(f"Total post ideas fetched from project '{project_name}': {len(todo_issues)}")
#     for issue in todo_issues:
#         print(f"- {issue.title} | State: {issue.state.name}")
#     return todo_issues

def get_top_linear_tasks(client: LinearClient):
    team_issues = client.issues.get_by_team(LINEAR_TEAM_NAME)
    print(f"Total issues fetched for team '{LINEAR_TEAM_NAME}': {len(team_issues)}")
    for issue in team_issues.values():
        print(f"- {issue.title} | State: {issue.state.name}")
    todo_issues = [issue for issue in team_issues.values() if issue.state.name == "Todo"][:5]
    return todo_issues

# async def create_linear_task(client: LinearClient, title: str):
#     project_name = os.environ.get("LINEAR_PROJECT_NAME")
#     project_id = await asyncio.to_thread(get_project_id_by_name, client, project_name)
#     team_id = await asyncio.to_thread(client.teams.get_id_by_name, LINEAR_TEAM_NAME)
#     states = await asyncio.to_thread(client.teams.get_states, team_id)
#     todo_state = next((s for s in states if s.name.lower() == "todo"), None)
#     if not todo_state:
#         raise Exception("Could not find 'Todo' state")
#     issue_input = LinearIssueInput(
#         title=title,
#         description="New post idea from Slack.",
#         teamName=LINEAR_TEAM_NAME,
#         stateId=todo_state.id,
#         projectId=project_id 
#     )
#     new_issue = await asyncio.to_thread(client.issues.create, issue_input)
#     return new_issue

async def create_linear_task(client: LinearClient, title: str):
    team_id = await asyncio.to_thread(client.teams.get_id_by_name, LINEAR_TEAM_NAME)
    states = await asyncio.to_thread(client.teams.get_states, team_id)
    todo_state = next((s for s in states if s.name.lower() == "todo"), None)
    if not todo_state:
        raise Exception("Could not find 'Todo' state")

    issue_input = LinearIssueInput(
        title=title,
        description="New post idea from Slack.",
        teamName=LINEAR_TEAM_NAME,
        stateId=todo_state.id  # Explicitly assign to Todo
    )
    new_issue = await asyncio.to_thread(client.issues.create, issue_input)
    return new_issue



async def close_linear_task(client: LinearClient, issue_id: str, final_draft: str):
    """
    Updates a Linear issue's description and moves it to the "Done" state.
    """
    try:
        print(f"[DEBUG] === CLOSING LINEAR TASK ===")
        print(f"[DEBUG] Issue ID: {issue_id}")
        print(f"[DEBUG] Team: {LINEAR_TEAM_NAME}")
        print(f"[DEBUG] Final draft length: {len(final_draft)} characters")
        
        team_id = await asyncio.to_thread(client.teams.get_id_by_name, LINEAR_TEAM_NAME)
        states = await asyncio.to_thread(client.teams.get_states, team_id)
        
        # Debug: Print all available states
        print(f"[DEBUG] Available states for team '{LINEAR_TEAM_NAME}':")
        for state in states:
            print(f"[DEBUG]   - {state.name} (ID: {state.id})")
        
        # Try multiple possible "done" state names
        done_state = None
        possible_done_names = ["done", "Done", "DONE", "Complete", "complete", "Completed", "completed", "Closed", "closed", "Finished", "finished"]
        
        for state in states:
            if state.name.lower() in [name.lower() for name in possible_done_names]:
                done_state = state
                print(f"[DEBUG] Found done state: {state.name} (ID: {state.id})")
                break
        
        if not done_state:
            print(f"[ERROR] Could not find any 'done' state. Available states: {[s.name for s in states]}")
            # Try to use the last state in the list (often the "done" state)
            if states:
                done_state = states[-1]
                print(f"[DEBUG] Using last state as done: {done_state.name} (ID: {done_state.id})")
            else:
                raise Exception(f"Could not find any 'done' state for the {LINEAR_TEAM_NAME} team. Available states: {[s.name for s in states]}")

        print(f"[DEBUG] Updating issue {issue_id} to state: {done_state.name} ({done_state.id})")

        update_payload = LinearIssueUpdateInput(
            description=final_draft,
            stateId=done_state.id
        )
        
        # Update the issue (ONLY state change, no comment)
        print(f"[DEBUG] Calling Linear API to update issue state...")
        await asyncio.to_thread(client.issues.update, issue_id, update_payload)
        
        # Refetch the updated issue to confirm state
        refetched_issue = await asyncio.to_thread(client.issues.get, issue_id)
        print(f"[DEBUG] Confirmed state: {refetched_issue.state.name}")
        print(f"[DEBUG] Successfully closed issue {issue_id} to {done_state.name} state.")

    except Exception as e:
        print(f"[ERROR] Failed to close issue {issue_id}: {e}")
        raise e
import asyncio

async def test():
    client = get_linear_client()
    m = await get_top_linear_tasks(client)
    print(m)

async def test_states():
    """Test function to debug Linear states"""
    client = get_linear_client()
    try:
        team_id = await asyncio.to_thread(client.teams.get_id_by_name, LINEAR_TEAM_NAME)
        states = await asyncio.to_thread(client.teams.get_states, team_id)
        
        print(f"\n=== LINEAR STATES DEBUG ===")
        print(f"Team: {LINEAR_TEAM_NAME}")
        print(f"Team ID: {team_id}")
        print(f"Available states:")
        for i, state in enumerate(states):
            print(f"  {i+1}. {state.name} (ID: {state.id})")
        
        # Check for done states
        done_states = [s for s in states if s.name.lower() in ["done", "complete", "completed", "closed", "finished"]]
        if done_states:
            print(f"\nFound done states: {[s.name for s in done_states]}")
        else:
            print(f"\nNo done states found!")
            print(f"Last state (often the done state): {states[-1].name if states else 'No states'}")
            
    except Exception as e:
        print(f"Error in test_states: {e}")

if __name__ == "__main__":
    asyncio.run(test())
    asyncio.run(test_states())
