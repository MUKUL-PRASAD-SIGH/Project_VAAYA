from datetime import datetime

from pydantic import BaseModel, ConfigDict


class RewardLedgerEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ledger_id: str
    mission_id: str
    destination_id: str
    created_at: datetime
    points_awarded: int
    xp_awarded: int
    reason: str


class RewardBadge(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    description: str


class RewardWallet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    participant_id: str
    points_balance: int
    xp_balance: int
    verified_mission_count: int
    badges: list[RewardBadge]
    current_month: str
    current_month_points: int
    monthly_points_cap: int
    current_month_xp: int
    monthly_xp_cap: int
    recent_ledger: list[RewardLedgerEntry]


class DestinationImpact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    destination_id: str
    as_of: datetime
    approved_missions: int
    verified_participations: int
    verified_evidence_items: int
    reviewed_handovers: int
    handed_over_batches: int
    reported_weight_kg: float | None
    impact_points_awarded: int
    demo_voucher_redemptions: int
