import config
import schemas
import requests
import storage
import github_oauth
from   langchain_core.tools import tool
from   langgraph.types      import Command
from   langchain.tools      import ToolRuntime
from   langchain.messages   import ToolMessage, HumanMessage
from langchain_core.callbacks import get_usage_metadata_callback

lite_llm = config.lite_llm

argon_llm = config.argon_llm

@tool
def get_previous_plan(runtime: ToolRuntime):
    """Load an archived version of the project plan into context and make it the current plan. The current plan is archived."""
    print(f'----TOOL get_previous_plan was called')
    state = runtime.state
    plans = list(state.get("previous_plans", []))
    prompt = state.get("messages")[-1]

    #print(f"----ARCHIVED PLANS {plans}")

    if not plans:
        return Command(update={"messages": [ToolMessage(
            content="There are no archived plans.", tool_call_id=runtime.tool_call_id)]})

    picker = lite_llm.with_structured_output(schemas.PickPreviousPlan)
    with get_usage_metadata_callback() as cb:
        result = picker.invoke([
            {"role": "system", "content": (f'''
                You are part of get_previous_plan tool. You will see last 10 archived plan versions. 
                Agent decided to load previous version. Based on conversation history you have to 
                choose which archived plan version to load to context. Plan first in list is one archived
                the longest time ago.
                LAST 10 PLANS: {plans}
                CONVERSATION: {state['planner_messages']}
                '''
            )},
            {"role": "user", "content": f"PROMPT {prompt}"},
        ])

    print(f"get_previous_plan TOKENS: {cb.usage_metadata}")

    # Checking which plan to load was implemented with AI
    plan_id = result.plan_id
    plan_to_load = next(((pid, plan) for pid, plan in plans if pid == plan_id), None)
    #print(f"Restored plan no. {plan_id}")

    if plan_to_load is None:
        return Command(update={"messages": [ToolMessage(
            content=f"ERROR: there is no archived plan with ID {plan_id}.",
            tool_call_id=runtime.tool_call_id)]})

    #print(f"Plans before restoring {plans}")

    _, plan_content = plan_to_load
    previous_plans = [(pid, plan) for pid, plan in plans if pid != plan_id]
    previous_plans.append(plan_to_load)

    #print(f"Plans after restoring {previous_plans}")

    return Command(update={
        "messages": [ToolMessage(content=f"Successfully restored archived plan {plan_id}", tool_call_id=runtime.tool_call_id,)],
        "planner_state": plan_content,
        "previous_plans": previous_plans,
        "restored": True,
    })

@tool
def get_commit_messages(runtime: ToolRuntime):
    """Fetch the list of commits (message and SHA) from the user's GitHub repository."""
    print(f'----TOOL get_commit_messages was called')
    state = runtime.state
    #print("---- TOOL STATE KEYS:", state.keys())
    #print("---- TRACKING STATE:", state.get("tracking_state"))
    email = state.get("email")
    gh_data = storage.get_github_token(email) if email else None
    repo = state.get("github_repo")

    if not gh_data:
        text = "ERROR: GitHub is not connected. Ask the user to log in with Google and click 'Connect to GitHub' in the sidebar."
    elif not repo:
        text = "ERROR: GitHub repo is not set. Ask the user to fill it in the sidebar."
    else:
        response = requests.get(
            f"https://api.github.com/repos/{gh_data['github_login']}/{repo}/commits",
            headers={
                "Authorization": f"Bearer {gh_data['access_token']}",
                "Accept": "application/vnd.github+json",
            },
            params={"per_page": 100},
            timeout=15,
        )

        if response.status_code == 401:
            storage.delete_github_token(email)
            text = "ERROR: GitHub token expired or was revoked. Tell the user to click 'Connect to GitHub' in the sidebar and then repeat the request."
        elif response.status_code == 404:
            text = "ERROR: Repository not found. Either the repo name is wrong or the GitHub App is not installed on it. Ask the user to check the repo name in the sidebar and the app installation."
        elif response.status_code != 200:
            text = f"ERROR {response.status_code}: {response.text[:300]}"
        else:
            commits_with_sha = [
                schemas.CommitsMsgSha(
                    commit_message=commit["commit"]["message"],
                    commit_sha=commit["sha"],
                )
                for commit in response.json()
            ]
            return Command(update={
                "messages": [ToolMessage(content=f"Successfully fetched {len(commits_with_sha)} commits.",tool_call_id=runtime.tool_call_id,)],
                "commits_msg_sha": commits_with_sha,})
    return Command(update={
        "messages": [
            ToolMessage(content=text, tool_call_id=runtime.tool_call_id)
        ]
    })

