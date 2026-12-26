"""Private byte storage and explicit owner-triggered extraction."""

import re
from copy import copy
from hashlib import sha256
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request

from .access import Context, Owner, Read, Write
from .document_ai import ExtractionError
from .inventory import bounded
from .limits import Restricted
from .models import Document
from .supply import Quotation, create_quote

router = APIRouter(prefix="/api/v1/documents", tags=["Quotation evidence"])


async def pdf_body(request: Request):
    return await bounded(request, "application/pdf", 5_000_000)


class Storage:
    @staticmethod
    def save(ctx, body):
        trailer = re.search(rb"startxref\s+(\d{1,10})\s+%%EOF\s*\Z", body)
        if not trailer:
            raise HTTPException(415)
        offset = int(trailer[1])
        if not (
            re.match(rb"%PDF-[12]\.\d", body)
            and b"/Root" in body
            and re.match(rb"(?:xref\b|\d+\s+\d+\s+obj\b)", body[offset : offset + 50])
            and body.rstrip().endswith(b"%%EOF")
        ) or any(
            tag in body
            for tag in (b"/JavaScript", b"/Launch", b"/EmbeddedFile", b"/Encrypt")
        ):
            raise HTTPException(415)
        row = Document(org_id=ctx.org, checksum=sha256(body).hexdigest(), content=body)
        ctx.db.add(row)
        ctx.db.flush()
        ctx.record("document.uploaded", row.id)
        return row

    @staticmethod
    def read(ctx, pk):
        return ctx.get(Document, pk).content


def view(row):
    return {
        "id": row.id,
        "status": row.status,
        "sha256": row.checksum,
        "draft": row.extraction,
        "failure": row.failure,
        "quote_id": row.quote_id,
    }


@router.post(
    "",
    status_code=201,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/pdf": {"schema": {"type": "string", "format": "binary"}}
            },
        }
    },
)
def upload(ctx: Write, body: Annotated[bytes, Depends(pdf_body)], request: Request):
    request.state.meter.resource("upload", len(body))
    return view(Storage.save(ctx, body))


@router.get("/{pk}")
def status(pk: int, ctx: Read):
    return view(ctx.get(Document, pk))


@router.post("/{pk}/extract")
def advance(pk: int, request: Request, ctx: Owner):
    client = request.app.state.extractor
    if client is not None and hasattr(client, "meter"):
        client = copy(client)
        client.meter = request.state.meter
    if client is None:
        raise HTTPException(403)
    row = ctx.get(Document, pk, True)
    if row.status not in ("uploaded", "pending"):
        raise HTTPException(409)
    job = row.job
    pdf = None if job else Storage.read(ctx, pk)
    row.status = "processing"
    ctx.record("document.poll" if job else "document.submit", pk)
    # Persist the claim before remote I/O. Never automatically replay a paid POST.
    ctx.db.commit()
    result = None
    failure = None
    refusal = None
    try:
        if job:
            result = client.poll(job)
        else:
            job = client.submit(pdf)
    except Restricted as exc:
        refusal = exc
    except ExtractionError as exc:
        failure = str(exc)
    with request.app.state.db.sessions.begin() as session:
        current = Context(session, ctx.user)
        row = current.get(Document, pk, True)
        if row.status != "processing":
            raise HTTPException(409)
        row.job = job
        row.failure = failure
        row.status = "failed" if failure else "review" if result else "pending"
        if refusal:
            row.status = "pending" if job else "uploaded"
        if result:
            row.extraction = result.model_dump(mode="json")
        current.record("document." + row.status, pk)
        response = view(row)
    if refusal:
        raise refusal
    return response


@router.post("/{pk}/review")
def review(pk: int, data: Quotation, ctx: Write):
    row = ctx.get(Document, pk, True)
    if row.status not in {"review", "failed", "uploaded"}:
        raise HTTPException(409)
    quote = create_quote(data, ctx)
    row.quote_id = quote["id"]
    row.status = "confirmed"
    ctx.record("document.confirmed", pk)
    return quote
