import asyncio
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Any, NoReturn
from uuid import uuid4

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Header, HTTPException, Query

from app.api.missions import _require_reviewer, _require_steward, _review_view
from app.schemas.mission import MissionReviewView
from app.schemas.mission_evidence import (
    CreateMissionEvidenceRequest,
    HandoverRequest,
    HandoverView,
    MissionBatchCreateRequest,
    MissionBatchScanRequest,
    MissionBatchScanView,
    MissionBatchView,
    MissionCheckinRequest,
    MissionCheckinView,
    MissionEvidenceReviewDecision,
    MissionEvidenceUploadRequest,
    MissionEvidenceUploadResponse,
    MissionEvidenceView,
)
from app.services.aws_storage import StorageNotConfiguredError
from app.services.media_storage import (
    InvalidUploadedMediaError,
    UPLOAD_URL_TTL_SECONDS,
    create_media_view_url,
    create_upload_url,
    discard_media_object,
    promote_mission_evidence_media,
    verify_uploaded_media,
)
from app.services.mission_evidence_repository import (
    MissionConflictError,
    MissionPermissionError,
    MissionStorageNotConfiguredError,
    create_batch,
    create_evidence_record,
    create_handover,
    ensure_evidence_checksum_available,
    list_missions_for_evidence_review,
    list_mission_records,
    record_checkin,
    record_batch_scan,
    review_mission_evidence,
    submit_mission_evidence,
    validate_evidence_upload,
    validate_participant,
)
from app.services.mission_repository import get_mission
from app.services.participant_profiles import (
    ParticipantProfilePermissionError,
    ParticipantProfileStorageNotConfiguredError,
)
from app.services.report_repository import create_upload_session, get_upload_session
from app.services.reward_repository import (
    issue_mission_rewards,
)

router = APIRouter(tags=["mission evidence and handover"])
logger = logging.getLogger(__name__)


def _artifact_table_name() -> str:
    name = os.getenv("VAAYA_MISSION_RECORDS_TABLE", "").strip()
    if not name:
        raise MissionStorageNotConfiguredError("Mission evidence, check-in and handover storage is not configured.")
    return name


def _upload_table_name() -> str:
    name = os.getenv("VAAYA_UPLOADS_TABLE", "").strip()
    if not name:
        raise StorageNotConfiguredError("Mission evidence needs the private upload-session table.")
    return name


def _evidence_view(item: dict[str, Any]) -> MissionEvidenceView:
    return MissionEvidenceView(
        evidence_id=item["evidence_id"],
        mission_id=item["mission_id"],
        member_id=item["member_id"],
        stage=item["stage"],
        headline=item["headline"],
        notes=item.get("notes", ""),
        content_type=item["content_type"],
        size_bytes=int(item["size_bytes"]),
        checksum_sha256=item["checksum_sha256"],
        received_at=item["received_at"],
        device_capture_time=item.get("device_capture_time"),
        media_url=create_media_view_url(item["object_key"]),
    )


def _checkin_view(item: dict[str, Any]) -> MissionCheckinView:
    return MissionCheckinView(
        record_id=item["record_id"],
        mission_id=item["mission_id"],
        member_id=item["member_id"],
        checkpoint=item["checkpoint"],
        recorded_at=item["recorded_at"],
        distance_m=int(item["distance_m"]),
        accuracy_m=float(item["accuracy_m"]),
    )


def _batch_view(item: dict[str, Any]) -> MissionBatchView:
    return MissionBatchView(**{
        key: item[key]
        for key in ("batch_id", "mission_id", "label_code", "material_category", "label", "status", "collected_at", "handover_id")
        if key in item
    })


def _batch_scan_view(item: dict[str, Any]) -> MissionBatchScanView:
    return MissionBatchScanView(
        record_id=item["record_id"],
        mission_id=item["mission_id"],
        member_id=item["member_id"],
        batch_id=item["batch_id"],
        label_code=item["label_code"],
        scanned_at=item["scanned_at"],
        already_scanned=bool(item.get("already_scanned", False)),
    )


def _handover_view(item: dict[str, Any]) -> HandoverView:
    return HandoverView(**{
        key: item[key]
        for key in ("handover_id", "mission_id", "partner", "batch_ids", "receipt_reference", "measured_weight_kg", "recorded_at")
        if key in item
    })


