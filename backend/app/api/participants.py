import asyncio

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Header, HTTPException

from app.schemas.mission import ParticipantProfileCreateResponse, ParticipantProfileView
from app.services.participant_profiles import (
    ParticipantProfilePermissionError,
    ParticipantProfileStorageNotConfiguredError,
    create_participant_profile,
    get_participant_profile,
    public_profile,
)

router = APIRouter(tags=["pseudonymous participant profile"])


@router.post("/participants/profile", response_model=ParticipantProfileCreateResponse, status_code=201)
async def create_profile() -> ParticipantProfileCreateResponse:
    try:
        record, token = await asyncio.to_thread(create_participant_profile)
        return ParticipantProfileCreateResponse(**record, participant_profile_token=token)
    except ParticipantProfileStorageNotConfiguredError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except (BotoCoreError, ClientError) as error:
        raise HTTPException(status_code=503, detail="Participant profiles are temporarily unavailable.") from error


@router.get("/participants/profile", response_model=ParticipantProfileView)
async def read_profile(
    participant_id: str | None = Header(default=None, alias="X-VAAYA-Participant-ID"),
    profile_token: str | None = Header(default=None, alias="X-VAAYA-Participant-Profile-Token"),
) -> ParticipantProfileView:
    if not participant_id or not profile_token:
        raise HTTPException(status_code=403, detail="Participant profile access was not accepted.")
    try:
        record = await asyncio.to_thread(get_participant_profile, participant_id, profile_token)
        return ParticipantProfileView(**public_profile(record))
    except ParticipantProfileStorageNotConfiguredError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except ParticipantProfilePermissionError as error:
        raise HTTPException(status_code=403, detail=str(error)) from error
    except (BotoCoreError, ClientError) as error:
        raise HTTPException(status_code=503, detail="Participant profiles are temporarily unavailable.") from error
