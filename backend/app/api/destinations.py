import asyncio

from fastapi import APIRouter, HTTPException
from botocore.exceptions import BotoCoreError, ClientError

from app.schemas.destination import Destination
from app.schemas.place import Place, Source
from app.schemas.reward import DestinationImpact
from app.schemas.weather import DestinationWeather
from app.schemas.zone import Zone
from app.schemas.transit import TransitFeedStatus
from app.services.destination_catalog import get_destination, list_destinations
from app.services.place_catalog import list_places, list_sources
from app.services.weather_connector import get_destination_weather
from app.services.reward_repository import RewardConfigurationError, RewardStorageNotConfiguredError, get_destination_impact
from app.services.demo_voucher_repository import DemoVoucherStorageNotConfiguredError
from app.services.mission_repository import MissionStorageNotConfiguredError
from app.services.zone_catalog import list_zones
from app.services.transit_catalog import get_destination_transit_feed

router = APIRouter(tags=["destinations"])


@router.get("/destinations", response_model=list[Destination])
async def destinations_index() -> list[Destination]:
    return list_destinations()


@router.get("/destinations/{destination_id}", response_model=Destination)
async def destination_detail(destination_id: str) -> Destination:
    destination = get_destination(destination_id)
    if destination is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    return destination


@router.get("/destinations/{destination_id}/zones", response_model=list[Zone])
async def destination_zones(destination_id: str) -> list[Zone]:
    if get_destination(destination_id) is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    return list_zones(destination_id)


@router.get("/destinations/{destination_id}/places", response_model=list[Place])
async def destination_places(destination_id: str) -> list[Place]:
    if get_destination(destination_id) is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    return list_places(destination_id)


@router.get("/destinations/{destination_id}/sources", response_model=list[Source])
async def destination_sources(destination_id: str) -> list[Source]:
    if get_destination(destination_id) is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    return list_sources(destination_id)


@router.get("/destinations/{destination_id}/weather", response_model=DestinationWeather)
async def destination_weather(destination_id: str) -> DestinationWeather:
    destination = get_destination(destination_id)
    if destination is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    return await asyncio.to_thread(get_destination_weather, destination)


@router.get("/destinations/{destination_id}/impact", response_model=DestinationImpact)
async def destination_impact(destination_id: str) -> DestinationImpact:
    if get_destination(destination_id) is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    try:
        record = await asyncio.to_thread(get_destination_impact, destination_id)
        return DestinationImpact(**record)
    except (RewardStorageNotConfiguredError, RewardConfigurationError, MissionStorageNotConfiguredError, DemoVoucherStorageNotConfiguredError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except (BotoCoreError, ClientError) as error:
        raise HTTPException(status_code=503, detail="Destination impact records are temporarily unavailable.") from error


@router.get("/destinations/{destination_id}/transit-feed", response_model=TransitFeedStatus)
async def destination_transit_feed(destination_id: str) -> TransitFeedStatus:
    if get_destination(destination_id) is None:
        raise HTTPException(status_code=404, detail="Destination not found.")
    feed = get_destination_transit_feed(destination_id)
    if feed is None:
        raise HTTPException(status_code=404, detail="No published transport schedule is catalogued for this destination.")
    return feed
