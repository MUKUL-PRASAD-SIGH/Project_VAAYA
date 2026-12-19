from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DemoVoucherOffer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    offer_id: str
    destination_id: str
    name: str
    description: str
    demo_partner_label: str
    disclaimer: str


class DemoVoucherIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    record_id: str
    code: str
    offer_id: str
    destination_id: str
    name: str
    demo_partner_label: str
    issued_at: datetime
    status: str
    redeemed_at: datetime | None = None
    is_demo: bool = True


class DemoVoucherRedeemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=12, max_length=80)


class DemoVoucherPartnerRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    offer_id: str
    destination_id: str
    name: str
    demo_partner_label: str
    issued_at: datetime
    status: str
    redeemed_at: datetime | None = None
    is_demo: bool = True


class DemoVoucherRedeemResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    status: str
    redeemed_at: datetime
    already_redeemed: bool = False
    is_demo: bool = True
