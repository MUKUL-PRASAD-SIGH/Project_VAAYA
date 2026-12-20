import asyncio
import logging
from base64 import b64decode
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from secrets import token_urlsafe
from typing import Any
from uuid import uuid4

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Header, HTTPException, Query

from app.auth import require_distinct_operator
from app.schemas.report import (
    CreateReportRequest,
    ReportView,
    ReviewDecision,
    UploadIntentRequest,
    UploadIntentResponse,
)
from app.services.aws_storage import StorageNotConfiguredError
from app.services.aws_storage import media_bucket
from app.services.destination_catalog import get_destination
from app.services.media_storage import (
    InvalidUploadedMediaError,
    UPLOAD_URL_TTL_SECONDS,
    create_media_view_url,
    create_upload_url,
    discard_media_object,
    promote_uploaded_media,
    tag_media_moderation,
    verify_uploaded_media,
)
from app.services.moderation_assist import begin_assist, refresh_video_assist
from app.services.report_repository import (
    DuplicateReportError,
    UploadSessionConflictError,
    complete_report_transaction,
    create_upload_session,
    get_report,
    get_upload_session,
    list_pending_reports,
    list_public_reports,
    review_report,
    update_moderation_assist,
)
from app.services.zone_catalog import list_zones

router = APIRouter(tags=["community reports"])
logger = logging.getLogger(__name__)


def _get_zone(destination_id: str, zone_id: str) -> None:
    if get_destination(destination_id) is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    if not any(zone.id == zone_id for zone in list_zones(destination_id)):
        raise HTTPException(status_code=404, detail="Zone not found for this destination")


def _report_view(item: dict[str, Any], *, include_moderation_assist: bool = False) -> ReportView:
    zone = next((zone for zone in list_zones(item["destination_id"]) if zone.id == item["zone_id"]), None)
    return ReportView(
        report_id=item["report_id"],
        destination_id=item["destination_id"],
        zone_id=item["zone_id"],
        zone_name=zone.name if zone else "Visitor area",
        category=item["category"],
        headline=item["headline"],
        description=item["description"],
        content_type=item["content_type"],
        size_bytes=int(item["size_bytes"]),
        capture_session_id=item["capture_session_id"],
        received_at=item["received_at"],
        device_capture_time=item.get("device_capture_time"),
        moderation_status=item["moderation_status"],
        trust_status=item["trust_status"],
        reviewed_at=item.get("reviewed_at"),
        review_reason=item.get("review_reason"),
        media_url=create_media_view_url(item["object_key"]),
        moderation_assist_status=item.get("moderation_assist_status") if include_moderation_assist else None,
        moderation_assist_labels=item.get("moderation_assist_labels", []) if include_moderation_assist else [],
        moderation_assist_model_version=item.get("moderation_assist_model_version") if include_moderation_assist else None,
    )


def _create_upload_intent(payload: UploadIntentRequest) -> UploadIntentResponse:
    digest = b64decode(payload.checksum_sha256, validate=True)
    dedupe_key = f"hash-lock#{sha256(digest).hexdigest()}"
    if get_report(dedupe_key):
        raise DuplicateReportError("This media file has already been submitted.")

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=UPLOAD_URL_TTL_SECONDS)
    upload_id = str(uuid4())
    capture_session_id = token_urlsafe(24)
    object_key = f"community-reports/incoming/{payload.destination_id}/{upload_id}"
    record = {
        "upload_id": upload_id,
        "capture_session_id": capture_session_id,
        "destination_id": payload.destination_id,
        "zone_id": payload.zone_id,
        "content_type": payload.content_type,
        "size_bytes": payload.size_bytes,
        "checksum_sha256": payload.checksum_sha256,
        "object_key": object_key,
        "created_at": now.isoformat(),
        "expires_at": int(expires_at.timestamp()),
        "status": "pending",
    }
    put_url = create_upload_url(record)
    create_upload_session(record)
    return UploadIntentResponse(
        upload_id=upload_id,
        capture_session_id=capture_session_id,
        put_url=put_url,
        required_headers={
            "Content-Type": payload.content_type,
            "x-amz-checksum-sha256": payload.checksum_sha256,
        },
        expires_at=expires_at,
    )


