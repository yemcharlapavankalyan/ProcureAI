"""A bounded supervisor with per-node durable application checkpoints."""

from typing import TypedDict

from fastapi import HTTPException
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context
from pydantic import ValidationError

from .agent_tools import TOOLS, Clarify
from .answers import details, explain, question
from .intent import Intent, interpret, merge, safe_input, script
from .sarvam import SarvamError


class State(TypedDict, total=False):
    node: str
    text: str
    language: str
    detected: str
    intent: dict
    issue: str
    args: dict
    data: dict | list
    request_id: int
    details: list[str]
    answer: str
    source: str
    completed: list[str]


def run_graph(runtime, state):
    def input_node(s):
        if not s.get("text"):
            return {"node": "speech"}
        safe_input(s["text"])
        return {"node": "interpret"}

    def speech(s):
        result = runtime.api.transcribe(runtime.audio, runtime.mode)
        return {
            "text": safe_input(result.transcript),
            "detected": result.language_code,
            "node": "interpret",
        }

    def understand(s):
        try:
            reply = interpret(runtime.api, s["text"], runtime.pending)
            intent = merge(runtime.pending, reply, runtime.replace_fields)
        except SarvamError as exc:
            if exc.code not in {"invalid_intent", "unverified_parameter"}:
                raise
            return {
                "issue": "intent",
                "intent": (runtime.pending or Intent(action="clarify")).model_dump(
                    mode="json"
                ),
                "language": runtime.preferred or script(s["text"]),
                "node": "clarify",
            }
        return {
            "intent": intent.model_dump(mode="json"),
            "language": runtime.preferred or intent.language or s["language"],
            "node": "resolve",
        }

    def resolve(s):
        i = Intent(**s["intent"])
        try:
            args = runtime.tools.call("resolve_references", i)
            return {"args": args, "node": "dispatch"}
        except Clarify as exc:
            return {"issue": str(exc), "node": "clarify"}

    def dispatch(s):
        i = Intent(**s["intent"])
        data = runtime.tools.call(TOOLS[i.action], i, s["args"])
        if i.action == "plan":
            return {"request_id": data["id"], "node": "optimize"}
        return {
            "data": data,
            "node": "verify" if i.action in {"explain", "simulate"} else "explain",
        }

    def optimize(s):
        data = runtime.tools.call(
            "generate_proposal", Intent(**s["intent"]), {"id": s["request_id"]}
        )
        return {"data": data, "node": "verify"}

    def verify(s):
        result = s["data"]["result"]
        if not result["validation"]["valid"]:
            return {"issue": "terms", "node": "clarify"}
        if result.get("reason") == "no_eligible_offers" and any(
            reason.startswith("missing_")
            for row in result["excluded"]
            for reason in row["reasons"]
        ):
            return {"issue": "terms", "node": "clarify"}
        return {"node": "explain"}

    def respond(s):
        text, source = explain(
            runtime.api, s["language"], s["intent"]["action"], s["data"]
        )
        return {
            "details": details(s),
            "answer": text,
            "source": source,
            "node": "review",
        }

    def clarify(s):
        return {
            "answer": question(runtime.api, s["language"], s["issue"]),
            "source": "clarification",
            "node": "review",
        }

    def review(s):
        return {"node": "done"}

    def checkpoint(name, fn):
        def step(s):
            try:
                patch = fn(s)
            except ValidationError:
                patch = {"node": "clarify", "issue": "conflict"}
            except HTTPException as exc:
                if exc.status_code != 422:
                    raise
                patch = {
                    "node": "clarify",
                    "issue": "terms" if name == "dispatch" else "conflict",
                }
            patch["completed"] = [*s.get("completed", []), name]
            runtime.save({**s, **patch})
            return patch

        return step

    nodes = {
        "input": input_node,
        "speech": speech,
        "interpret": understand,
        "resolve": resolve,
        "dispatch": dispatch,
        "optimize": optimize,
        "verify": verify,
        "clarify": clarify,
        "explain": respond,
        "review": review,
    }
    builder = StateGraph(State)
    destinations = {name: name for name in nodes}
    destinations["done"] = END

    def supervisor(s):
        return s["node"]

    builder.add_conditional_edges(START, supervisor, destinations)
    for name, fn in nodes.items():
        builder.add_node(name, checkpoint(name, fn))
        builder.add_conditional_edges(name, supervisor, destinations)
    with tracing_context(enabled=False):
        return builder.compile().invoke(state, {"recursion_limit": 14})
