"""
Entrypoint of the multipage app.  Run:  streamlit run app.py

Files (put them next to graph.py and schemas.py):
    app.py                  <- this file: navigation, sidebar (login status, history, GitHub)
    ui_common.py            <- shared helpers (session, running the graph, saving)
    storage.py              <- SQLite conversation history (creates app.db, add it to .gitignore)
    views/login.py, chat.py, agent_states.py, agent_trace.py, about.py

All pages (Chat, Agent states, Agent trace, About) are open to guests, but nothing they write is
saved. Logged-in users additionally get saved history and the GitHub inputs.
"""
import streamlit as st
from dotenv import load_dotenv
from datetime import datetime, timezone, timedelta
import github_oauth
import notion_oauth

load_dotenv()

import storage
import secrets
import ui_common as ui

st.set_page_config(page_title="Project Management Agent", layout="wide")

ui.init_session()

code = st.query_params.get("code")
state = st.query_params.get("state")
oauth_error = st.query_params.get("error")

if code or oauth_error:
    st.query_params.clear()

    if oauth_error:
        st.error(f"Authorization failed: {oauth_error}")
    elif not st.user.is_logged_in:
        st.error("Log in with Google and connect your account again.")
    else:
        row = storage.pop_state(state) if state else None
        if not row or row["email"] != st.user.email:
            st.error("Invalid state. Try connect again.")
        else:
            try:
                if row["provider"] == "github":
                    token = github_oauth.exchange_code_for_token(code)["access_token"]
                    gh_user = github_oauth.user_info(token)
                    storage.save_github_token(st.user.email, token, gh_user["login"])
                    st.session_state.github_token = token
                    st.session_state.github_user = gh_user["login"]
                elif row["provider"] == "notion":
                    data = notion_oauth.exchange_notion_code(code)
                    storage.save_notion_token(st.user.email, data)
                    st.session_state.notion_workspace = data.get("workspace_name") or "Notion"
            except Exception as e:
                st.error(f"OAuth error ({row['provider']}): {e}")

def log_out():
    ui.reset_conversation()
    for key in ("github_token", "github_user", "gh_auth_url",
                "notion_workspace", "notion_auth_url"):
        st.session_state.pop(key, None)
    st.logout()

supabase = storage.supabase

dt = datetime.now(timezone.utc).isoformat()

logged_in = st.user.is_logged_in
busy = st.session_state.busy

chat_page = st.Page("views/chat.py", title="Chat", icon="💬", default=True)
states_page = st.Page("views/agent_states.py", title="Agent states", icon="📁")
trace_page = st.Page("views/agent_trace.py", title="Agent trace", icon="🔍")
about_page = st.Page("views/about.py", title="About", icon="ℹ️")
users_page = st.Page("views/admin/users.py", title="Users")

details = [states_page, trace_page, about_page]
admin_panel = [users_page,]

if logged_in:
    email = st.user.email

    if "notion_workspace" not in st.session_state:
        saved = storage.get_notion_token(email)
        if saved:
            st.session_state.notion_workspace = saved.get("workspace_name") or "Notion"

    if "github_token" not in st.session_state:
        row = storage.get_github_token(email)
        if row:
            st.session_state.github_token = row["access_token"]
            st.session_state.github_user = row["github_login"]

    user_response = (
        supabase.table("users")
        .select("role")
        .eq("email", email)
        .execute()
    )

    if user_response.data:
        role = user_response.data[0]["role"]

        supabase.table("users").update({
            "last_login": dt
        }).eq("email", email).execute()

    else:
        supabase.table("users").insert({
            "email": email,
            "role": "user",
            "created_at": dt,
            "last_login": dt
        }).execute()

        role = "user"

    if role == "admin":
        pg = st.navigation({
            "Home": [chat_page],
            "Details": details,
            "Admin panel": admin_panel
        })
    else:
        pg = st.navigation({
            "Home": [chat_page],
            "Details": details,
        })

else:
    pg = st.navigation({
        "Home": [chat_page],
        "Details": details,
    })

@st.dialog("Delete conversation")
def confirm_delete_conversation(conv_id):
    st.warning(
        "Are you sure you want to delete this conversation? "
        "This action cannot be undone."
    )

    col1, col2 = st.columns(2)

    with col1:
        if st.button("Cancel", use_container_width=True):
            st.rerun()

    with col2:
        if st.button(
            "Delete",
            type="primary",
            use_container_width=True,
        ):
            deleted = storage.delete_conversation(
                conv_id,
                ui.current_email(),
            )

            if deleted:
                if st.session_state.conv_id == conv_id:
                    ui.reset_conversation()

                st.rerun()
            else:
                st.error("Could not delete conversation.")

