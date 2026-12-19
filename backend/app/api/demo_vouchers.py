import asyncio
import hmac
import os
from typing import NoReturn

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, Header, HTTPException, Query

from app.schemas.demo_voucher import (
    DemoVoucherIssue,
    DemoVoucherOffer,
    DemoVoucherPartnerRecord,
    DemoVoucherRedeemRequest,
    DemoVoucherRedeemResult,
)
from app.services.demo_voucher_repository import (
    DemoVoucherConflictError,
    DemoVoucherStorageNotConfiguredError,
    issue_demo_voucher,
    list_demo_partner_vouchers,
    list_demo_voucher_offers,
    list_participant_demo_vouchers,
    redeem_demo_voucher,
)
from app.services.destination_catalog import get_destination
from app.services.participant_profiles import (
    ParticipantProfilePermissionError,
    ParticipantProfileStorageNotConfiguredError,
    get_participant_profile,
)

router = APIRouter(tags=["demo vouchers"])


def _require_demo_partner(token: str | None) -> None:
    configured = os.getenv("VAAYA_DEMO_PARTNER_TOKEN", "").strip()
    if not configured:
        raise HTTPException(status_code=503, detail="The demo partner console is not configured.")
    if not token or not hmac.compare_digest(token, configured):
        raise HTTPException(status_code=403, detail="Demo partner access was not accepted.")


def _raise_voucher_error(error: Exception) -> NoReturn:
    if isinstance(error, (DemoVoucherStorageNotConfiguredError, ParticipantProfileStorageNotConfiguredError)):
        raise HTTPException(status_code=503, detail=str(error)) from error
    if isinstance(error, ParticipantProfilePermissionError):
        raise HTTPException(status_code=403, detail=str(error)) from error
    if isinstance(error, DemoVoucherConflictError):
        raise HTTPException(status_code=409, detail=str(error)) from error
    if isinstance(error, KeyError):
        raise HTTPException(status_code=404, detail="Voucher offer or code not found.") from error
    if isinstance(error, (BotoCoreError, ClientError)):
        raise HTTPException(status_code=503, detail="Demo voucher records are temporarily unavailable.") from error
    raise error


@router.get("/demo-vouchers", response_model=list[DemoVoucherOffer])
async def demo_voucher_catalog(destination_id: str | None = Query(default=None)) -> list[DemoVoucherOffer]:
    if destination_id and get_destination(destination_id) is None:
        raise HTTPException(status_code=404, detail="Destination not found.")
    return [DemoVoucherOffer(**offer) for offer in list_demo_voucher_offers(destination_id)]


@router.get("/demo-vouchers/me", response_model=list[DemoVoucherIssue])
async def participant_demo_vouchers(
    participant_id: str | None = Header(default=None, alias="X-VAAYA-Participant-ID"),
    participant_profile_token: str | None = Header(default=None, alias="X-VAAYA-Participant-Profile-Token"),
) -> list[DemoVoucherIssue]:
    if not participant_id or not participant_profile_token:
        raise HTTPException(status_code=403, detail="Participant profile access was not accepted.")
    try:
        await asyncio.to_thread(get_participant_profile, participant_id, participant_profile_token)
        records = await asyncio.to_thread(list_participant_demo_vouchers, participant_id)
        return [DemoVoucherIssue(**record) for record in records]
    except Exception as error:
        _raise_voucher_error(error)


@router.post("/demo-vouchers/{offer_id}/claim", response_model=DemoVoucherIssue, status_code=201)
async def claim_demo_voucher(
    offer_id: str,
    participant_id: str | None = Header(default=None, alias="X-VAAYA-Participant-ID"),
    participant_profile_token: str | None = Header(default=None, alias="X-VAAYA-Participant-Profile-Token"),
) -> DemoVoucherIssue:
    if not participant_id or not participant_profile_token:
        raise HTTPException(status_code=403, detail="Participant profile access was not accepted.")
    try:
        await asyncio.to_thread(get_participant_profile, participant_id, participant_profile_token)
        record = await asyncio.to_thread(issue_demo_voucher, participant_id, offer_id)
        return DemoVoucherIssue(**record)
    except Exception as error:
        _raise_voucher_error(error)


@router.get("/demo-voucher-partner/vouchers", response_model=list[DemoVoucherPartnerRecord])
async def demo_partner_vouchers(
    destination_id: str = Query(...),
    partner_access: str | None = Header(default=None, alias="X-VAAYA-Demo-Partner-Token"),
) -> list[DemoVoucherPartnerRecord]:
    _require_demo_partner(partner_access)
    if get_destination(destination_id) is None:
        raise HTTPException(status_code=404, detail="Destination not found.")
    try:
        records = await asyncio.to_thread(list_demo_partner_vouchers, destination_id)
        return [DemoVoucherPartnerRecord(**record) for record in records]
    except Exception as error:
        _raise_voucher_error(error)


@router.post("/demo-voucher-partner/redeem", response_model=DemoVoucherRedeemResult)
async def redeem_demo_partner_voucher(
    payload: DemoVoucherRedeemRequest,
    partner_access: str | None = Header(default=None, alias="X-VAAYA-Demo-Partner-Token"),
) -> DemoVoucherRedeemResult:
    _require_demo_partner(partner_access)
    try:
        record = await asyncio.to_thread(redeem_demo_voucher, payload.code)
        return DemoVoucherRedeemResult(**record)
    except Exception as error:
        _raise_voucher_error(error)
