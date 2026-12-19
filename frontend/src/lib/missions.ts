export type MissionType = "cleanup" | "visitor_area_stewardship" | "community_observation" | "cultural_support";
export type MissionStatus =
  | "draft"
  | "submitted_for_review"
  | "recruiting"
  | "active"
  | "evidence_submitted"
  | "handover_pending"
  | "independent_review"
  | "approved_complete"
  | "rejected"
  | "cancelled";

export interface MissionTemplate {
  id: string;
  destination_id: string;
  title: string;
  mission_type: MissionType;
  summary: string;
  safety_note: string;
  requires_handover: boolean;
}

export interface Mission {
  mission_id: string;
  destination_id: string;
  zone_id: string;
  zone_name: string;
  title: string;
  description: string;
  mission_type: MissionType;
  status: MissionStatus;
  safety_class: "low" | "moderate" | "high";
  safety_instructions: string;
  starts_at: string | null;
  ends_at: string | null;
  permission_status: "unknown" | "pending" | "confirmed";
  requires_handover: boolean;
  participant_count: number;
  created_at: string;
  updated_at: string;
  organizer_id?: string;
  steward_safety_plan?: string;
  review_reason?: string | null;
  reviewed_at?: string | null;
  permission_reference?: string | null;
  handover_partner?: string | null;
  meeting_latitude?: number | null;
  meeting_longitude?: number | null;
  checkin_radius_m?: number | null;
}

export interface MissionDraftInput {
  destination_id: string;
  zone_id: string;
  template_id: string;
  title: string;
  description: string;
  starts_at: string | null;
  ends_at: string | null;
  safety_class: "low" | "moderate" | "high";
  public_safety_instructions: string;
  steward_safety_plan: string;
  permission_status: "unknown" | "pending" | "confirmed";
  permission_reference: string | null;
  handover_partner: string | null;
  meeting_latitude: number | null;
  meeting_longitude: number | null;
  checkin_radius_m: number | null;
}

export interface MissionMemberJoin {
  member_id: string;
  display_name: string;
  joined_at: string;
  participant_token: string;
}

export interface MissionMemberView {
  member_id: string;
  display_name: string;
  joined_at: string;
}

const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

async function detailFrom(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: string };
    if (body.detail) return body.detail;
  } catch {
    // Use the status-based fallback when the API has no JSON body.
  }
  return `The mission service returned ${response.status}.`;
}

async function responseOrError<T>(response: Response): Promise<T> {
  if (!response.ok) throw new Error(await detailFrom(response));
  return (await response.json()) as T;
}

export async function getMissionTemplates(destinationId: string, signal?: AbortSignal): Promise<MissionTemplate[]> {
  const query = new URLSearchParams({ destination_id: destinationId });
  return responseOrError<MissionTemplate[]>(await fetch(`${apiBaseUrl}/api/v1/mission-templates?${query}`, { signal }));
}

export async function getDestinationMissions(destinationId: string, signal?: AbortSignal): Promise<Mission[]> {
  const query = new URLSearchParams({ destination_id: destinationId });
  return responseOrError<Mission[]>(await fetch(`${apiBaseUrl}/api/v1/missions?${query}`, { signal }));
}

export async function joinMission(missionId: string, safetyAcknowledged: boolean, displayName?: string): Promise<MissionMemberJoin> {
  return responseOrError<MissionMemberJoin>(await fetch(`${apiBaseUrl}/api/v1/missions/${encodeURIComponent(missionId)}/join`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ display_name: displayName ?? null, safety_acknowledged: safetyAcknowledged }),
  }));
}

export async function createMissionDraft(token: string, payload: MissionDraftInput): Promise<Mission> {
  return responseOrError<Mission>(await fetch(`${apiBaseUrl}/api/v1/missions`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-VAAYA-Steward-Token": token },
    body: JSON.stringify(payload),
  }));
}

export async function getStewardMissions(token: string): Promise<Mission[]> {
  return responseOrError<Mission[]>(await fetch(`${apiBaseUrl}/api/v1/steward/missions`, {
    headers: { "X-VAAYA-Steward-Token": token },
  }));
}

export async function submitMission(token: string, missionId: string): Promise<Mission> {
  return responseOrError<Mission>(await fetch(`${apiBaseUrl}/api/v1/missions/${encodeURIComponent(missionId)}/submit`, {
    method: "POST",
    headers: { "X-VAAYA-Steward-Token": token },
  }));
}

export async function startMission(token: string, missionId: string): Promise<Mission> {
  return responseOrError<Mission>(await fetch(`${apiBaseUrl}/api/v1/missions/${encodeURIComponent(missionId)}/start`, {
    method: "POST",
    headers: { "X-VAAYA-Steward-Token": token },
  }));
}

export async function getMissionRoster(token: string, missionId: string): Promise<MissionMemberView[]> {
  return responseOrError(await fetch(`${apiBaseUrl}/api/v1/missions/${encodeURIComponent(missionId)}/roster`, {
    headers: { "X-VAAYA-Steward-Token": token },
  }));
}

export async function getMissionReviewQueue(token: string): Promise<Mission[]> {
  return responseOrError<Mission[]>(await fetch(`${apiBaseUrl}/api/v1/review/missions`, {
    headers: { "X-VAAYA-Reviewer-Token": token },
  }));
}

export async function reviewMission(
  token: string,
  missionId: string,
  decision: "approve" | "reject",
  reason?: string,
): Promise<Mission> {
  return responseOrError<Mission>(await fetch(`${apiBaseUrl}/api/v1/review/missions/${encodeURIComponent(missionId)}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-VAAYA-Reviewer-Token": token },
    body: JSON.stringify({ decision, ...(reason ? { reason } : {}) }),
  }));
}

export function missionMembership(missionId: string): { memberId: string; token: string } | null {
  try {
    const value = sessionStorage.getItem(`vaaya:mission:${missionId}`);
    if (!value) return null;
    return JSON.parse(value) as { memberId: string; token: string };
  } catch {
    return null;
  }
}

export function saveMissionMembership(missionId: string, membership: MissionMemberJoin): void {
  sessionStorage.setItem(`vaaya:mission:${missionId}`, JSON.stringify({
    memberId: membership.member_id,
    token: membership.participant_token,
  }));
}
