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
