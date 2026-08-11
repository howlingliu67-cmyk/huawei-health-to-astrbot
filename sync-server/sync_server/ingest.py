from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel


class Metric(BaseModel):
    type: str
    startTs: int
    endTs: int
    value: float
    unit: str | None = None


class Payload(BaseModel):
    device: str
    collectedAt: int
    day: str
    status: str = "ok"
    metrics: list[Metric] = []


router = APIRouter()


@router.post("/api/ingest")
async def ingest(payload: Payload, request: Request, x_token: str = Header(default="")) -> dict:
    settings = request.app.state.settings
    if x_token != settings.ingest_token:
        raise HTTPException(status_code=401, detail="invalid token")
    inserted, skipped = request.app.state.db.ingest(payload.model_dump())
    return {"inserted": inserted, "skipped": skipped, "status": payload.status}
