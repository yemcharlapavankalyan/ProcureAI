"""Private conversations and retryable, bounded turns."""

import json
from datetime import timedelta
from hashlib import sha256
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import Field, field_validator
from sqlalchemy import func, select

from .access import Input, Read, digest
from .agent_tools import Registry
from .intent import Intent, safe_input
from .inventory import bounded
from .language import MAX_AUDIO, Language, check_audio
from .limits import Restricted
from .models import AgentRun, Conversation, ConversationMessage, ToolCall
from .proposals import Replay, retrieve
from .sarvam import SarvamError
from .workflow import run_graph

router = APIRouter(prefix="/api/v1/agent", tags=["Procurement assistant"])


class Start(Input):
    language: Language | None = None


class Turn(Input):
    text: str = Field(min_length=1, max_length=2000)
    language: Language | None = None
    replace_fields: list[
        Literal[
            "products",
            "supplier",
            "avoid",
            "reference",
            "budget",
            "currency",
            "deadline",
            "language",
            "require_full",
            "excess_pct",
            "items",
        ]
    ] = Field(default_factory=list, max_length=12)

    @field_validator("text")
    @classmethod
    def safe(cls, text):
        return safe_input(text)


def private(ctx, model, pk, lock=False):
    row = ctx.get(model, pk, lock)
    if row.actor != ctx.user.id:
        raise HTTPException(404)
    return row


class AgentUnavailable(HTTPException):
    def __init__(self):
        super().__init__(503)


def providers(request):
    factory = request.app.state.agent_factory
    if not factory:
        raise AgentUnavailable()
    api = factory()
    api.meter = request.state.meter
    return api


@router.post("/conversations")
def start(body: Start, ctx: Read, key: Replay):
    from .models import Organization

    ctx.db.scalar(
        select(Organization.id).where(Organization.id == ctx.org).with_for_update()
    )
    row = ctx.db.scalar(
        ctx.query(Conversation).where(
            Conversation.actor == ctx.user.id, Conversation.key == digest(key)
        )
    )
    if not row:
        row = Conversation(
            org_id=ctx.org,
            actor=ctx.user.id,
            key=digest(key),
            language=body.language or "auto",
        )
        ctx.db.add(row)
        ctx.db.flush()
    elif row.language != (body.language or "auto"):
        raise HTTPException(409)
    return {"id": row.id, "language": row.language}


@router.get("/conversations/{pk}")
def history(pk: int, ctx: Read):
    row = private(ctx, Conversation, pk)
    messages = ctx.db.scalars(
        ctx.query(ConversationMessage)
        .where(ConversationMessage.conversation_id == pk)
        .order_by(ConversationMessage.id)
    ).all()
    return {
        "id": pk,
        "messages": messages,
        "pending": row.pending,
        "active_run": row.active_run,
    }


def public(run):
    evidence = (run.response or {}).get("evidence")
    result = evidence.get("result") if isinstance(evidence, dict) else None
    return {
        "id": run.id,
        "conversation_id": run.conversation_id,
        "validation_failed": isinstance(result, dict)
        and result.get("validation", {}).get("valid") is False,
        "status": run.status,
        "error": run.error,
        "response": run.response,
        "retries": run.retries,
        "metrics": run.metrics,
        "steps": run.checkpoint.get("completed", []),
        "clarifications": int(run.status == "clarification"),
        "audio_ready": bool(run.speech_key and run.speech_key.startswith("ready:")),
    }


@router.get("/runs/{pk}")
def status(pk: int, ctx: Read):
    return public(private(ctx, AgentRun, pk))


@router.get("/runs/{pk}/tools")
def calls(pk: int, ctx: Read):
    private(ctx, AgentRun, pk)
    return list(
        ctx.db.scalars(
            ctx.query(ToolCall).where(ToolCall.run_id == pk).order_by(ToolCall.id)
        )
    )


@router.get("/runs/{pk}/proposal")
def proposal(pk: int, ctx: Read):
    row = private(ctx, AgentRun, pk)
    if (
        not row.response
        or row.response.get("action") not in ("plan", "explain")
        or row.status != "completed"
    ):
        raise HTTPException(404)
    return retrieve(row.response["evidence"]["id"], ctx)


class Runtime:
    def __init__(self, request, run, conversation, body, audio, mode):
        self.tools = Registry(request, run.org_id, run.actor, run.id)
        self.generation = run.retries
        self.api = providers(request)
        self.previous = run.metrics
        self.audio = audio
        self.mode = mode
        self.pending = Intent(**conversation.pending) if conversation.pending else None
        self.replace_fields = body.replace_fields if body else []
        self.preferred = (body.language if body else None) or (
            conversation.language if conversation.language != "auto" else None
        )

    def load(self, db):
        row = db.get(AgentRun, self.tools.run_id, with_for_update=True)
        if row.retries != self.generation or row.status != "running":
            raise HTTPException(409)
        row.metrics = self.previous + self.api.metrics
        return row

    def save(self, state):
        with self.tools.sessions.begin() as db:
            row = self.load(db)
            row.checkpoint = state

    def finish(self, state, error=None):
        with self.tools.sessions.begin() as db:
            row = self.load(db)
            convo = db.get(Conversation, row.conversation_id)
            convo.active_run = None
            if error:
                row.status = "failed"
                row.error = error
                return public(row)
            issue = state.get("issue")
            row.status = "clarification" if issue else "completed"
            row.response = {
                "summary": state["answer"],
                "details": state.get("details", []),
                "language": state["language"],
                "detected": state.get("detected"),
                "issue": issue,
                "action": state["intent"]["action"],
                "source": state["source"],
                "evidence": state.get("data"),
                "review_only": True,
            }
            if issue != "unsupported":
                convo.pending = state["intent"] if issue else None
            row.checkpoint = {"completed": state["completed"], "node": "done"}
            for role, text in (("user", state["text"]), ("assistant", state["answer"])):
                db.add(
                    ConversationMessage(
                        org_id=row.org_id,
                        conversation_id=convo.id,
                        run_id=row.id,
                        role=role,
                        body=text,
                    )
                )
            return public(row)