@tool
def get_commit_diff(runtime: ToolRuntime):
    """Fetch the code changes between two commits of the user's GitHub repository."""
    print(f'----TOOL get_commit_diff was called')
    state = runtime.state
    prompt = state["messages"][-1]
    email = state.get("email")
    gh_data = storage.get_github_token(email) if email else None
    repo = state["github_repo"]
    commits_msg_sha = state["commits_msg_sha"]
    diff = None

    if not gh_data:
        text = "ERROR: GitHub is not connected. Ask the user to log in with Google and click 'Connect to GitHub' in the sidebar."
    elif not repo:
        text = "ERROR: GitHub repo is not set. Ask the user to fill it in the sidebar."
    else:
        if not commits_msg_sha:
            return Command(update={
                "messages": [
                    ToolMessage(
                        content="ERROR: No commit data available. Call get_commit_messages first.",
                        tool_call_id=runtime.tool_call_id
                    )
                ]
            })
        extract_llm = argon_llm.with_structured_output(schemas.TrackingShaExtraction)
        with get_usage_metadata_callback() as cb:
            shas = extract_llm.invoke([
                {
                    "role": "system",
                    "content": f"""You're extraction agent. Other agent decided that it needs to get diff of two github commits. 
                    Based on conversation history, user prompt and list of commit messages pick base_sha and head_sha values. 
                    Both base_sha and head_sha are sha's of commits from list. Base sha is base commit and changes in head sha will be compared to base sha commit.
                    CONVERSATION HISTORY: {state['tracking_messages']}
                    LIST OF COMMITS AND THEIR SHAs {commits_msg_sha}
                    """
                },
                {"role": "user", "content": f"USER_PROMPT: {prompt}"}
            ])

        print(f"get_commit_diff TOKENS: {cb.usage_metadata}")

        response = requests.get(
            f'https://api.github.com/repos/{gh_data["github_login"]}/{repo}/compare/{shas.base_sha}...{shas.head_sha}',
            headers={
                "Authorization": f"Bearer {gh_data['access_token']}",
                "Accept": "application/vnd.github+json",
            },
            timeout=30,
        )

        if response.status_code == 401:
            storage.delete_github_token(email)
            text = "ERROR: GitHub token expired or was revoked. Tell the user to click 'Connect to GitHub' in the sidebar and then repeat the request."
        elif response.status_code != 200:
            text = f"ERROR {response.status_code}: {response.text[:300]}"
        else:
            # Filtering blocked files in this tool was implemented with AI
            blocked = state.get("blocked_files", [])
            visible = [
                f for f in response.json()["files"]
                if f["filename"] not in blocked
                and (f.get("previous_filename") or "") not in blocked
            ]
            diff = "\n\n".join(
                f"--- Files: {f['filename']} ({f['status']})\n{f.get('patch', '[no textual patch]')}"
                for f in visible
            )
            MAX_DIFF_CHARS = 30000

            if len(diff) > MAX_DIFF_CHARS:
                diff = (
                    diff[:MAX_DIFF_CHARS]
                    + "\n\n[TRUNCATED: Diff exceeded the analysis limit. "
                    "Remaining changes were not analyzed.]"
                )
            if blocked:
                diff = f"[Files blocked by the user: {', '.join(blocked)}]\n\n" + diff
            text = (
                f"Successfully fetched diff for {len(visible)} files.\n\n"
                f"CHANGED FILES:\n"
                + "\n".join(f"- {f['filename']}" for f in visible)
                + f"\n\nDIFF:\n{diff}"
            )
            if blocked:
                text += f" Blocked by the user and excluded: {', '.join(blocked)}. The result is final, do not call get_commit_diff again for these commits."
            if not visible:
                text += " There are no readable changes. Tell the user what happened."

    if diff is None:
        return Command(update={
            "messages": [ToolMessage(content=text, tool_call_id=runtime.tool_call_id)]
        })

    return Command(update={
        "messages": [ToolMessage(content=text, tool_call_id=runtime.tool_call_id)],
        "last_diff": diff,})

