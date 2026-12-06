import os
import requests
from urllib.parse import urlencode
from dotenv import load_dotenv

load_dotenv()

CLIENT_ID = os.getenv("NOTION_CLIENT_ID")
CLIENT_SECRET = os.getenv("NOTION_CLIENT_SECRET")
REDIRECT_URI = os.getenv("REDIRECT_URI")

# urlencode usage and params definition was made with AI

def get_notion_auth_url(state: str):
    from auth import require_role
    require_role("user")
    params = {
        "client_id": CLIENT_ID,
        "response_type": "code",
        "owner": "user",
        "redirect_uri": REDIRECT_URI,
        "state": state,
    }
    return "https://api.notion.com/v1/oauth/authorize?" + urlencode(params)

def exchange_notion_code(code: str):
    response = requests.post(
        "https://api.notion.com/v1/oauth/token",
        auth=(CLIENT_ID, CLIENT_SECRET),
        json={
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT_URI,
        },
        timeout=15,
    )
    data = response.json()
    # Rasing exception was implemented with AI
    if not response.ok or "error" in data:
        raise Exception(data.get("error_description") or data.get("error") or response.text)
    return data