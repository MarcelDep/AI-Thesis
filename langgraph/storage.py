import os
from datetime import datetime, timezone
from dotenv import load_dotenv
from supabase import create_client
from langchain_core.messages import (
    convert_to_messages,
    messages_from_dict,
    messages_to_dict,
)
import schemas
import cryptographic
import hashlib

load_dotenv(".supabase_creds")

supabase = create_client(
    os.environ["SUPABASE_URL"],
    os.environ["SUPABASE_KEY"],
)

# Implemented with AI
def _dump(model):
    if hasattr(model, "model_dump"):
        return model.model_dump()
    return model or {}

# Implemented with AI
def state_to_json(state):
    """Graph state -> JSON-compatible dictionary."""

    return {
        "messages": messages_to_dict(convert_to_messages(state.get("messages", []))),
        "interview_messages": messages_to_dict(convert_to_messages(state.get("interview_messages", []))),
        "planner_messages": messages_to_dict(convert_to_messages(state.get("planner_messages", []))),
        "tracking_messages": messages_to_dict(convert_to_messages(state.get("tracking_messages", []))),
        "interview_conv_summary": messages_to_dict(convert_to_messages(state.get("interview_conv_summary", []))),
        "planner_conv_summary": messages_to_dict(convert_to_messages(state.get("planner_conv_summary", []))),
        "tracking_conv_summary": messages_to_dict(convert_to_messages(state.get("tracking_conv_summary", []))),
        "github_repo": state.get("github_repo", ""),
        "interview_state": _dump(state.get("interview_state")),
        "planner_state": _dump(state.get("planner_state")),
        "last_diff": state.get("last_diff", ""),
        "commits_msg_sha": [_dump(commit) for commit in state.get("commits_msg_sha", [])],
        "files": state.get("files", ""),
        "list_of_files": state.get("list_of_files", []),
        "previous_plans": [[plan_id, _dump(plan)]for plan_id, plan in state.get("previous_plans", []) ],
    }

# Implemented with AI
def state_from_json(raw):
    """JSON-compatible dictionary -> Graph state."""

    d = raw or {}

    return {
        "messages": messages_from_dict(d.get("messages", [])),
        "interview_messages": messages_from_dict(d.get("interview_messages", [])),
        "planner_messages": messages_from_dict(d.get("planner_messages", [])),
        "tracking_messages": messages_from_dict(d.get("tracking_messages", [])),
        "interview_conv_summary": messages_from_dict(d.get("interview_conv_summary", [])),
        "planner_conv_summary": messages_from_dict(d.get("planner_conv_summary", [])),
        "tracking_conv_summary": messages_from_dict(d.get("tracking_conv_summary", [])),
        "github_repo": d.get("github_repo", ""),
        "interview_state": schemas.InterviewState.model_validate(d.get("interview_state", {})),
        "planner_state": schemas.PlannerState.model_validate(d.get("planner_state", {})),
        "last_diff": d.get("last_diff", ""),
        "commits_msg_sha": [schemas.CommitsMsgSha.model_validate(commit) for commit in d.get("commits_msg_sha", [])],
        "files": d.get("files", ""),
        "list_of_files": d.get("list_of_files", []),
        "previous_plans": [(plan_id, schemas.PlannerState.model_validate(plan)) for plan_id, plan in d.get("previous_plans", [])],
    }

# Implemented with AI
def save_conversation(conv_id, email, chat, state):
    """Creates or updates a conversation. Returns conversation ID."""
    from auth import require_role
    require_role("user")

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    first_user = next(
        (m["content"] for m in chat if m["role"] == "user"),
        "New conversation",
    )

    title = " ".join(first_user.split())[:50] or "New conversation"

    payload = {
        "chat_json": cryptographic.encrypt_text(chat),
        "state_json": cryptographic.encrypt_text(state_to_json(state)),
        "updated_at": now,
    }

    if conv_id is not None:
        response = (
            supabase.table("conversations")
            .update(payload)
            .eq("id", conv_id)
            .eq("user_email", email)
            .execute()
        )

        if response.data:
            return conv_id

    payload.update({
        "user_email": email,
        "title": title,
        "created_at": now,
    })

    response = (
        supabase.table("conversations")
        .insert(payload)
        .execute()
    )

    return response.data[0]["id"]


def list_conversations(email, limit=30):
    response = (
        supabase.table("conversations")
        .select("id, title, updated_at")
        .eq("user_email", email)
        .order("updated_at", desc=True)
        .limit(limit)
        .execute()
    )

    return response.data

