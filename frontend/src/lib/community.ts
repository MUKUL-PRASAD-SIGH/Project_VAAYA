import type { DestinationZone } from "./zones";

export type ReportCategory =
  | "crowd"
  | "cleanliness"
  | "access"
  | "facility_issue"
  | "local_event"
  | "activity_update"
  | "local_recommendation"
  | "safety_observation";

export interface CommunityReport {
  report_id: string;
  destination_id: string;
  zone_id: string;
  zone_name: string;
  category: ReportCategory;
  headline: string;
  description: string;
  content_type: "image/jpeg" | "image/png" | "image/webp" | "video/mp4";
  size_bytes: number;
  capture_session_id: string;
  received_at: string;
  device_capture_time: string | null;
  moderation_status: "pending_review" | "approved" | "rejected";
  trust_status: "community_reported" | "steward_verified" | "rejected";
  reviewed_at: string | null;
  review_reason: string | null;
  media_url: string;
  moderation_assist_status: "not_requested" | "disabled" | "in_progress" | "completed" | "unavailable" | "failed" | null;
  moderation_assist_labels: { name: string; parent_name: string | null; confidence: number; timestamp_ms: number | null }[];
  moderation_assist_model_version: string | null;
}

interface UploadIntent {
  upload_id: string;
  capture_session_id: string;
  put_url: string;
  required_headers: Record<string, string>;
  expires_at: string;
}

const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

async function detailFrom(response: Response): Promise<string> {
  try {
    const result = (await response.json()) as { detail?: string };
    if (result.detail) return result.detail;
  } catch {
    // Keep the status-based fallback for empty or non-JSON responses.
  }
  return `The community report service returned ${response.status}.`;
}

export async function getCommunityReports(
  destinationId: string,
  signal?: AbortSignal,
): Promise<CommunityReport[]> {
  const query = new URLSearchParams({ destination_id: destinationId, limit: "30" });
  const response = await fetch(`${apiBaseUrl}/api/v1/reports?${query}`, { signal });
  if (!response.ok) throw new Error(await detailFrom(response));
  const reports = (await response.json()) as CommunityReport[];
  return reports.map(report => ({ ...report, headline: report.headline.replace(/ · Demo$/, "") }));
}

async function requestUpload(
  destinationId: string,
  zoneId: string,
  file: File,
  checksum: string,
): Promise<UploadIntent> {
  const response = await fetch(`${apiBaseUrl}/api/v1/media/upload-url`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      destination_id: destinationId,
      zone_id: zoneId,
      content_type: file.type,
      size_bytes: file.size,
      checksum_sha256: checksum,
    }),
  });
  if (!response.ok) throw new Error(await detailFrom(response));
  return (await response.json()) as UploadIntent;
}

async function putPrivateMedia(intent: UploadIntent, file: File): Promise<void> {
  const response = await fetch(intent.put_url, {
    method: "PUT",
    headers: intent.required_headers,
    body: file,
  });
  if (!response.ok) {
    throw new Error("The private media upload did not finish. Please select the file again and retry.");
  }
}

export async function submitCommunityReport(input: {
  destinationId: string;
  zoneId: string;
  file: File;
  checksum: string;
  category: ReportCategory;
  headline: string;
  description: string;
  automatedModerationConsent: boolean;
}): Promise<CommunityReport> {
  const intent = await requestUpload(input.destinationId, input.zoneId, input.file, input.checksum);
  await putPrivateMedia(intent, input.file);

  const response = await fetch(`${apiBaseUrl}/api/v1/reports`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      upload_id: intent.upload_id,
      category: input.category,
      headline: input.headline,
      description: input.description,
      media_public_consent: true,
      automated_moderation_consent: input.automatedModerationConsent,
    }),
  });
  if (!response.ok) throw new Error(await detailFrom(response));
  return (await response.json()) as CommunityReport;
}

export async function getReviewQueue(token: string): Promise<CommunityReport[]> {
  const response = await fetch(`${apiBaseUrl}/api/v1/review/reports`, {
    headers: { "X-VAAYA-Reviewer-Token": token },
  });
  if (!response.ok) throw new Error(await detailFrom(response));
  return (await response.json()) as CommunityReport[];
}

export async function decideCommunityReport(
  token: string,
  reportId: string,
  decision: "approved" | "rejected",
  reason?: string,
): Promise<CommunityReport> {
  const response = await fetch(`${apiBaseUrl}/api/v1/review/reports/${encodeURIComponent(reportId)}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-VAAYA-Reviewer-Token": token },
    body: JSON.stringify({ decision, ...(reason ? { reason } : {}) }),
  });
  if (!response.ok) throw new Error(await detailFrom(response));
  return (await response.json()) as CommunityReport;
}

export async function refreshReportModerationAssist(token: string, reportId: string): Promise<CommunityReport> {
  const response = await fetch(`${apiBaseUrl}/api/v1/review/reports/${encodeURIComponent(reportId)}/moderation-assist/refresh`, {
    method: "POST",
    headers: { "X-VAAYA-Reviewer-Token": token },
  });
  if (!response.ok) throw new Error(await detailFrom(response));
  return (await response.json()) as CommunityReport;
}

export function zoneName(zones: DestinationZone[], zoneId: string): string {
  return zones.find((zone) => zone.id === zoneId)?.name ?? "Visitor area";
}
