import asyncio
from typing import NoReturn

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Header, HTTPException

from app.api.missions import _require_steward
from app.schemas.reward import RewardWallet
from app.services.mission_repository import (
    MissionPermissionError,
    MissionStorageNotConfiguredError,
    get_mission,
)
from app.services.participant_profiles import (
    ParticipantProfilePermissionError,
    ParticipantProfileStorageNotConfiguredError,
    get_participant_profile,
)
from app.services.reward_repository import (
    RewardConfigurationError,
    RewardIssuanceConflictError,
    RewardStorageNotConfiguredError,
    get_reward_wallet,
    issue_mission_rewards,
)

router = APIRouter(tags=["verified rewards"])


def _raise_reward_error(error: Exception) -> NoReturn:
    if isinstance(error, (RewardStorageNotConfiguredError, RewardConfigurationError, MissionStorageNotConfiguredError, ParticipantProfileStorageNotConfiguredError)):
        raise HTTPException(status_code=503, detail=str(error)) from error
    if isinstance(error, (ParticipantProfilePermissionError, MissionPermissionError)):
        raise HTTPException(status_code=403, detail=str(error)) from error
    if isinstance(error, RewardIssuanceConflictError):
        raise HTTPException(status_code=409, detail=str(error)) from error
    if isinstance(error, KeyError):
        raise HTTPException(status_code=404, detail="Mission not found") from error
    if isinstance(error, (BotoCoreError, ClientError)):
        raise HTTPException(status_code=503, detail="Reward records are temporarily unavailable.") from error
    raise error


@router.get("/rewards/me", response_model=RewardWallet)
async def participant_reward_wallet(
    participant_id: str | None = Header(default=None, alias="X-VAAYA-Participant-ID"),
    participant_profile_token: str | None = Header(default=None, alias="X-VAAYA-Participant-Profile-Token"),
) -> RewardWallet:
    if not participant_id or not participant_profile_token:
        raise HTTPException(status_code=403, detail="Participant profile access was not accepted.")
    try:
        await asyncio.to_thread(get_participant_profile, participant_id, participant_profile_token)
        wallet = await asyncio.to_thread(get_reward_wallet, participant_id)
        return RewardWallet(**wallet)
    except Exception as error:
        _raise_reward_error(error)


@router.post("/steward/missions/{mission_id}/rewards/reconcile")
async def reconcile_mission_rewards(
    mission_id: str,
    steward_access: str | None = Header(default=None, alias="X-VAAYA-Steward-Token"),
) -> dict[str, object]:
    organizer_id = _require_steward(steward_access)
    try:
        mission = await asyncio.to_thread(get_mission, mission_id)
        if mission is None:
            raise HTTPException(status_code=404, detail="Mission not found")
        if mission.get("organizer_id") != organizer_id:
            raise HTTPException(status_code=403, detail="Only the mission organiser can retry reward issuance.")
        if mission.get("status") != "approved_complete":
            raise HTTPException(status_code=409, detail="Rewards are available only for an independently approved mission.")
        return await asyncio.to_thread(issue_mission_rewards, mission_id)
    except HTTPException:
        raise
    except Exception as error:
        _raise_reward_error(error)