@tool
def modify_tasks_status(runtime: ToolRuntime) -> dict:
    """Update the status of tasks in the project plan based on the fetched commits and diff."""
    print(f'----TOOL modify_tasks_status was called')    
    state = runtime.state
    prompt = state["messages"][-1] 
    planner_state = state["planner_state"]
    commits_msg_sha = state["commits_msg_sha"]
    last_diff = state["last_diff"]
    files = state["files"]

    if not planner_state.specific_plan:
        return Command(update={"messages": [ToolMessage(
            content="modify_tasks_status ERROR: there is no plan yet. The planner has to create one first.",
            tool_call_id=runtime.tool_call_id,)]})
    if not commits_msg_sha and not last_diff and not files:
        return Command(update={"messages": [ToolMessage(
            content="modify_tasks_status ERROR: no commit data. Call get_commit_messages first.",
            tool_call_id=runtime.tool_call_id,)]})

    tasks_text = "\n".join(
        f"phase {phase.phase_id} | task {task.task_id} | {task.task_name} | {task.status}"
        for phase in planner_state.specific_plan
        for task in phase.tasks
    )
    commits_text = "\n".join(
        f"{c.commit_sha} | {c.commit_message}" for c in commits_msg_sha
    )

    updater = argon_llm.with_structured_output(schemas.TaskStatusUpdates)
    with get_usage_metadata_callback() as cb:
        result = updater.invoke([
            {"role": "system", "content": (f'''
                You update task statuses. Each task line is: phase_id | task_id | name | current status.
                Based on the user prompt and/or commit messages and/or diff (one may be empty), return an update only for tasks
                the evidence clearly shows are in_progress or done. Omit every task you are unsure about. Current tasks, commit msgs,
                diff and files listed below are empty if tracking agent decided they are not relevant. Focus only on given info.
                CURRENT TASKS: {tasks_text} 
                COMMITS MESSAGES: {commits_text} 
                DIFF OF TWO FILES: {last_diff} 
                RETRIVED FILES: {files}'''
            )},
            {"role": "user", "content": (
                f"USER PROMPT: {prompt}"
            )},
        ])

    print(f"modify_tasks_status TOKENS: {cb.usage_metadata}")

    new_plan = planner_state.model_copy(deep=True)
    tasks = {(phase.phase_id, task.task_id): task for phase in new_plan.specific_plan for task in phase.tasks}

    # This loop was implemented with AI
    changed = []
    for update in result.updates:
        task = tasks.get((update.phase_id, update.task_id))
        if task is None or task.status == update.status:
            continue
        task.status = update.status
        changed.append(f"phase {update.phase_id} task {update.task_id}: {update.status}")

    summary = ("Task status update completed successfully. " + "Updated: " + "; ".join(changed) if changed else (
            "Task status verification completed successfully. "
            "All proposed statuses are already set. "
            "No further update is needed for these tasks."))

    previous_plans = list(state.get("previous_plans", []))
    next_id = max((plan_id for plan_id, _ in previous_plans), default=-1) + 1
    previous_plans.append((next_id, new_plan))
    previous_plans = previous_plans[-10:]

    return Command(update={
        "messages": [ToolMessage(content=summary, tool_call_id=runtime.tool_call_id,)],
        "planner_state": new_plan,
        "previous_plans": previous_plans,
        "planner_messages": [HumanMessage(content=f"Tracking agent updated task statuses: {summary}")],
    })

@tool
def list_repo_files(runtime: ToolRuntime):
    """List paths of files in the user's GitHub repository that you are allowed to read."""
    print(f'----TOOL list_repo_files was called')   
    state = runtime.state
    email = state.get("email")
    gh_data = storage.get_github_token(email) if email else None
    repo = state.get("github_repo")
    list_of_files = None

    if not gh_data:
        text = "ERROR: GitHub is not connected. Ask the user to log in with Google and connect GitHub in the sidebar."
    elif not repo:
        text = "ERROR: GitHub repo is not set. Ask the user to choose it in the sidebar."
    else:
        try:
            files = github_oauth.list_files(email, gh_data["access_token"], repo)
            blocked = state.get("blocked_files", [])
            list_of_files = [f for f in files if f not in blocked]
            text = (
                f"Repository files ({len(list_of_files)}):\n"
                + "\n".join(f"- {path}" for path in list_of_files)
            )
        except requests.HTTPError as exc:
            if exc.response.status_code == 401:
                storage.delete_github_token(email)
                text = "ERROR: GitHub token expired or was revoked. Tell the user to reconnect GitHub in the sidebar."
            else:
                text = f"ERROR {exc.response.status_code}: {exc.response.text[:300]}"

    if list_of_files is None:
        return Command(update={
            "messages": [ToolMessage(content=text, tool_call_id=runtime.tool_call_id)]
        })

    return Command(update={
        "messages": [ToolMessage(content=text, tool_call_id=runtime.tool_call_id)],
        "list_of_files": list_of_files,
    })

