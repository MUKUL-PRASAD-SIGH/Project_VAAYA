export type MissionType = "cleanup" | "visitor_area_stewardship" | "community_observation" | "cultural_support";
export type MissionStatus =
  | "draft"
  | "submitted_for_review"
  | "recruiting"
  | "active"
  | "evidence_submitted"
  | "handover_pending"
  | "independent_review"
  | "evidence_changes_requested"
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
  reward_issue_status?: "pending" | "complete" | null;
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
  already_joined: boolean;
}

export interface ParticipantProfileCredential {
  participantId: string;
  participantProfileToken: string;
}

interface ParticipantProfileResponse {
  participant_id: string;
  created_at: string;
  participant_profile_token?: string;
}

export interface MissionMemberView {
  member_id: string;
  display_name: string;
  joined_at: string;
}

export type MissionEvidenceStage = "baseline" | "during" | "after" | "handover_receipt";

export interface MissionCheckin {
  record_id: string;
  mission_id: string;
  member_id: string;
  checkpoint: "arrival" | "departure";
  recorded_at: string;
  distance_m: number;
  accuracy_m: number;
}

export interface MissionEvidence {
  evidence_id: string;
  mission_id: string;
  member_id: string;
  stage: MissionEvidenceStage;
  headline: string;
  notes: string;
  content_type: "image/jpeg" | "image/png" | "image/webp" | "video/mp4";
  size_bytes: number;
  checksum_sha256: string;
  received_at: string;
  device_capture_time: string | null;
  media_url: string;
}

export interface MissionBatch {
  batch_id: string;
  mission_id: string;
  label_code: string;
  material_category: "recyclable_plastic" | "mixed_non_hazardous" | "other_non_hazardous";
  label: string | null;
  status: "collected" | "handed_over";
  collected_at: string;
  handover_id?: string | null;
}

export interface MissionBatchScan {
  record_id: string;
  mission_id: string;
  member_id: string;
  batch_id: string;
  label_code: string;
  scanned_at: string;
  already_scanned: boolean;
}

export interface MissionHandover {
  handover_id: string;
  mission_id: string;
  partner: string;
  batch_ids: string[];
  receipt_reference: string | null;
  measured_weight_kg: number | null;
  recorded_at: string;
}

export interface MissionRecordBundle {
  checkins: MissionCheckin[];
  evidence: MissionEvidence[];
  batches: MissionBatch[];
  batch_scans: MissionBatchScan[];
  handovers: MissionHandover[];
}

export interface ParticipantMissionRecords {
  checkins: MissionCheckin[];
  evidence: MissionEvidence[];
  batch_scans: MissionBatchScan[];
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
  const missions = await responseOrError<Mission[]>(await fetch(`${apiBaseUrl}/api/v1/missions?${query}`, { signal }));
  return missions.map(mission => ({ ...mission, title: mission.title.replace(/ · Demo$/, "") }));
}

export async function getMission(missionId: string, signal?: AbortSignal): Promise<Mission> {
  return responseOrError<Mission>(await fetch(`${apiBaseUrl}/api/v1/missions/${encodeURIComponent(missionId)}`, { signal }));
}

const participantProfileStorageKey = "vaaya:participant-profile";

export async function getOrCreateParticipantProfile(): Promise<ParticipantProfileCredential> {
  let stored: ParticipantProfileCredential | null = null;
  try {
    const serialized = localStorage.getItem(participantProfileStorageKey);
    if (serialized) stored = JSON.parse(serialized) as ParticipantProfileCredential;
  } catch {
    localStorage.removeItem(participantProfileStorageKey);
  }

  if (stored?.participantId && stored.participantProfileToken) {
    const validation = await fetch(`${apiBaseUrl}/api/v1/participants/profile`, {
      headers: {
        "X-VAAYA-Participant-ID": stored.participantId,
        "X-VAAYA-Participant-Profile-Token": stored.participantProfileToken,
      },
    });
    if (validation.ok) return stored;
    if (validation.status !== 403) throw new Error(await detailFrom(validation));
    localStorage.removeItem(participantProfileStorageKey);
  }

  const created = await responseOrError<ParticipantProfileResponse>(await fetch(`${apiBaseUrl}/api/v1/participants/profile`, { method: "POST" }));
  if (!created.participant_profile_token) throw new Error("A participant profile credential was not returned.");
  const credential = {
    participantId: created.participant_id,
    participantProfileToken: created.participant_profile_token,
  };
  localStorage.setItem(participantProfileStorageKey, JSON.stringify(credential));
  return credential;
}