def _complete_report(payload: CreateReportRequest) -> ReportView:
    upload = get_upload_session(payload.upload_id)
    if upload is None:
        raise HTTPException(status_code=404, detail="Upload session not found")
    if upload["status"] != "pending" or int(upload["expires_at"]) < int(datetime.now(timezone.utc).timestamp()):
        raise UploadSessionConflictError("This upload has expired or has already been used.")

    verify_uploaded_media(upload)
    received_at = datetime.now(timezone.utc).isoformat()
    report_id = str(uuid4())
    permanent_object_key = promote_uploaded_media(upload, report_id)
    report = {
        "report_id": report_id,
        "record_type": "community_report",
        "destination_id": upload["destination_id"],
        "zone_id": upload["zone_id"],
        "category": payload.category,
        "headline": payload.headline,
        "description": payload.description,
        "content_type": upload["content_type"],
        "size_bytes": upload["size_bytes"],
        "checksum_sha256": upload["checksum_sha256"],
        "capture_session_id": upload["capture_session_id"],
        "object_key": permanent_object_key,
        "received_at": received_at,
        "device_capture_time": payload.device_capture_time.isoformat() if payload.device_capture_time else None,
        "moderation_status": "pending_review",
        "trust_status": "community_reported",
        "moderation_assist_status": "not_requested",
        "moderation_assist_labels": [],
        "automated_moderation_consent": payload.automated_moderation_consent,
        "destination_status_time": f"pending_review#{received_at}",
    }
    try:
        complete_report_transaction(upload, report)
    except (DuplicateReportError, UploadSessionConflictError):
        try:
            discard_media_object(permanent_object_key)
        except (BotoCoreError, ClientError):
            pass
        raise
    try:
        discard_media_object(upload["object_key"])
    except (BotoCoreError, ClientError):
        # Incoming objects are covered by the one-day S3 lifecycle rule.
        pass
    if payload.automated_moderation_consent:
        assist = begin_assist(
            bucket=media_bucket(),
            object_key=permanent_object_key,
            content_type=upload["content_type"],
            report_id=report_id,
            opted_in=True,
        )
        try:
            report = update_moderation_assist(report_id, assist) or {**report, **assist}
        except (BotoCoreError, ClientError):
            report = {**report, "moderation_assist_status": "unavailable", "moderation_assist_labels": []}
    return _report_view(report)


def _require_reviewer(provided_token: str | None) -> str:
    return require_distinct_operator(
        provided_token=provided_token,
        token_env="VAAYA_REVIEWER_TOKEN",
        identity_env="VAAYA_REVIEWER_ID",
        other_token_envs=("VAAYA_STEWARD_TOKEN", "VAAYA_SOURCE_CURATOR_TOKEN", "VAAYA_DEMO_PARTNER_TOKEN"),
        other_identity_envs=("VAAYA_STEWARD_ID", "VAAYA_SOURCE_CURATOR_ID"),
        role_label="Reviewer",
    )


@router.post("/media/upload-url", response_model=UploadIntentResponse, status_code=201)
async def report_upload_url(payload: UploadIntentRequest) -> UploadIntentResponse:
    _get_zone(payload.destination_id, payload.zone_id)
    try:
        return await asyncio.to_thread(_create_upload_intent, payload)
    except DuplicateReportError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except StorageNotConfiguredError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except (BotoCoreError, ClientError) as error:
        raise HTTPException(status_code=503, detail="Private media storage is temporarily unavailable.") from error


@router.post("/reports", response_model=ReportView, status_code=201)
async def create_report(payload: CreateReportRequest) -> ReportView:
    try:
        return await asyncio.to_thread(_complete_report, payload)
    except HTTPException:
        raise
    except DuplicateReportError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except UploadSessionConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except InvalidUploadedMediaError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except StorageNotConfiguredError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except (BotoCoreError, ClientError) as error:
        raise HTTPException(status_code=503, detail="The report could not be saved. Please try again later.") from error


