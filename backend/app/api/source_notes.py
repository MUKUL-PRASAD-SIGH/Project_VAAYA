import asyncio
import hmac
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Header, HTTPException, Query

from app.schemas.source_note import SourceNoteCreateRequest, SourceNoteReviewDecision, SourceNoteView
from app.services.destination_catalog import get_destination
from app.services.place_catalog import list_sources
from app.services.report_repository import reviewer_identity, reviewer_token
from app.services.source_note_repository import (
    SourceNoteConflictError,
    SourceNotesNotConfiguredError,
    create_source_note,
    list_pending_source_notes,
    list_public_source_notes,
    review_source_note,
    source_curator_identity,
    source_curator_token,
)

router = APIRouter(tags=["manual source observations"])


def _source_note_view(item: dict[str, Any]) -> SourceNoteView:
    source = next(
        (
            candidate
            for candidate in list_sources(item["destination_id"])
            if candidate.id == item["source_id"]
        ),
        None,
    )
    if source is None:
        raise HTTPException(status_code=422, detail="The linked source is no longer in this destination pack.")
    return SourceNoteView(
        note_id=item["note_id"],
        destination_id=item["destination_id"],
        source_id=item["source_id"],
        source_name=source.name,
        source_url=source.url,
        source_limitations=source.limitations,
        summary=item["summary"],
        submitted_at=item["submitted_at"],
        status=item["moderation_status"],
        reviewed_at=item.get("reviewed_at"),
        review_reason=item.get("review_reason"),
    )


def _require_curator(provided_token: str | None) -> str:
    expected = source_curator_token()
    identity = source_curator_identity()
    reviewer_key = reviewer_token()
    reviewer_id = reviewer_identity()
    if not expected or not identity:
        raise HTTPException(status_code=503, detail="Manual source observations are not configured on this API.")
    if expected == reviewer_key or not reviewer_id or reviewer_id == identity:
        raise HTTPException(status_code=503, detail="Source curator and reviewer must use separate tokens and identities.")
    if not provided_token or not hmac.compare_digest(expected, provided_token):
        raise HTTPException(status_code=403, detail="Source curator access was not accepted.")
    return identity


def _require_reviewer(provided_token: str | None) -> str:
    expected = reviewer_token()
    identity = reviewer_identity()
    curator_key = source_curator_token()
    curator_id = source_curator_identity()
    if not expected or not identity:
        raise HTTPException(status_code=503, detail="The reviewer queue is not configured on this API.")
    if expected == curator_key or not curator_id or curator_id == identity:
        raise HTTPException(status_code=503, detail="Source curator and reviewer must use separate tokens and identities.")
    if not provided_token or not hmac.compare_digest(expected, provided_token):
        raise HTTPException(status_code=403, detail="Reviewer access was not accepted.")
    return identity


@router.post("/steward/source-notes", response_model=SourceNoteView, status_code=201)
async def submit_source_note(
    payload: SourceNoteCreateRequest,
    curator_access: str | None = Header(default=None, alias="X-VAAYA-Source-Curator-Token"),
) -> SourceNoteView:
    author_id = _require_curator(curator_access)
    if get_destination(payload.destination_id) is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    source = next((item for item in list_sources(payload.destination_id) if item.id == payload.source_id), None)
    if source is None or not source.source_type.startswith("official_"):
        raise HTTPException(status_code=422, detail="Select an official source in this destination pack.")

    submitted_at = datetime.now(timezone.utc).isoformat()
    record = {
        "note_id": str(uuid4()),
        "destination_id": payload.destination_id,
        "source_id": payload.source_id,
        "summary": payload.summary,
        "submitted_at": submitted_at,
        "submitted_by": author_id,
        "moderation_status": "pending_review",
        "destination_status_time": f"pending_review#{submitted_at}",
    }
    try:
        await asyncio.to_thread(create_source_note, record)
        return _source_note_view(record)
    except SourceNotesNotConfiguredError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except (BotoCoreError, ClientError) as error:
        raise HTTPException(status_code=503, detail="The source observation could not be saved.") from error


@router.get("/review/source-notes", response_model=list[SourceNoteView])
async def source_note_review_queue(
    limit: int = Query(default=50, ge=1, le=100),
    reviewer_access: str | None = Header(default=None, alias="X-VAAYA-Reviewer-Token"),
) -> list[SourceNoteView]:
    _require_reviewer(reviewer_access)
    try:
        items = await asyncio.to_thread(list_pending_source_notes, limit)
        return [_source_note_view(item) for item in items]
    except SourceNotesNotConfiguredError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except (BotoCoreError, ClientError) as error:
        raise HTTPException(status_code=503, detail="Source observations are temporarily unavailable.") from error


@router.post("/review/source-notes/{note_id}", response_model=SourceNoteView)
async def decide_source_note(
    note_id: str,
    payload: SourceNoteReviewDecision,
    reviewer_access: str | None = Header(default=None, alias="X-VAAYA-Reviewer-Token"),
) -> SourceNoteView:
    author_id = _require_reviewer(reviewer_access)
    try:
        item = await asyncio.to_thread(review_source_note, note_id, payload.decision, author_id, payload.reason)
        if item is None:
            raise HTTPException(status_code=404, detail="Source observation not found")
        return _source_note_view(item)
    except SourceNoteConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except SourceNotesNotConfiguredError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except (BotoCoreError, ClientError) as error:
        raise HTTPException(status_code=503, detail="The source-observation review could not be saved.") from error


@router.get("/destinations/{destination_id}/source-notes", response_model=list[SourceNoteView])
async def destination_source_notes(
    destination_id: str,
    limit: int = Query(default=20, ge=1, le=50),
) -> list[SourceNoteView]:
    if get_destination(destination_id) is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    try:
        items = await asyncio.to_thread(list_public_source_notes, destination_id, limit)
        return [_source_note_view(item) for item in items]
    except SourceNotesNotConfiguredError as error:
        raise HTTPException(status_code=503, detail="Manual source observations are not configured on this API.") from error
    except (BotoCoreError, ClientError) as error:
        raise HTTPException(status_code=503, detail="Manual source observations are temporarily unavailable.") from error