def _private_records(mission_id: str) -> dict[str, Any]:
    records = list_mission_records(mission_id)
    return {
        "checkins": [_checkin_view(record) for record in records if record.get("record_type") == "checkin"],
        "evidence": [_evidence_view(record) for record in records if record.get("record_type") == "evidence"],
        "batches": [_batch_view(record) for record in records if record.get("record_type") == "batch"],
        "batch_scans": [_batch_scan_view(record) for record in records if record.get("record_type") == "batch_scan"],
        "handovers": [_handover_view(record) for record in records if record.get("record_type") == "handover"],
    }


def _raise_evidence_error(error: Exception) -> NoReturn:
    if isinstance(error, MissionStorageNotConfiguredError):
        raise HTTPException(status_code=503, detail=str(error)) from error
    if isinstance(error, ParticipantProfileStorageNotConfiguredError):
        raise HTTPException(status_code=503, detail=str(error)) from error
    if isinstance(error, ParticipantProfilePermissionError):
        raise HTTPException(status_code=403, detail=str(error)) from error
    if isinstance(error, StorageNotConfiguredError):
        raise HTTPException(status_code=503, detail=str(error)) from error
    if isinstance(error, MissionPermissionError):
        raise HTTPException(status_code=403, detail=str(error)) from error
    if isinstance(error, MissionConflictError):
        raise HTTPException(status_code=409, detail=str(error)) from error
    if isinstance(error, InvalidUploadedMediaError):
        raise HTTPException(status_code=422, detail=str(error)) from error
    if isinstance(error, KeyError):
        raise HTTPException(status_code=404, detail="Mission not found") from error
    if isinstance(error, (BotoCoreError, ClientError)):
        raise HTTPException(status_code=503, detail="Mission evidence services are temporarily unavailable.") from error
    raise error


def _create_evidence_upload(mission_id: str, payload: MissionEvidenceUploadRequest) -> MissionEvidenceUploadResponse:
    validate_evidence_upload(mission_id, payload)
    ensure_evidence_checksum_available(payload.checksum_sha256)
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=UPLOAD_URL_TTL_SECONDS)
    upload_id = str(uuid4())
    upload = {
        "upload_id": upload_id,
        "upload_type": "mission_evidence",
        "mission_id": mission_id,
        "member_id": payload.member_id,
        "participant_id": payload.participant_id,
        "stage": payload.stage,
        "content_type": payload.content_type,
        "size_bytes": payload.size_bytes,
        "checksum_sha256": payload.checksum_sha256,
        "device_capture_time": payload.device_capture_time.isoformat() if payload.device_capture_time else None,
        "private_evidence_consent": payload.private_evidence_consent,
        "private_evidence_consent_recorded_at": now.isoformat(),
        "object_key": f"mission-evidence/incoming/{mission_id}/{upload_id}",
        "created_at": now.isoformat(),
        "expires_at": int(expires_at.timestamp()),
        "status": "pending",
    }
    put_url = create_upload_url(upload)
    create_upload_session(upload)
    return MissionEvidenceUploadResponse(
        upload_id=upload_id,
        put_url=put_url,
        required_headers={"Content-Type": payload.content_type, "x-amz-checksum-sha256": payload.checksum_sha256},
        expires_at=expires_at,
    )


