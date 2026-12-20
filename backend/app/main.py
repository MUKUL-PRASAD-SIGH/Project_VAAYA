import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.rate_limit import RateLimitMiddleware
from app.write_access import StagingWriteAccessMiddleware

from app.api.destinations import router as destinations_router
from app.api.demo_vouchers import router as demo_vouchers_router
from app.api.mission_evidence import router as mission_evidence_router
from app.api.missions import router as missions_router
from app.api.participants import router as participants_router
from app.api.reports import router as reports_router
from app.api.rewards import router as rewards_router
from app.api.source_notes import router as source_notes_router
from app.api.status import router as status_router
from app.api.trip_explanations import router as trip_explanations_router

ALLOWED_REQUEST_HEADERS = [
    "Content-Type",
    "Authorization",
    "X-VAAYA-Reviewer-Token",
    "X-VAAYA-Steward-Token",
    "X-VAAYA-Source-Curator-Token",
    "X-VAAYA-Demo-Partner-Token",
    "X-VAAYA-Participant-ID",
    "X-VAAYA-Participant-Profile-Token",
    "X-VAAYA-Member-ID",
]


class SecurityHeadersMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.extend([
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"strict-origin-when-cross-origin"),
                ])
                if scope["path"].startswith(("/api/v1/review", "/api/v1/steward", "/api/v1/demo-voucher-partner")):
                    headers.append((b"cache-control", b"no-store"))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_headers)


app = FastAPI(
    title="VAAYA API",
    description="Source-aware destination and community experiences for VAAYA.",
    version="0.1.0",
)

app.add_middleware(RateLimitMiddleware)
app.add_middleware(StagingWriteAccessMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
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
    allow_headers=ALLOWED_REQUEST_HEADERS,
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
app.include_router(status_router, prefix="/api/v1")


@app.get("/health", tags=["operations"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "vaaya-api"}
