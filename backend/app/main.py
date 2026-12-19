import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.write_access import StagingWriteAccessMiddleware

from app.api.destinations import router as destinations_router
from app.api.demo_vouchers import router as demo_vouchers_router
from app.api.mission_evidence import router as mission_evidence_router
from app.api.missions import router as missions_router
from app.api.participants import router as participants_router
from app.api.reports import router as reports_router
from app.api.rewards import router as rewards_router
from app.api.source_notes import router as source_notes_router
from app.api.trip_explanations import router as trip_explanations_router

app = FastAPI(
    title="VAAYA API",
    description="Source-aware destination and community experiences for VAAYA.",
    version="0.1.0",
)

app.add_middleware(StagingWriteAccessMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in os.getenv(
            "VAAYA_ALLOWED_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173",
        ).split(",")
        if origin.strip()
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

app.include_router(destinations_router, prefix="/api/v1")
app.include_router(missions_router, prefix="/api/v1")
app.include_router(mission_evidence_router, prefix="/api/v1")
app.include_router(participants_router, prefix="/api/v1")
app.include_router(rewards_router, prefix="/api/v1")
app.include_router(demo_vouchers_router, prefix="/api/v1")
app.include_router(reports_router, prefix="/api/v1")
app.include_router(trip_explanations_router, prefix="/api/v1")
app.include_router(source_notes_router, prefix="/api/v1")


@app.get("/health", tags=["operations"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "vaaya-api"}