def _complete_evidence(payload: CreateMissionEvidenceRequest) -> MissionEvidenceView:
    upload = get_upload_session(payload.upload_id)
    if upload is None or upload.get("upload_type") != "mission_evidence":
        raise HTTPException(status_code=404, detail="Mission evidence upload session not found")
    if upload["status"] != "pending" or int(upload["expires_at"]) < int(datetime.now(timezone.utc).timestamp()):
        raise MissionConflictError("This evidence upload expired or has already been used.")
    if upload["member_id"] != payload.member_id:
        raise MissionPermissionError("This upload belongs to another participant.")
    if upload.get("participant_id") != payload.participant_id:
        raise MissionPermissionError("This upload belongs to another participant profile.")
    validate_participant(upload["mission_id"], payload.member_id, payload.participant_id, payload.participant_profile_token)
    evidence_payload = MissionEvidenceUploadRequest(
        member_id=payload.member_id,
        participant_id=payload.participant_id,
        participant_profile_token=payload.participant_profile_token,
        stage=upload["stage"],
        content_type=upload["content_type"],
        size_bytes=int(upload["size_bytes"]),
        checksum_sha256=upload["checksum_sha256"],
        device_capture_time=datetime.fromisoformat(upload["device_capture_time"]) if upload.get("device_capture_time") else None,
        private_evidence_consent=bool(upload.get("private_evidence_consent")),
    )
    validate_evidence_upload(upload["mission_id"], evidence_payload)
    verify_uploaded_media(upload)
    evidence_id = str(uuid4())
    permanent_key = promote_mission_evidence_media(upload, evidence_id)
    artifact = {**upload, "object_key": permanent_key}
    try:
        evidence = create_evidence_record(
            upload,
            payload.headline,
            payload.notes,
            artifact,
            evidence_id,
            _artifact_table_name(),
            _upload_table_name(),
        )
    except Exception:
        try:
            discard_media_object(permanent_key)
        except (BotoCoreError, ClientError):
            pass
        raise
    try:
        discard_media_object(upload["object_key"])
    except (BotoCoreError, ClientError):
        pass
    return _evidence_view(evidence)


@router.post("/missions/{mission_id}/checkins", response_model=MissionCheckinView, status_code=201)
async def create_mission_checkin(mission_id: str, payload: MissionCheckinRequest) -> MissionCheckinView:
    try:
        record = await asyncio.to_thread(record_checkin, mission_id, payload)
        return _checkin_view(record)
    except Exception as error:
        _raise_evidence_error(error)


@router.post("/missions/{mission_id}/evidence/upload-url", response_model=MissionEvidenceUploadResponse, status_code=201)
async def mission_evidence_upload_url(mission_id: str, payload: MissionEvidenceUploadRequest) -> MissionEvidenceUploadResponse:
    try:
        return await asyncio.to_thread(_create_evidence_upload, mission_id, payload)
    except Exception as error:
        _raise_evidence_error(error)


@router.post("/missions/{mission_id}/evidence", response_model=MissionEvidenceView, status_code=201)
async def create_mission_evidence(mission_id: str, payload: CreateMissionEvidenceRequest) -> MissionEvidenceView:
    try:
        upload = await asyncio.to_thread(get_upload_session, payload.upload_id)
        if upload is None or upload.get("mission_id") != mission_id:
            raise HTTPException(status_code=404, detail="Mission evidence upload session not found")
        return await asyncio.to_thread(_complete_evidence, payload)
    except HTTPException:
        raise
    except Exception as error:
        _raise_evidence_error(error)


@router.post("/missions/{mission_id}/batches", response_model=MissionBatchView, status_code=201)
async def register_mission_batch(
    mission_id: str,
    payload: MissionBatchCreateRequest,
    steward_access: str | None = Header(default=None, alias="X-VAAYA-Steward-Token"),
) -> MissionBatchView:
    organizer_id = _require_steward(steward_access)
    try:
        record = await asyncio.to_thread(create_batch, mission_id, organizer_id, payload.material_category, payload.label)
        return _batch_view(record)
    except Exception as error:
        _raise_evidence_error(error)


@router.post("/missions/{mission_id}/batch-scans", response_model=MissionBatchScanView, status_code=201)
async def scan_mission_batch(mission_id: str, payload: MissionBatchScanRequest) -> MissionBatchScanView:
    try:
        record = await asyncio.to_thread(record_batch_scan, mission_id, payload)
        return _batch_scan_view(record)
    except Exception as error:
        _raise_evidence_error(error)


@router.post("/missions/{mission_id}/handover", response_model=HandoverView, status_code=201)
async def record_mission_handover(
    mission_id: str,
    payload: HandoverRequest,
    steward_access: str | None = Header(default=None, alias="X-VAAYA-Steward-Token"),
) -> HandoverView:
    organizer_id = _require_steward(steward_access)
    try:
        record = await asyncio.to_thread(create_handover, mission_id, organizer_id, payload)
        return _handover_view(record)
    except Exception as error:
        _raise_evidence_error(error)


@router.post("/missions/{mission_id}/evidence/submit", response_model=MissionReviewView)
async def submit_mission_evidence_for_review(
    mission_id: str,
    steward_access: str | None = Header(default=None, alias="X-VAAYA-Steward-Token"),
) -> MissionReviewView:
    organizer_id = _require_steward(steward_access)
    try:
        record = await asyncio.to_thread(submit_mission_evidence, mission_id, organizer_id)
        return _review_view(record)
    except Exception as error:
        _raise_evidence_error(error)


