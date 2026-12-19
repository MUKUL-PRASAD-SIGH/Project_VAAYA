export interface SourceNote {
  note_id: string;
  destination_id: string;
  source_id: string;
  source_name: string;
  source_url: string;
  source_limitations: string;
  summary: string;
  submitted_at: string;
  status: "pending_review" | "approved" | "rejected";
  reviewed_at: string | null;
  review_reason: string | null;
}

const apiBaseUrl = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

async function responseError(response: Response): Promise<string> {
  try {
    const result = (await response.json()) as { detail?: string };
    if (result.detail) return result.detail;
  } catch {
    // Use the response status when the API sends no JSON detail.
  }
  return `The source-observation service returned ${response.status}.`;
}

export async function getDestinationSourceNotes(destinationId: string, signal?: AbortSignal): Promise<SourceNote[]> {
  const response = await fetch(`${apiBaseUrl}/api/v1/destinations/${encodeURIComponent(destinationId)}/source-notes`, { signal });
  if (!response.ok) throw new Error(await responseError(response));
  return (await response.json()) as SourceNote[];
}

export async function createSourceNote(token: string, input: {
  destinationId: string;
  sourceId: string;
  summary: string;
}): Promise<SourceNote> {
  const response = await fetch(`${apiBaseUrl}/api/v1/steward/source-notes`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-VAAYA-Source-Curator-Token": token },
    body: JSON.stringify({ destination_id: input.destinationId, source_id: input.sourceId, summary: input.summary }),
  });
  if (!response.ok) throw new Error(await responseError(response));
  return (await response.json()) as SourceNote;
}

export async function getSourceNoteReviewQueue(token: string): Promise<SourceNote[]> {
  const response = await fetch(`${apiBaseUrl}/api/v1/review/source-notes`, {
    headers: { "X-VAAYA-Reviewer-Token": token },
  });
  if (!response.ok) throw new Error(await responseError(response));
  return (await response.json()) as SourceNote[];
}

export async function decideSourceNote(
  token: string,
  noteId: string,
  decision: "approved" | "rejected",
  reason?: string,
): Promise<SourceNote> {
  const response = await fetch(`${apiBaseUrl}/api/v1/review/source-notes/${encodeURIComponent(noteId)}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-VAAYA-Reviewer-Token": token },
    body: JSON.stringify({ decision, ...(reason ? { reason } : {}) }),
  });
  if (!response.ok) throw new Error(await responseError(response));
  return (await response.json()) as SourceNote;
}
