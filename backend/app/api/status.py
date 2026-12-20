import asyncio
from typing import Any, NoReturn

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, HTTPException, Query

from app.schemas.status import (
    AlertSubscriptionRequest,
    AlertSubscriptionView,
    DestinationOperationalStatus,
    StatusEventSummary,
    StatusEvidenceDetail,
)
from app.services.destination_catalog import get_destination
from app.services.status_engine import resolve_route_meta
from app.services.status_repository import (
    StatusConflictError,
    StatusStorageNotConfiguredError,
    create_alert_subscription,
    get_entity_status,
    get_status_evidence,
    list_active_alerts,
)

router = APIRouter(tags=["operational status"])


def _raise_status_error(error: Exception) -> NoReturn:
    if isinstance(error, StatusStorageNotConfiguredError):
        raise HTTPException(status_code=503, detail=str(error)) from error
    if isinstance(error, StatusConflictError):
        raise HTTPException(status_code=409, detail=str(error)) from error
    if isinstance(error, (BotoCoreError, ClientError)):
        raise HTTPException(status_code=503, detail="Operational status records are temporarily unavailable.") from error
    raise error


@router.get("/destinations/{destination_id}/status", response_model=DestinationOperationalStatus)
async def destination_operational_status(destination_id: str) -> DestinationOperationalStatus:
    destination = get_destination(destination_id)
    if destination is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    try:
        record = await asyncio.to_thread(
            get_entity_status,
            f"destination#{destination_id}",
            destination_id,
            destination.name,
        )
        return DestinationOperationalStatus(**record)
    except Exception as error:
        _raise_status_error(error)


@router.get("/routes/{route_id}/status", response_model=DestinationOperationalStatus)
async def route_operational_status(route_id: str) -> DestinationOperationalStatus:
    route = resolve_route_meta(route_id)
    if route is None:
        raise HTTPException(status_code=404, detail="Corridor or route not found")
    try:
        record = await asyncio.to_thread(
            get_entity_status,
            route["entity_key"],
            route["destination_id"],
            route["label"],
        )
        return DestinationOperationalStatus(**record)
    except Exception as error:
        _raise_status_error(error)


@router.get("/alerts", response_model=list[StatusEventSummary])
async def destination_alerts(
    destination_id: str = Query(..., min_length=2),
    limit: int = Query(default=20, ge=1, le=50),
) -> list[StatusEventSummary]:
    if get_destination(destination_id) is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    try:
        items = await asyncio.to_thread(list_active_alerts, destination_id, limit)
        return [StatusEventSummary(**item) for item in items]
    except Exception as error:
        _raise_status_error(error)


@router.post("/subscriptions", response_model=AlertSubscriptionView, status_code=201)
async def register_alert_subscription(payload: AlertSubscriptionRequest) -> AlertSubscriptionView:
    if get_destination(payload.destination_id) is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    try:
        record: dict[str, Any] = await asyncio.to_thread(create_alert_subscription, payload)
        return AlertSubscriptionView(**record)
    except Exception as error:
        _raise_status_error(error)


@router.get("/evidence/{status_event_id}", response_model=StatusEvidenceDetail)
async def status_evidence_detail(status_event_id: str) -> StatusEvidenceDetail:
    try:
        record = await asyncio.to_thread(get_status_evidence, status_event_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Status evidence record not found")
        return StatusEvidenceDetail(**record)
    except HTTPException:
        raise
    except Exception as error:
        _raise_status_error(error)
