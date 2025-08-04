# ai_service.py
import logging
import os
from dotenv import load_dotenv
from anthropic import AsyncAnthropic

load_dotenv()

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")

client = AsyncAnthropic(api_key=ANTHROPIC_API_KEY)

async def generate_draft_with_ai(prompt: str) -> str:
    """Uses Claude to generate a draft."""
    try:
        response = await client.messages.create(
            model="claude-3-opus-20240229",
            max_tokens=600,
            messages=[
                {"role": "user", "content": f"You are an expert LinkedIn content creator. {prompt}"}
            ]
        )
        # Claude returns a list of content blocks; join text blocks
        if hasattr(response, 'content'):
            return ''.join(block.text for block in response.content if hasattr(block, 'text')).strip()
        return str(response)
    except Exception as e:
        logging.error(f"Error calling Claude: {e}")
        return "Sorry, I couldn't generate a draft at this moment."

async def suggest_tags_with_ai(text: str) -> str:
    """Uses Claude to suggest relevant tags for a LinkedIn post."""
    try:
        response = await client.messages.create(
            model="claude-3-opus-20240229",
            max_tokens=256,
            messages=[
                {"role": "user", "content": "You are an expert LinkedIn content creator. Suggest 5 relevant hashtags for the following post content. Only return a comma-separated list of hashtags, no explanations. " + text}
            ]
        )
        if hasattr(response, 'content'):
            return ''.join(block.text for block in response.content if hasattr(block, 'text')).strip()
        return str(response)
    except Exception as e:
        logging.error(f"Error calling Claude for tag suggestion: {e}")
        return ""