@router.get("/steward/missions/{mission_id}/records")
async def steward_mission_records(
    mission_id: str,
    steward_access: str | None = Header(default=None, alias="X-VAAYA-Steward-Token"),
) -> dict[str, Any]:
    organizer_id = _require_steward(steward_access)
    try:
        mission = await asyncio.to_thread(get_mission, mission_id)
        if mission is None:
            raise HTTPException(status_code=404, detail="Mission not found")
        if mission["organizer_id"] != organizer_id:
            raise HTTPException(status_code=403, detail="Only the mission organiser can view private evidence records.")
        return await asyncio.to_thread(_private_records, mission_id)
    except HTTPException:
        raise
    except Exception as error:
        _raise_evidence_error(error)


@router.get("/missions/{mission_id}/participant-records")
async def participant_mission_records(
    mission_id: str,
    member_id: str | None = Header(default=None, alias="X-VAAYA-Member-ID"),
    participant_id: str | None = Header(default=None, alias="X-VAAYA-Participant-ID"),
    participant_profile_token: str | None = Header(default=None, alias="X-VAAYA-Participant-Profile-Token"),
) -> dict[str, Any]:
    if not member_id or not participant_id or not participant_profile_token:
        raise HTTPException(status_code=403, detail="Participant access was not accepted.")
    try:
        await asyncio.to_thread(validate_participant, mission_id, member_id, participant_id, participant_profile_token)
        records = await asyncio.to_thread(list_mission_records, mission_id)
        return {
            "checkins": [_checkin_view(record) for record in records if record.get("record_type") == "checkin" and record.get("member_id") == member_id],
            "evidence": [_evidence_view(record) for record in records if record.get("record_type") == "evidence" and record.get("member_id") == member_id],
            "batch_scans": [_batch_scan_view(record) for record in records if record.get("record_type") == "batch_scan" and record.get("member_id") == member_id],
        }
    except Exception as error:
        _raise_evidence_error(error)


@router.get("/review/missions/evidence", response_model=list[MissionReviewView])
async def mission_evidence_review_queue(
    limit: int = Query(default=20, ge=1, le=50),
    reviewer_access: str | None = Header(default=None, alias="X-VAAYA-Reviewer-Token"),
) -> list[MissionReviewView]:
    _require_reviewer(reviewer_access)
    try:
        records = await asyncio.to_thread(list_missions_for_evidence_review, limit)
        return [_review_view(record) for record in records]
    except Exception as error:
        _raise_evidence_error(error)


@router.get("/review/missions/{mission_id}/evidence")
async def review_mission_records(
    mission_id: str,
    reviewer_access: str | None = Header(default=None, alias="X-VAAYA-Reviewer-Token"),
) -> dict[str, Any]:
    _require_reviewer(reviewer_access)
    try:
        mission = await asyncio.to_thread(get_mission, mission_id)
        if mission is None:
            raise HTTPException(status_code=404, detail="Mission not found")
        if mission["status"] != "independent_review":
            raise HTTPException(status_code=409, detail="Mission evidence is not waiting for review.")
        return await asyncio.to_thread(_private_records, mission_id)
    except HTTPException:
        raise
    except Exception as error:
        _raise_evidence_error(error)


@router.post("/review/missions/{mission_id}/evidence", response_model=MissionReviewView)
async def decide_mission_evidence(
    mission_id: str,
    payload: MissionEvidenceReviewDecision,
    reviewer_access: str | None = Header(default=None, alias="X-VAAYA-Reviewer-Token"),
) -> MissionReviewView:
    reviewer_id = _require_reviewer(reviewer_access)
    try:
        record = await asyncio.to_thread(review_mission_evidence, mission_id, payload.decision, reviewer_id, payload.reason)
        if payload.decision == "approve":
            try:
                await asyncio.to_thread(issue_mission_rewards, mission_id)
                record = await asyncio.to_thread(get_mission, mission_id) or record
            except Exception:
                logger.exception("Reward issuance remains pending after mission approval: %s", mission_id)
        return _review_view(record)
    except Exception as error:
        _raise_evidence_error(error)