def turn(pk, ctx, key, request, body=None, audio=None, mode="transcribe", reply=False):
    if request.app.state.settings.demo_mode:
        from .judges import prompts

        if not body or body.text not in prompts():
            raise HTTPException(422)
    convo = private(ctx, Conversation, pk, True)
    fingerprint = sha256(
        (audio or body.model_dump_json().encode()) + json.dumps([mode, reply]).encode()
    ).hexdigest()
    row = ctx.db.scalar(
        ctx.query(AgentRun)
        .where(AgentRun.conversation_id == pk, AgentRun.key == digest(key))
        .with_for_update()
    )
    if row:
        if row.fingerprint != fingerprint:
            raise HTTPException(409)
        if row.status in ("completed", "clarification"):
            return public(row)
        if row.status == "running" and row.updated > ctx.db.scalar(
            select(func.now())
        ).replace(tzinfo=None) - timedelta(minutes=5):
            return public(row)
        if (
            row.retries >= 2
            or convo.active_run not in (None, row.id)
            or ctx.db.scalar(
                ctx.query(AgentRun).where(
                    AgentRun.conversation_id == pk, AgentRun.id > row.id
                )
            )
        ):
            raise HTTPException(409)
        row.retries += 1
        row.status = "running"
        row.error = None
    else:
        if convo.active_run or reply != bool(convo.pending):
            raise HTTPException(409)
        count = ctx.db.scalar(
            select(func.count())
            .select_from(AgentRun)
            .where(AgentRun.conversation_id == pk)
        )
        if count >= 50:
            raise HTTPException(429)
        state = {
            "node": "input",
            "text": body.text if body else "",
            "language": "en-IN" if convo.language == "auto" else convo.language,
        }
        row = AgentRun(
            org_id=ctx.org,
            actor=ctx.user.id,
            key=digest(key),
            conversation_id=pk,
            status="running",
            fingerprint=fingerprint,
            checkpoint=state,
        )
        ctx.db.add(row)
        ctx.db.flush()
    request.state.meter.resource("agent")
    if audio:
        request.state.meter.resource("upload", len(audio))
    convo.active_run = row.id
    runtime = Runtime(request, row, convo, body, audio, mode)
    ctx.db.commit()
    try:
        state = run_graph(runtime, row.checkpoint)
    except SarvamError as exc:
        return runtime.finish(None, exc.code)
    except HTTPException as exc:
        runtime.finish(None, f"http_{exc.status_code}")
        raise
    except ValueError:
        return runtime.finish(None, "invalid_input")
    except Exception:  # noqa: BLE001 - preserve resumability without exposing graph payloads
        return runtime.finish(None, "workflow_error")
    return runtime.finish(state)


@router.post("/conversations/{pk}/messages")
def send(pk: int, body: Turn, ctx: Read, key: Replay, request: Request):
    return turn(pk, ctx, key, request, body=body)


@router.post("/conversations/{pk}/clarifications")
def answer(pk: int, body: Turn, ctx: Read, key: Replay, request: Request):
    return turn(pk, ctx, key, request, body=body, reply=True)


async def audio_body(request: Request):
    raw = await bounded(request, "audio/wav", MAX_AUDIO)
    try:
        check_audio(raw)
    except ValueError:
        raise HTTPException(415) from None
    return raw


@router.post(
    "/conversations/{pk}/voice",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "audio/wav": {"schema": {"type": "string", "format": "binary"}}
            },
        }
    },
)
def voice(
    pk: int,
    raw: Annotated[bytes, Depends(audio_body)],
    ctx: Read,
    key: Replay,
    request: Request,
    mode: Literal["transcribe", "codemix"] = "transcribe",
    reply: bool = False,
):
    return turn(pk, ctx, key, request, audio=raw, mode=mode, reply=reply)


@router.get("/runs/{pk}/speech")
def audio(pk: int, ctx: Read):
    row = private(ctx, AgentRun, pk)
    if not row.audio:
        raise HTTPException(404)
    return Response(
        row.audio,
        media_type="audio/wav",
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": "attachment; filename=summary.wav",
        },
    )


@router.post("/runs/{pk}/speech")
def speak(pk: int, ctx: Read, key: Replay, request: Request):
    row = private(ctx, AgentRun, pk, True)
    if row.status != "completed" or row.response["source"] == "diagnostic":
        raise HTTPException(409)
    if row.speech_key == "ready:" + digest(key):
        return {"ready": True}
    if row.speech_key:
        raise HTTPException(409)
    api = providers(request)
    row.speech_key = digest(key)
    ctx.db.commit()
    refusal = None
    try:
        data = api.speak(row.response["summary"], row.response["language"])
    except Restricted as exc:
        refusal = exc
        data = None
    except (ValueError, SarvamError):
        data = None
    with request.app.state.db.sessions.begin() as db:
        current = db.get(AgentRun, pk, with_for_update=True)
        current.metrics = current.metrics + api.metrics
        current.audio = data
        current.speech_key = "ready:" + digest(key) if data else None
    if refusal:
        raise refusal
    if not data:
        raise HTTPException(502)
    return {"ready": True}