# Implemented with AI
def load_conversation(conv_id, email):
    """Returns (chat, state) or None."""

    response = (
        supabase.table("conversations")
        .select("chat_json, state_json")
        .eq("id", conv_id)
        .eq("user_email", email)
        .limit(1)
        .execute()
    )

    if not response.data:
        return None

    row = response.data[0]

    return (
        cryptographic.decrypt_text(row["chat_json"]),
        state_from_json(cryptographic.decrypt_text(row["state_json"])),
    )

# Implemented with AI
def remove_account(actor_role, target_user_id):
    """Deletes a user's conversations and Supabase Auth account."""

    if actor_role != "admin":
        return "Invalid role - you cannot remove other accounts."

    try:
        user = supabase.auth.admin.get_user_by_id(target_user_id)

        if not user or not user.user:
            return "User not found."

        target_email = user.user.email

        supabase.table("conversations") \
            .delete() \
            .eq("user_email", target_email) \
            .execute()

        supabase.auth.admin.delete_user(target_user_id)

        return "User account and conversations deleted successfully."

    except Exception as e:
        return f"Error deleting account: {str(e)}"

def create_state(email, state, provider="github"):
    state_hash = hashlib.sha256(state.encode()).hexdigest()
    supabase.table("oauth_states").insert({
        "state": state_hash,
        "email": email,
        "provider": provider,
    }).execute()

# Implemented with AI
def save_github_token(email, token, github_login):
    '''Saves GitHub access token (permanent, one row per user)'''
    supabase.table("github_tokens").upsert({
        "email": email,
        "access_token": cryptographic.encrypt_text(token),
        "github_login": github_login,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }, on_conflict="email").execute()

# Implemented with AI
def pop_state(state,):
    '''Returns the state row and deletes it (one-time use). None if missing or expired.'''
    state_hash = hashlib.sha256(state.encode()).hexdigest()
    res = supabase.table("oauth_states").select("*").eq("state", state_hash).execute()
    supabase.table("oauth_states").delete().eq("state", state_hash).execute()
    return res.data[0] if res.data else None

def get_github_token(email):
    res = supabase.table("github_tokens").select("*").eq("email", email).execute()
    if not res.data:
        return None
    res.data[0]["access_token"] = cryptographic.decrypt_text(res.data[0]["access_token"])
    return res.data[0]

def delete_github_token(email):
    supabase.table("github_tokens").delete().eq("email", email).execute()

def delete_conversation(conv_id, email):
    response = (
        supabase.table("conversations")
        .delete()
        .eq("id", conv_id)
        .eq("user_email", email)
        .execute()
    )
    return bool(response.data)

# Implemented with AI
def save_notion_token(email, data):
    '''Saves Notion token pair (one row per user). Works for code exchange and refresh.'''
    payload = {
        "email": email,
        "access_token": cryptographic.encrypt_text(data["access_token"]),
        "refresh_token": data.get("refresh_token"),
        "bot_id": data.get("bot_id"),
        "workspace_id": data.get("workspace_id"),
        "workspace_name": data.get("workspace_name"),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    payload = {k: v for k, v in payload.items() if v is not None} 
    supabase.table("notion_tokens").upsert(payload, on_conflict="email").execute()


def get_notion_token(email):
    res = supabase.table("notion_tokens").select("*").eq("email", email).execute()
    if not res.data:
        return None
    res.data[0]["access_token"] = cryptographic.decrypt_text(res.data[0]["access_token"])
    return res.data[0]

def delete_notion_token(email):
    supabase.table("notion_tokens").delete().eq("email", email).execute()

# Implemented with AI
def get_unprocessed_github_events(repo):
    response = (
        supabase.table("github_events")
        .select("*")
        .eq("repository_full_name", repo)
        .is_("processed_at", "null")
        .order("id")
        .execute()
    )
    for event in response.data:
        event["before_sha"] = cryptographic.decrypt_text(event["before_sha"])
        event["after_sha"] = cryptographic.decrypt_text(event["after_sha"])
        event["payload"] = cryptographic.decrypt_text(event["payload"])

    return response.data

# Implemented with AI
def mark_github_event_processed(event_id):
    supabase.table("github_events").update({
        "processed_at": datetime.now(timezone.utc).isoformat()
    }).eq("id", event_id).execute()