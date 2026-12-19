import asyncio
import hmac
from typing import Any, NoReturn

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Header, HTTPException, Query

from app.schemas.mission import (
    MissionCreateRequest,
    MissionMemberJoinRequest,
    MissionMemberJoinResponse,
    MissionMemberView,
    MissionReviewDecision,
    MissionReviewView,
    MissionTemplate,
    MissionView,
)
from app.services.destination_catalog import get_destination
from app.services.mission_catalog import get_mission_template, list_mission_templates
from app.services.mission_repository import (
    MissionConflictError,
    MissionPermissionError,
    MissionStorageNotConfiguredError,
    create_mission,
    get_mission,
    join_mission,
    list_mission_roster,
    list_missions_for_review,
    list_public_missions,
    list_steward_missions,
    review_mission,
    start_mission,
    steward_identity,
    steward_token,
    submit_mission,
)
from app.services.report_repository import reviewer_identity, reviewer_token
from app.services.zone_catalog import list_zones
from app.services.participant_profiles import (
    ParticipantProfilePermissionError,
    ParticipantProfileStorageNotConfiguredError,
)

router = APIRouter(tags=["community missions"])


def _public_view(item: dict[str, Any]) -> MissionView:
    zone = next((zone for zone in list_zones(item["destination_id"]) if zone.id == item["zone_id"]), None)
    return MissionView(
        mission_id=item["mission_id"],
        destination_id=item["destination_id"],
        zone_id=item["zone_id"],
        zone_name=zone.name if zone else "Visitor area",
        title=item["title"],
        description=item["description"],
        mission_type=item["mission_type"],
        status=item["status"],
        safety_class=item["safety_class"],
        safety_instructions=item["public_safety_instructions"],
        starts_at=item.get("starts_at"),
        ends_at=item.get("ends_at"),
        permission_status=item["permission_status"],
        requires_handover=item["requires_handover"],
        participant_count=int(item.get("participant_count", 0)),
        reward_issue_status=item.get("reward_issue_status"),
        created_at=item["created_at"],
        updated_at=item["updated_at"],
    )


def _review_view(item: dict[str, Any]) -> MissionReviewView:
    view = _public_view(item).model_dump()
    return MissionReviewView(
        **view,
        organizer_id=item["organizer_id"],
        steward_safety_plan=item["steward_safety_plan"],
        review_reason=item.get("review_reason"),
        reviewed_at=item.get("reviewed_at"),
        permission_reference=item.get("permission_reference"),
        handover_partner=item.get("handover_partner"),
        meeting_latitude=item.get("meeting_latitude"),
        meeting_longitude=item.get("meeting_longitude"),
        checkin_radius_m=item.get("checkin_radius_m"),
    )


def _require_steward(provided_token: str | None) -> str:
    expected = steward_token()
    identity = steward_identity()
    if expected is None or identity is None:
        raise HTTPException(status_code=503, detail="The steward workspace is not configured on this API.")
    if provided_token is None or not hmac.compare_digest(expected, provided_token):
        raise HTTPException(status_code=403, detail="Steward access was not accepted.")
    if identity == reviewer_identity():
        raise HTTPException(status_code=503, detail="Steward and reviewer identities must be different.")
    return identity


def _require_reviewer(provided_token: str | None) -> str:
    expected = reviewer_token()
    identity = reviewer_identity()
    if expected is None or identity is None:
        raise HTTPException(status_code=503, detail="The mission review queue is not configured on this API.")
    if provided_token is None or not hmac.compare_digest(expected, provided_token):
        raise HTTPException(status_code=403, detail="Reviewer access was not accepted.")
    return identity


def _validate_scope(destination_id: str, zone_id: str) -> None:
    if get_destination(destination_id) is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    if not any(zone.id == zone_id for zone in list_zones(destination_id)):
        raise HTTPException(status_code=404, detail="Zone not found for this destination")


def _raise_mission_error(error: Exception) -> NoReturn:
    if isinstance(error, MissionStorageNotConfiguredError):
        raise HTTPException(status_code=503, detail=str(error)) from error
    if isinstance(error, MissionPermissionError):
        raise HTTPException(status_code=403, detail=str(error)) from error
    if isinstance(error, ParticipantProfilePermissionError):
        raise HTTPException(status_code=403, detail=str(error)) from error
    if isinstance(error, ParticipantProfileStorageNotConfiguredError):
        raise HTTPException(status_code=503, detail=str(error)) from error
    if isinstance(error, MissionConflictError):
        raise HTTPException(status_code=409, detail=str(error)) from error
    if isinstance(error, KeyError):
        raise HTTPException(status_code=404, detail="Mission not found") from error
    if isinstance(error, (BotoCoreError, ClientError)):
        raise HTTPException(status_code=503, detail="Mission services are temporarily unavailable.") from error
    raise error


@router.get("/mission-templates", response_model=list[MissionTemplate])
async def mission_templates(destination_id: str = Query(min_length=2)) -> list[MissionTemplate]:
    if get_destination(destination_id) is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    return list_mission_templates(destination_id)


@router.get("/missions", response_model=list[MissionView])
async def destination_missions(destination_id: str = Query(min_length=2)) -> list[MissionView]:
    if get_destination(destination_id) is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    try:
        records = await asyncio.to_thread(list_public_missions, destination_id)
        return [_public_view(record) for record in records]
    except Exception as error:
        _raise_mission_error(error)