export async function joinMission(missionId: string, safetyAcknowledged: boolean, displayName?: string): Promise<MissionMemberJoin> {
  const profile = await getOrCreateParticipantProfile();
  return responseOrError<MissionMemberJoin>(await fetch(`${apiBaseUrl}/api/v1/missions/${encodeURIComponent(missionId)}/join`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      participant_id: profile.participantId,
      participant_profile_token: profile.participantProfileToken,
      display_name: displayName ?? null,
      safety_acknowledged: safetyAcknowledged,
    }),
  }));
}

export async function createMissionCheckin(
  missionId: string,
  membership: { memberId: string },
  checkpoint: "arrival" | "departure",
  position: { latitude: number; longitude: number; accuracy: number },
): Promise<MissionCheckin> {
  const profile = await getOrCreateParticipantProfile();
  return responseOrError<MissionCheckin>(await fetch(`${apiBaseUrl}/api/v1/missions/${encodeURIComponent(missionId)}/checkins`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      member_id: membership.memberId,
      participant_id: profile.participantId,
      participant_profile_token: profile.participantProfileToken,
      checkpoint,
      latitude: position.latitude,
      longitude: position.longitude,
      accuracy_m: position.accuracy,
    }),
  }));
}

export async function getParticipantMissionRecords(
  missionId: string,
  membership: { memberId: string },
): Promise<ParticipantMissionRecords> {
  const profile = await getOrCreateParticipantProfile();
  return responseOrError<ParticipantMissionRecords>(await fetch(`${apiBaseUrl}/api/v1/missions/${encodeURIComponent(missionId)}/participant-records`, {
    headers: {
      "X-VAAYA-Member-ID": membership.memberId,
      "X-VAAYA-Participant-ID": profile.participantId,
      "X-VAAYA-Participant-Profile-Token": profile.participantProfileToken,
    },
  }));
}