with st.sidebar:
    if logged_in:
        st.success(f"✅ Logged in as **{email}**")
        st.button("Log out", on_click=log_out, disabled=busy)
    else:
        st.info("👤 Guest mode: your conversation is not saved. Log in to keep your history.")
        st.button("Log in with Google", on_click=st.login, disabled=busy)

    st.divider()
    if st.button("➕ New conversation", disabled=busy, use_container_width=True):
        ui.reset_conversation()
        st.rerun()

    if logged_in:
        if role != "guest":
            st.subheader("History")
            conversations = storage.list_conversations(ui.current_email())
            if not conversations:
                st.caption("No saved conversations yet.")
            for conv in conversations:
                is_current = conv["id"] == st.session_state.conv_id
                label = f"{conv['title']}  ·  {conv['updated_at'][:10]}"

                col1, col2 = st.columns([5, 1], gap="small")

                with col1:
                    if st.button(
                        label,
                        key=f"conv_{conv['id']}",
                        type="primary" if is_current else "secondary",
                        use_container_width=True,
                        disabled=busy,
                    ):
                        ui.load_conversation(conv["id"])
                        st.rerun()

                with col2:
                    if st.button(
                        "🗑️",
                        key=f"delete_{conv['id']}",
                        help="Delete conversation",
                        use_container_width=True,
                        disabled=busy,
                    ):
                        confirm_delete_conversation(conv["id"])

    if not logged_in:
        st.caption("Log in to Google account to access GitHub and Notion tools")
    else:
        st.subheader("GitHub")
        if st.session_state.get("github_token"):
            st.success(f"Connected as {st.session_state.github_user}")
            if st.button("Disconnect GitHub", disabled=busy):
                storage.delete_github_token(email)
                st.session_state.pop("github_token", None)
                st.session_state.pop("github_user", None)
                st.session_state.pop("gh_auth_url", None)
                st.rerun()
        else:
            if "gh_auth_url" not in st.session_state:
                new_state = secrets.token_urlsafe(32)
                storage.create_state(email, new_state, "github")
                st.session_state.gh_auth_url = github_oauth.get_github_auth_url(new_state)
            st.link_button("Connect to GitHub", st.session_state.gh_auth_url, disabled=busy)
        
        if st.session_state.get("github_token"):
            token = st.session_state.github_token

            try:
                repos = github_oauth.list_repositories(token)
            except Exception:
                repos = []
                st.caption("Could not load repositories.")

            if "_gh_repo_widget" not in st.session_state:
                saved_repo = st.session_state.graph_state.get("github_repo", "")
                st.session_state["_gh_repo_widget"] = (
                    saved_repo if saved_repo in repos else None
                )

            def update_repo():
                repo = st.session_state["_gh_repo_widget"]

                st.session_state.gh_repo = repo
                st.session_state.graph_state["github_repo"] = repo or ""

                conv_id = st.session_state.get("conv_id")
                if conv_id is not None:
                    storage.save_conversation(
                        conv_id,
                        email,
                        st.session_state.chat,
                        st.session_state.graph_state,
                    )

            repo = st.selectbox(
                "GitHub repo",
                options=repos,
                index=None,
                placeholder="Choose a repository",
                key="_gh_repo_widget",
                on_change=update_repo,
                disabled=busy,
            )

            if repo:
                try:
                    files = github_oauth.list_files(email, token, repo)
                    st.multiselect(
                        "Files the agent must NOT read",
                        options=files,
                        key=f"blocked_{repo}",
                        disabled=busy,
                    )
                except Exception as exc:
                    st.caption(f"Could not load files: {type(exc).__name__}: {exc}")

        st.divider()
        st.subheader("Notion")
        if st.session_state.get("notion_workspace"):
            st.success(f"Connected: {st.session_state.notion_workspace}")
            if st.button("Disconnect Notion", disabled=busy):
                storage.delete_notion_token(email)
                st.session_state.pop("_gh_repo_widget", None)
                st.session_state.pop("gh_repo", None)
                st.session_state.pop("notion_workspace", None)
                st.session_state.pop("notion_auth_url", None)
                st.rerun()
        else:
            if "notion_auth_url" not in st.session_state:
                new_state = secrets.token_urlsafe(32)
                storage.create_state(email, new_state, "notion")
                st.session_state.notion_auth_url = notion_oauth.get_notion_auth_url(new_state)
            st.link_button("Connect to Notion", st.session_state.notion_auth_url, disabled=busy)

pg.run()