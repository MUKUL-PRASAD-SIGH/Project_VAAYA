from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.destinations import router as destinations_router

app = FastAPI(
    title="VAAYA API",
    description="Source-aware destination and community experiences for VAAYA.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"],
)

app.include_router(destinations_router, prefix="/api/v1")


@app.get("/health", tags=["operations"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "vaaya-api"}
