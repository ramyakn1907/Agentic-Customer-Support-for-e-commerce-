import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..ai import orchestrator
from ..ai.agents import AGENTS
from ..config import get_settings
from ..db import get_db
from ..security import current_user
from ..services import accounts
from ..services.common import now

router = APIRouter(prefix="/api/chat")
log = logging.getLogger("chat")


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


async def _session(user_id: str) -> dict:
    db = get_db()
    s = await db.chat_sessions.find_one({"_id": user_id})
    if not s:
        s = {"_id": user_id, "user_id": user_id, "messages": [], "agents": [], "focus_order": None}
        await db.chat_sessions.insert_one(s)
    return s


@router.get("/history")
async def history(user=Depends(current_user)):
    s = await _session(user["_id"])
    return {"messages": [{"role": m["role"], "content": m["content"], "agents": m.get("agents", []), "trace": m.get("trace", []), "sms": m.get("sms", [])} for m in s["messages"][-60:]]}


@router.delete("/history")
async def reset(user=Depends(current_user)):
    await get_db().chat_sessions.delete_one({"_id": user["_id"]})
    return {"ok": True}


@router.post("")
async def chat(b: ChatIn, user=Depends(current_user)):
    if not get_settings().groq_api_key:
        raise HTTPException(503, "The support assistant isn't configured yet (missing GROQ_API_KEY on the server).")
    db = get_db()
    sess = await _session(user["_id"])
    prior = [{"role": m["role"], "content": m["content"]} for m in sess["messages"]]

    outbox: list = []
    token = accounts.sms_outbox.set(outbox)
    try:
        res = await orchestrator.run_turn(user, b.message.strip(), prior, sess.get("agents", []), sess.get("focus_order"))
    except Exception as e:  # noqa: BLE001
        log.exception("chat failed")
        msg = str(e)
        if "429" in msg or "rate" in msg.lower():
            raise HTTPException(429, "Our assistant is very busy right now. Please try again in a few seconds.")
        raise HTTPException(502, "I'm having trouble connecting right now. Please try again in a moment.")
    finally:
        accounts.sms_outbox.reset(token)

    t = now()
    sms = [{**m, "at": t.isoformat()} for m in outbox]
    labels = [AGENTS[a].label for a in res.agents]
    await db.chat_sessions.update_one(
        {"_id": user["_id"]},
        {
            "$push": {"messages": {"$each": [
                {"role": "user", "content": b.message.strip(), "at": t},
                {"role": "assistant", "content": res.reply, "at": t, "agents": labels, "trace": res.trace, "sms": sms},
            ]}},
            "$set": {"agents": res.agents, "focus_order": res.focus_order},
        },
    )
    return {"reply": res.reply, "agents": labels, "trace": res.trace, "sms": sms}
