
import os
import hmac
import hashlib
import json

from fastapi import FastAPI, Request, HTTPException
from dotenv import load_dotenv
from supabase import create_client

load_dotenv(".supabase_creds")
load_dotenv()

app = FastAPI()

WEBHOOK_SECRET = os.getenv("GITHUB_WEBHOOK_SECRET")

supabase = create_client(
    os.environ["SUPABASE_URL"],
    os.environ["SUPABASE_KEY"],
)

@app.get("/")
async def health_check():
    return {"status": "ok", "service": "github-webhook"}



@app.post("/webhook")
async def github_webhook(request: Request):
    if not WEBHOOK_SECRET:
        raise HTTPException(status_code=500, detail="Missing webhook secret")

    body = await request.body()

    signature = request.headers.get("X-Hub-Signature-256")
    if not signature:
        raise HTTPException(status_code=401, detail="Missing signature")

    digest = hmac.new(
        WEBHOOK_SECRET.encode("utf-8"),
        body,
        hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(f"sha256={digest}", signature):
        raise HTTPException(status_code=401, detail="Invalid signature")

    event_type = request.headers.get("X-GitHub-Event")
    delivery_id = request.headers.get("X-GitHub-Delivery")

    if event_type == "ping":
        return {"status": "pong"}

    if event_type != "push":
        return {"status": "ignored", "event": event_type}

    payload = json.loads(body)

    repository = payload.get("repository", {})

    event_data = {
        "delivery_id": delivery_id,
        "event_type": event_type,
        "repository_id": repository.get("id"),
        "repository_full_name": repository.get("full_name"),
        "branch": payload.get("ref"),
        "before_sha": payload.get("before"),
        "after_sha": payload.get("after"),
        "payload": payload,
    }

    try:
        supabase.table("github_events").insert(event_data).execute()
    except Exception as e:
        # GitHub może ponowić dostarczenie tego samego webhooka.
        # UNIQUE na delivery_id zabezpiecza przed duplikatami.
        if "duplicate key" in str(e).lower() or "23505" in str(e):
            return {"status": "already_received"}

        raise HTTPException(status_code=500, detail=str(e))

    print(
        f"Saved GitHub push: "
        f"{repository.get('full_name')} / {payload.get('ref')}"
    )

    return {"status": "received"}