export async function uploadMissionEvidence(input: {
  missionId: string;
  membership: { memberId: string };
  stage: MissionEvidenceStage;
  file: File;
  checksum: string;
  headline: string;
  notes: string;
  consent: boolean;
}): Promise<MissionEvidence> {
  const profile = await getOrCreateParticipantProfile();
  const path = `/api/v1/missions/${encodeURIComponent(input.missionId)}/evidence`;
  const intent = await responseOrError<{ upload_id: string; put_url: string; required_headers: Record<string, string> }>(await fetch(`${apiBaseUrl}${path}/upload-url`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      member_id: input.membership.memberId,
      participant_id: profile.participantId,
      participant_profile_token: profile.participantProfileToken,
      stage: input.stage,
      content_type: input.file.type,
      size_bytes: input.file.size,
      checksum_sha256: input.checksum,
      private_evidence_consent: input.consent,
    }),
  }));
  const upload = await fetch(intent.put_url, { method: "PUT", headers: intent.required_headers, body: input.file });
  if (!upload.ok) throw new Error("The private evidence upload did not finish. Select the file again and retry.");
  return responseOrError<MissionEvidence>(await fetch(`${apiBaseUrl}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      upload_id: intent.upload_id,
      member_id: input.membership.memberId,
      participant_id: profile.participantId,
      participant_profile_token: profile.participantProfileToken,
      headline: input.headline,
      notes: input.notes,
    }),
  }));
}

export function missionBatchQrValue(missionId: string, labelCode: string): string {
  return `VAAYA:BATCH:1:${missionId}:${labelCode}`;
}

export function missionBatchQrMatchesMission(missionId: string, value: string): boolean {
  const parts = value.trim().split(":");
  return parts.length === 5 && parts[0] === "VAAYA" && parts[1] === "BATCH" && parts[2] === "1" && parts[3] === missionId && Boolean(parts[4]);
}

export async function recordMissionBatchScan(
  missionId: string,
  membership: { memberId: string },
  qrPayload: string,
): Promise<MissionBatchScan> {
  const profile = await getOrCreateParticipantProfile();
  return responseOrError<MissionBatchScan>(await fetch(`${apiBaseUrl}/api/v1/missions/${encodeURIComponent(missionId)}/batch-scans`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      member_id: membership.memberId,
      participant_id: profile.participantId,
      participant_profile_token: profile.participantProfileToken,
      qr_payload: qrPayload,
    }),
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

export async function getStewardMissionRecords(token: string, missionId: string): Promise<MissionRecordBundle> {
  return responseOrError<MissionRecordBundle>(await fetch(`${apiBaseUrl}/api/v1/steward/missions/${encodeURIComponent(missionId)}/records`, {
    headers: { "X-VAAYA-Steward-Token": token },
  }));
}

export async function registerMissionBatch(
  token: string,
  missionId: string,
  materialCategory: MissionBatch["material_category"],
  label?: string,
): Promise<MissionBatch> {
  return responseOrError<MissionBatch>(await fetch(`${apiBaseUrl}/api/v1/missions/${encodeURIComponent(missionId)}/batches`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-VAAYA-Steward-Token": token },
    body: JSON.stringify({ material_category: materialCategory, ...(label?.trim() ? { label: label.trim() } : {}) }),
  }));
}

export async function recordMissionHandover(
  token: string,
  missionId: string,
  batchIds: string[],
  receiptReference?: string,
  measuredWeightKg?: number,
): Promise<MissionHandover> {
  return responseOrError<MissionHandover>(await fetch(`${apiBaseUrl}/api/v1/missions/${encodeURIComponent(missionId)}/handover`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-VAAYA-Steward-Token": token },
    body: JSON.stringify({
      batch_ids: batchIds,
      ...(receiptReference?.trim() ? { receipt_reference: receiptReference.trim() } : {}),
      ...(measuredWeightKg ? { measured_weight_kg: measuredWeightKg } : {}),
    }),
  }));
}

export async function submitMissionForEvidenceReview(token: string, missionId: string): Promise<Mission> {
  return responseOrError<Mission>(await fetch(`${apiBaseUrl}/api/v1/missions/${encodeURIComponent(missionId)}/evidence/submit`, {
    method: "POST",
    headers: { "X-VAAYA-Steward-Token": token },
  }));
}

export async function getMissionEvidenceQueue(token: string): Promise<Mission[]> {
  return responseOrError<Mission[]>(await fetch(`${apiBaseUrl}/api/v1/review/missions/evidence`, {
    headers: { "X-VAAYA-Reviewer-Token": token },
  }));
}

export async function getMissionReviewRecords(token: string, missionId: string): Promise<MissionRecordBundle> {
  return responseOrError<MissionRecordBundle>(await fetch(`${apiBaseUrl}/api/v1/review/missions/${encodeURIComponent(missionId)}/evidence`, {
    headers: { "X-VAAYA-Reviewer-Token": token },
  }));
}

export async function decideMissionEvidence(
  token: string,
  missionId: string,
  decision: "approve" | "request_changes",
  reason?: string,
): Promise<Mission> {
  return responseOrError<Mission>(await fetch(`${apiBaseUrl}/api/v1/review/missions/${encodeURIComponent(missionId)}/evidence`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-VAAYA-Reviewer-Token": token },
    body: JSON.stringify({ decision, ...(reason ? { reason } : {}) }),
  }));
}

export async function reconcileMissionRewards(token: string, missionId: string): Promise<{ reward_issue_status: "complete"; participants_credited: number }> {
  return responseOrError<{ reward_issue_status: "complete"; participants_credited: number }>(await fetch(`${apiBaseUrl}/api/v1/steward/missions/${encodeURIComponent(missionId)}/rewards/reconcile`, {
    method: "POST",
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

export function missionMembership(missionId: string): { memberId: string } | null {
  try {
    const value = sessionStorage.getItem(`vaaya:mission:${missionId}`);
    if (!value) return null;
    const membership = JSON.parse(value) as { memberId?: string; token?: string };
    if (!membership.memberId) return null;
    if (membership.token) {
      sessionStorage.removeItem(`vaaya:mission:${missionId}`);
      return null;
    }
    return { memberId: membership.memberId };
  } catch {
    return null;
  }
}

export function saveMissionMembership(missionId: string, membership: MissionMemberJoin): void {
  sessionStorage.setItem(`vaaya:mission:${missionId}`, JSON.stringify({
    memberId: membership.member_id,
  }));
}
