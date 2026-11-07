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

load_dotenv()

import storage
import secrets
import ui_common as ui

st.set_page_config(page_title="Project Management Agent", layout="wide")

ui.init_session()

code = st.query_params.get("code")
state = st.query_params.get("state")
github_error = st.query_params.get("error")

if code or github_error:
    st.query_params.clear()

    if github_error:
        st.error(f"GitHub authorization failed: {github_error}")
    else:
        row = storage.pop_state(state) if state else None
        if not row:
            st.error(f"Nieprawidłowy state (z URL: {state})")
        else:
            try:
                token = github_oauth.exchange_code_for_token(code)["access_token"]
                gh_user = github_oauth.user_info(token)

                st.session_state.github_token = token
                st.session_state.github_user = gh_user["login"]

                if st.user.is_logged_in:
                    storage.save_github_token(st.user.email, token, gh_user["login"])
            except Exception as e:
                st.error(f"GitHub OAuth error: {e}")

def log_out():
    ui.reset_conversation()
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
                if st.button(
                    label,
                    key=f"conv_{conv['id']}",
                    type="primary" if is_current else "secondary",
                    use_container_width=True,
                    disabled=busy,
                ):
                    ui.load_conversation(conv["id"])
                    st.rerun()

    if not logged_in:
        st.caption("Log in to Google account to access GitHub and Notion tools")
    else:
        st.subheader("GitHub")
        if st.session_state.get("github_token"):
            st.success(f"Connected as {st.session_state.github_user}")
            if st.button("Disconnect GitHub", disabled=busy):
                if logged_in:
                    storage.delete_github_token(email)
                st.session_state.pop("github_token", None)
                st.session_state.pop("github_user", None)
                st.rerun()
        else:
            st.info("Connect your GitHub account.")

            if "gh_auth_url" not in st.session_state:
                state = secrets.token_urlsafe(32)
                storage.create_state(st.user.email if logged_in else None, state)
                st.session_state.gh_auth_url = github_oauth.get_github_auth_url(state)
                
            st.link_button("Connect to GitHub", st.session_state.gh_auth_url, disabled=busy)
        st.text_input("GitHub repo", key="gh_repo", disabled=busy)
    
        st.divider()
        st.subheader("Notion")
        if st.session_state.get("notion_token"):
            st.success(f"Connected as {st.session_state.github_user}")
            if st.button("Disconnect Notion", disabled=busy):
                if logged_in:
                    storage.delete_notion_token(email)
                st.session_state.pop("notion_token", None)
                st.session_state.pop("notion_user", None)
                st.rerun()
        else:
            st.info("Connect your Notion account.")

            if "notion_auth_url" not in st.session_state:
                state = secrets.token_urlsafe(32)
                storage.create_state(st.user.email if logged_in else None, state)
                st.session_state.notion_auth_url = github_oauth.get_github_auth_url(state)
                
            st.link_button("Connect to Notion", st.session_state.notion_auth_url, disabled=busy)

pg.run()