@router.get("/missions/{mission_id}", response_model=MissionView)
async def public_mission(mission_id: str) -> MissionView:
    try:
        record = await asyncio.to_thread(get_mission, mission_id)
        if record is None or record["status"] not in {
            "recruiting", "active", "evidence_submitted", "handover_pending",
            "independent_review", "evidence_changes_requested", "approved_complete",
        }:
            raise HTTPException(status_code=404, detail="Mission not found")
        return _public_view(record)
    except HTTPException:
        raise
    except Exception as error:
        _raise_mission_error(error)


@router.post("/missions", response_model=MissionReviewView, status_code=201)
async def create_mission_draft(
    payload: MissionCreateRequest,
    steward_access: str | None = Header(default=None, alias="X-VAAYA-Steward-Token"),
) -> MissionReviewView:
    organizer_id = _require_steward(steward_access)
    _validate_scope(payload.destination_id, payload.zone_id)
    template = get_mission_template(payload.template_id)
    if template is None or template.destination_id != payload.destination_id:
        raise HTTPException(status_code=422, detail="Choose a mission template for this destination.")
    try:
        record = await asyncio.to_thread(create_mission, payload, template, organizer_id)
        return _review_view(record)
    except Exception as error:
        _raise_mission_error(error)


@router.get("/steward/missions", response_model=list[MissionReviewView])
async def steward_missions(
    steward_access: str | None = Header(default=None, alias="X-VAAYA-Steward-Token"),
) -> list[MissionReviewView]:
    organizer_id = _require_steward(steward_access)
    try:
        records = await asyncio.to_thread(list_steward_missions, organizer_id)
        return [_review_view(record) for record in records]
    except Exception as error:
        _raise_mission_error(error)


@router.post("/missions/{mission_id}/submit", response_model=MissionReviewView)
async def submit_mission_draft(
    mission_id: str,
    steward_access: str | None = Header(default=None, alias="X-VAAYA-Steward-Token"),
) -> MissionReviewView:
    organizer_id = _require_steward(steward_access)
    try:
        record = await asyncio.to_thread(submit_mission, mission_id, organizer_id)
        return _review_view(record)
    except Exception as error:
        _raise_mission_error(error)


@router.get("/review/missions", response_model=list[MissionReviewView])
async def mission_review_queue(
    limit: int = Query(default=30, ge=1, le=100),
    reviewer_access: str | None = Header(default=None, alias="X-VAAYA-Reviewer-Token"),
) -> list[MissionReviewView]:
    _require_reviewer(reviewer_access)
    try:
        records = await asyncio.to_thread(list_missions_for_review, limit)
        return [_review_view(record) for record in records]
    except Exception as error:
        _raise_mission_error(error)


@router.post("/review/missions/{mission_id}", response_model=MissionReviewView)
async def decide_mission(
    mission_id: str,
    payload: MissionReviewDecision,
    reviewer_access: str | None = Header(default=None, alias="X-VAAYA-Reviewer-Token"),
) -> MissionReviewView:
    reviewer_id = _require_reviewer(reviewer_access)
    try:
        record = await asyncio.to_thread(review_mission, mission_id, payload.decision, reviewer_id, payload.reason)
        return _review_view(record)
    except Exception as error:
        _raise_mission_error(error)


@router.post("/missions/{mission_id}/start", response_model=MissionView)
async def activate_mission(
    mission_id: str,
    steward_access: str | None = Header(default=None, alias="X-VAAYA-Steward-Token"),
) -> MissionView:
    organizer_id = _require_steward(steward_access)
    try:
        record = await asyncio.to_thread(start_mission, mission_id, organizer_id)
        return _public_view(record)
    except Exception as error:
        _raise_mission_error(error)


@router.post("/missions/{mission_id}/join", response_model=MissionMemberJoinResponse, status_code=201)
async def join_destination_mission(mission_id: str, payload: MissionMemberJoinRequest) -> MissionMemberJoinResponse:
    try:
        record = await asyncio.to_thread(
            join_mission,
            mission_id,
            payload.display_name,
            payload.participant_id,
            payload.participant_profile_token,
        )
        return MissionMemberJoinResponse(**record)
    except Exception as error:
        _raise_mission_error(error)


@router.get("/missions/{mission_id}/roster", response_model=list[MissionMemberView])
async def mission_roster(
    mission_id: str,
    steward_access: str | None = Header(default=None, alias="X-VAAYA-Steward-Token"),
) -> list[MissionMemberView]:
    organizer_id = _require_steward(steward_access)
    try:
        mission = await asyncio.to_thread(get_mission, mission_id)
        if mission is None:
            raise HTTPException(status_code=404, detail="Mission not found")
        if mission["organizer_id"] != organizer_id:
            raise HTTPException(status_code=403, detail="Only the mission organiser can view its roster.")
        records = await asyncio.to_thread(list_mission_roster, mission_id)
        return [MissionMemberView(**{key: record[key] for key in ("member_id", "display_name", "joined_at")}) for record in records]
    except HTTPException:
        raise
    except Exception as error:
        _raise_mission_error(error)
