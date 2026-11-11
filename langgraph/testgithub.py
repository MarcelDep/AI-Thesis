import requests

token = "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"

def list_repositories():
    response = requests.get(
        "https://api.github.com/user/repos",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2026-03-10",
        },
        timeout=15
    )
    json_responses = response.json()
    list_of_repos = [json_responses[repo_id]["name"] for repo_id in range(len(json_responses))]
    return list_of_repos

def list_files(path=""):
    response = requests.get(
        f"https://api.github.com/repos/MarcelDep/AI-Thesis/contents/{path}",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github.object",
            "X-GitHub-Api-Version": "2026-03-10",
        },
        timeout=15
    )
    json_response = response.json()

    if isinstance(json_response, dict):
        files = json_response["entries"]
    else:
        files = json_response

    all_files = []

    for file in files:
        name = file["name"]
        current_path = f"{path}/{name}".strip("/")

        if file["type"] == "file":
            all_files.append(current_path)

        else:
            if file["type"] == "dir":
                sub_files = list_files(current_path)
                all_files.extend(sub_files)

    return all_files


result = list_files()

x = list_repositories()
y = list_files()
print(x)
print(y)