@tool
def read_repo_file(path: str, runtime: ToolRuntime):
    """Read a text file from the user's GitHub repository by its path (as returned by list_repo_files)."""
    print(f'----TOOL read_repo_file was called')  
    state = runtime.state
    email = state.get("email")
    gh_data = storage.get_github_token(email) if email else None
    repo = state.get("github_repo")
    path = path.strip("/")
    #print(f"----PATH {path}")
    blocked = state.get("blocked_files", [])
    #print(f"----BLOCKED files {blocked}")
    files = None

    if not gh_data:
        text = "ERROR: GitHub is not connected. Ask the user to log in with Google and connect GitHub in the sidebar."
    elif not repo:
        text = "ERROR: GitHub repo is not set. Ask the user to choose it in the sidebar."
    elif path in blocked:
        text = f"ERROR: Access to '{path}' is not allowed by the user. Do not retry; tell the user."
    else:
        response = requests.get(
            f"https://api.github.com/repos/{gh_data['github_login']}/{repo}/contents/{path}",
            headers={
                "Authorization": f"Bearer {gh_data['access_token']}",
                "Accept": "application/vnd.github.raw+json",
                "X-GitHub-Api-Version": "2026-03-10",
            },
            timeout=15,
        )
        if response.status_code == 401:
            storage.delete_github_token(email)
            text = "ERROR: GitHub token expired or was revoked. Tell the user to reconnect GitHub in the sidebar."
        elif response.status_code == 404:
            text = f"ERROR: File '{path}' not found."
        elif response.status_code != 200:
            text = f"ERROR {response.status_code}: {response.text[:300]}"
        elif b"\x00" in response.content[:2000]:
            text = f"ERROR: '{path}' is a binary file and cannot be read."
        else:
            files = response.text
            text = (
                f"FILE PATH: {path}\n"
                f"FILE CONTENT:\n"
                f"{files}\n"
                f"END OF FILE: {path}"
            )
    if files is None:
        return Command(update={"messages": [ToolMessage(content=text, tool_call_id=runtime.tool_call_id)]})

    updated_files = (
        f"\n\n--- FILE: {path} ---\n"
        + files
        + f"\n--- END FILE: {path} ---"
    )

    return Command(update={
        "messages": [ToolMessage(content=text, tool_call_id=runtime.tool_call_id)],
        "files": updated_files,})

@tool
def create_notion_report(runtime: ToolRuntime):
    """Create a Notion page with a report of what the user has done so far."""
    print(f'----TOOL create_notion_report was called') 
    state = runtime.state
    email = state.get("email")
    notion_data = storage.get_notion_token(email) if email else None
    current_agent = state.get("choosed_agent")
    match current_agent: 
        case "interview_agent":
            conv_history = state["interview_messages"]
        case "planner_agent":
            conv_history = state["planner_messages"]
        case "tracking_agent":
            conv_history = state["tracking_messages"]

    if not notion_data:
        text = "ERROR: Notion is not connected. Ask the user to log in with Google and connect Notion in the sidebar."
    else:
        with get_usage_metadata_callback() as cb:
            report = lite_llm.invoke([
                {"role": "system", "content": (
                    "You create a report of what was done by a user. Respond ONLY in Markdown, "
                    "without code fences. Use '# heading' for the title. Base the report on the "
                    "planner's plan and what the user has done. Include core facts about the project "
                    "from the interview agent state."
                    f"Conversation history: {conv_history}"
                    f"Interview agent state: {state['interview_state']}"
                    f"Planner agent state: {state['planner_state']}"
                )},
                {"role": "user", "content": f"PROMPT {state["messages"]}"},
            ])

        print(f"create_notion_report TOKENS: {cb.usage_metadata}")

        response = requests.post(
            "https://api.notion.com/v1/pages",
            headers={
                "Authorization": f"Bearer {notion_data['access_token']}",
                "Notion-Version": "2026-03-11",
            },
            json={"markdown": report.content[0]["text"]},
            timeout=30,
        )

        if response.status_code == 401:
            storage.delete_notion_token(email)
            text = "ERROR: Notion token expired or was revoked. Tell the user to click 'Connect to Notion' in the sidebar and then repeat the request."
        elif not response.ok:
            text = f"ERROR {response.status_code}: {response.json().get('message')}"
        else:
            text = f"Notion report created: {response.json().get('url')}"
    
    return text