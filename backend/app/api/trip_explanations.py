import asyncio

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, HTTPException

from app.schemas.trip_explanation import TripExplanationRequest, TripExplanationResponse
from app.services.destination_catalog import get_destination
from app.services.place_catalog import list_places, list_sources
from app.services.trip_explanation import (
    TripExplanationDisabledError,
    TripExplanationUnavailableError,
    explain_trip_impact,
    is_enabled,
)

router = APIRouter(tags=["trip impact"])


@router.get("/trip-impact/explanation/status")
async def trip_explanation_status() -> dict[str, bool]:
    return {"enabled": is_enabled()}


@router.post("/trip-impact/explanation", response_model=TripExplanationResponse)
async def create_trip_impact_explanation(payload: TripExplanationRequest) -> TripExplanationResponse:
    destination = get_destination(payload.destination_id)
    if destination is None:
        raise HTTPException(status_code=404, detail="Destination not found")

    places = list_places(payload.destination_id)
    impacted = next((place for place in places if place.id == payload.impacted_place_id), None)
    alternative = next(
        (place for place in places if place.id == payload.alternative_place_id),
        None,
    ) if payload.alternative_place_id else None
    if impacted is None:
        raise HTTPException(status_code=404, detail="Impacted place is not in this destination pack")
    if payload.alternative_place_id and alternative is None:
        raise HTTPException(status_code=404, detail="Alternative place is not in this destination pack")
    if alternative and alternative.id == impacted.id:
        raise HTTPException(status_code=422, detail="Alternative must differ from the impacted place")

    source = None
    if payload.source_id:
        if payload.source_id not in impacted.source_ids:
            raise HTTPException(status_code=422, detail="Source is not linked to the impacted place")
        source = next((item for item in list_sources(payload.destination_id) if item.id == payload.source_id), None)
        if source is None:
            raise HTTPException(status_code=422, detail="Source is not available in this destination pack")

    context = {
        "event_label": payload.event_label,
        "destination": {"name": destination.name, "region": destination.region},
        "impacted_place": {"name": impacted.name, "zone_id": impacted.zone_id, "summary": impacted.summary},
        "alternative_place": (
            {"name": alternative.name, "zone_id": alternative.zone_id, "summary": alternative.summary}
            if alternative else None
        ),
        "source_context": (
            {
                "name": source.name,
                "url": source.url,
                "checked_at": source.checked_at,
                "limitations": source.limitations,
            }
            if source else None
        ),
        "source_change_details": None,
    }
    try:
        result = await asyncio.to_thread(explain_trip_impact, context)
        return TripExplanationResponse(**result)
    except TripExplanationDisabledError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except TripExplanationUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except (BotoCoreError, ClientError) as error:
        raise HTTPException(status_code=503, detail="Bedrock could not generate an explanation right now.") from error