@router.get("/reports", response_model=list[ReportView])
async def destination_report_feed(
    destination_id: str = Query(min_length=2),
    zone_id: str | None = None,
    limit: int = Query(default=30, ge=1, le=50),
) -> list[ReportView]:
    if get_destination(destination_id) is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    if zone_id:
        _get_zone(destination_id, zone_id)
    try:
        items = await asyncio.to_thread(list_public_reports, destination_id, zone_id, limit)
        return [_report_view(item) for item in items]
    except StorageNotConfiguredError as error:
        raise HTTPException(status_code=503, detail="Community reports are not configured on this API.") from error
    except (BotoCoreError, ClientError) as error:
        raise HTTPException(status_code=503, detail="Community reports are temporarily unavailable.") from error


@router.get("/review/reports", response_model=list[ReportView])
async def reviewer_report_queue(
    limit: int = Query(default=50, ge=1, le=100),
    reviewer_access: str | None = Header(default=None, alias="X-VAAYA-Reviewer-Token"),
) -> list[ReportView]:
    _require_reviewer(reviewer_access)
    try:
        items = await asyncio.to_thread(list_pending_reports, limit)
        return [_report_view(item, include_moderation_assist=True) for item in items]
    except StorageNotConfiguredError as error:
        raise HTTPException(status_code=503, detail="Community reports are not configured on this API.") from error
    except (BotoCoreError, ClientError) as error:
        raise HTTPException(status_code=503, detail="The review queue is temporarily unavailable.") from error


@router.post("/review/reports/{report_id}", response_model=ReportView)
async def decide_report(
    report_id: str,
    payload: ReviewDecision,
    reviewer_access: str | None = Header(default=None, alias="X-VAAYA-Reviewer-Token"),
) -> ReportView:
    reviewer_id = _require_reviewer(reviewer_access)
    try:
        item = await asyncio.to_thread(
            review_report,
            report_id,
            payload.decision,
            reviewer_id,
            payload.reason,
        )
        if item is None:
            raise HTTPException(status_code=404, detail="Report not found")
        if payload.decision == "rejected" and item.get("object_key"):
            try:
                await asyncio.to_thread(tag_media_moderation, item["object_key"], "rejected")
            except (BotoCoreError, ClientError):
                logger.warning("Failed to apply rejected media retention tag for report %s", report_id)
        return _report_view(item)
    except HTTPException:
        raise
    except UploadSessionConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except StorageNotConfiguredError as error:
        raise HTTPException(status_code=503, detail="Community reports are not configured on this API.") from error
    except (BotoCoreError, ClientError) as error:
        raise HTTPException(status_code=503, detail="The review action could not be saved.") from error


@router.post("/review/reports/{report_id}/moderation-assist/refresh", response_model=ReportView)
async def refresh_report_moderation_assist(
    report_id: str,
    reviewer_access: str | None = Header(default=None, alias="X-VAAYA-Reviewer-Token"),
) -> ReportView:
    _require_reviewer(reviewer_access)
    try:
        item = await asyncio.to_thread(get_report, report_id)
        if item is None:
            raise HTTPException(status_code=404, detail="Report not found")
        if item.get("moderation_status") != "pending_review":
            raise HTTPException(status_code=409, detail="Only pending reports can refresh moderation assistance.")
        job_id = item.get("moderation_job_id")
        if job_id and item.get("moderation_assist_status") == "in_progress":
            assist = await asyncio.to_thread(refresh_video_assist, job_id)
            item = await asyncio.to_thread(update_moderation_assist, report_id, assist) or {**item, **assist}
        return _report_view(item, include_moderation_assist=True)
    except HTTPException:
        raise
    except StorageNotConfiguredError as error:
        raise HTTPException(status_code=503, detail="Community reports are not configured on this API.") from error
    except (BotoCoreError, ClientError) as error:
        raise HTTPException(status_code=503, detail="The moderation assistance status is temporarily unavailable.") from error
