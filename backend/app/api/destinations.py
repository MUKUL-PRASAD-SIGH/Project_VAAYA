from fastapi import APIRouter, HTTPException

from app.schemas.destination import Destination
from app.schemas.place import Place, Source
from app.schemas.zone import Zone
from app.services.destination_catalog import get_destination, list_destinations
from app.services.place_catalog import list_places, list_sources
from app.services.zone_catalog import list_zones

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
