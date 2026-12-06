import os
import requests
from urllib.parse import urlencode
from dotenv import load_dotenv
import storage

load_dotenv()

CLIENT_ID = os.getenv("CLIENT_ID")
CLIENT_SECRET = os.getenv("CLIENT_SECRET")
REDIRECT_URI = os.getenv("REDIRECT_URI")

def get_github_auth_url(state: str):
    from auth import require_role
    require_role("user")
    params = {
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "state": state,
    }

    return ("https://github.com/login/oauth/authorize?" + urlencode(params))


def exchange_code_for_token(code: str):

    response = requests.post(
        "https://github.com/login/oauth/access_token",
        headers={"Accept": "application/json"},
        data={
            "client_id": CLIENT_ID,
            "client_secret": CLIENT_SECRET,
            "code": code,
            "redirect_uri": REDIRECT_URI
        },
        timeout=15
    )

    response.raise_for_status()

    data = response.json()

    if "error" in data:
        raise Exception(data.get("error_description", data["error"]))

    return data


def user_info(token: str):

    response = requests.get(
        "https://api.github.com/user",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json"
        },
        timeout=15
    )

    response.raise_for_status()

    return response.json()

def list_repositories(token: str):
    repos = []
    page = 1

    while True:
        response = requests.get(
            "https://api.github.com/user/repos",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2026-03-10",
            },
            params={
                "visibility": "all",
                "per_page": 100,
                "page": page,
            },
            timeout=15,
        )

        response.raise_for_status()
        data = response.json()

        repos.extend(repo["name"] for repo in data)

        if len(data) < 100:
            break

        page += 1

    return sorted(repos)

def list_files(email: str, token: str, repo: str):
    gh_data = storage.get_github_token(email) if email else None
    response = requests.get(
        f"https://api.github.com/repos/{gh_data['github_login']}/{repo}/git/trees/HEAD",
        params={"recursive": "1"},
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2026-03-10",
        },
        timeout=15
    )
    response.raise_for_status()
    return [item["path"] for item in response.json()["tree"] if item["type"] == "blob"]