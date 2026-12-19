import { getOrCreateParticipantProfile } from "./missions";

export interface RewardLedgerEntry {
  ledger_id: string;
  mission_id: string;
  destination_id: string;
  created_at: string;
  points_awarded: number;
  xp_awarded: number;
  reason: string;
}

export interface RewardBadge {
  id: string;
  name: string;
  description: string;
}

export interface RewardWallet {
  participant_id: string;
  points_balance: number;
  xp_balance: number;
  verified_mission_count: number;
  badges: RewardBadge[];
  current_month: string;
  current_month_points: number;
  monthly_points_cap: number;
  current_month_xp: number;
  monthly_xp_cap: number;
  recent_ledger: RewardLedgerEntry[];
}

export interface DestinationImpact {
  destination_id: string;
  as_of: string;
  approved_missions: number;
  verified_participations: number;
  verified_evidence_items: number;
  reviewed_handovers: number;
  handed_over_batches: number;
  reported_weight_kg: number | null;
  impact_points_awarded: number;
  demo_voucher_redemptions: number;
}

export interface DemoVoucherOffer {
  offer_id: string;
  destination_id: string;
  name: string;
  description: string;
  demo_partner_label: string;
  disclaimer: string;
}

export interface DemoVoucherIssue {
  record_id: string;
  code: string;
  offer_id: string;
  destination_id: string;
  name: string;
  demo_partner_label: string;
  issued_at: string;
  status: "issued" | "redeemed";
  redeemed_at: string | null;
  is_demo: true;
}

export interface DemoVoucherPartnerRecord {
  code: string;
  offer_id: string;
  destination_id: string;
  name: string;
  demo_partner_label: string;
  issued_at: string;
  status: "issued" | "redeemed";
  redeemed_at: string | null;
  is_demo: true;
}

export interface DemoVoucherRedeemResult {
  code: string;
  status: "redeemed";
  redeemed_at: string;
  already_redeemed: boolean;
  is_demo: true;
}

const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

async function responseOrError<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let detail = `The rewards service returned ${response.status}.`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // Keep the status-based fallback when no JSON error body is available.
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

export async function getRewardWallet(): Promise<RewardWallet> {
  const profile = await getOrCreateParticipantProfile();
  return responseOrError<RewardWallet>(await fetch(`${apiBaseUrl}/api/v1/rewards/me`, {
    headers: {
      "X-VAAYA-Participant-ID": profile.participantId,
      "X-VAAYA-Participant-Profile-Token": profile.participantProfileToken,
    },
  }));
}

export async function getDestinationImpact(destinationId: string, signal?: AbortSignal): Promise<DestinationImpact> {
  return responseOrError<DestinationImpact>(await fetch(`${apiBaseUrl}/api/v1/destinations/${encodeURIComponent(destinationId)}/impact`, { signal }));
}

export async function getDemoVoucherOffers(destinationId?: string, signal?: AbortSignal): Promise<DemoVoucherOffer[]> {
  const query = destinationId ? `?${new URLSearchParams({ destination_id: destinationId })}` : "";
  return responseOrError<DemoVoucherOffer[]>(await fetch(`${apiBaseUrl}/api/v1/demo-vouchers${query}`, { signal }));
}

export async function getMyDemoVouchers(): Promise<DemoVoucherIssue[]> {
  const profile = await getOrCreateParticipantProfile();
  return responseOrError<DemoVoucherIssue[]>(await fetch(`${apiBaseUrl}/api/v1/demo-vouchers/me`, {
    headers: {
      "X-VAAYA-Participant-ID": profile.participantId,
      "X-VAAYA-Participant-Profile-Token": profile.participantProfileToken,
    },
  }));
}

export async function claimDemoVoucher(offerId: string): Promise<DemoVoucherIssue> {
  const profile = await getOrCreateParticipantProfile();
  return responseOrError<DemoVoucherIssue>(await fetch(`${apiBaseUrl}/api/v1/demo-vouchers/${encodeURIComponent(offerId)}/claim`, {
    method: "POST",
    headers: {
      "X-VAAYA-Participant-ID": profile.participantId,
      "X-VAAYA-Participant-Profile-Token": profile.participantProfileToken,
    },
  }));
}

export async function getDemoPartnerVouchers(destinationId: string, token: string): Promise<DemoVoucherPartnerRecord[]> {
  const query = new URLSearchParams({ destination_id: destinationId });
  return responseOrError<DemoVoucherPartnerRecord[]>(await fetch(`${apiBaseUrl}/api/v1/demo-voucher-partner/vouchers?${query}`, {
    headers: { "X-VAAYA-Demo-Partner-Token": token },
  }));
}

export async function redeemDemoPartnerVoucher(token: string, code: string): Promise<DemoVoucherRedeemResult> {
  return responseOrError<DemoVoucherRedeemResult>(await fetch(`${apiBaseUrl}/api/v1/demo-voucher-partner/redeem`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-VAAYA-Demo-Partner-Token": token },
    body: JSON.stringify({ code }),
  }));
}
