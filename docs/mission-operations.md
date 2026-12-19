# Community mission operating rules

1. A local steward defines the public location, activity scope, permission status, safety class and collection or handover route before publication.
2. Participants receive clear instructions and can opt in without sharing a public exact location.
3. Evidence is collected before, during and after the activity, with a mission and time context.
4. Collected material is handed only to an authorised local collector or partner; record a receipt or measured weight when available.
5. An independent reviewer approves or rejects the evidence before rewards or impact totals are updated.

Do not direct visitors into protected habitat, restricted land or unsafe areas. If permission or a safe handover route is unknown, keep the mission in draft.

## Implemented mission lifecycle

The current workflow uses destination templates and a shared mission model across Gulmarg, Goa, Rann of Kutch and Kaziranga:

1. A configured steward creates a private draft for a destination and visitor zone.
2. The draft records public activity and safety instructions, a separate private steward safety plan, permission status and reference, a scheduled window, and a private meeting coordinate with check-in radius. Cleanup templates also require a named handover partner before review.
3. The steward can submit only when permission is confirmed, a reference exists, safety is low or moderate, the schedule is future and timezone-aware, and the meeting area is complete.
4. A reviewer with a different configured identity approves or rejects the proposal. The reviewer cannot approve their own mission.
5. Approved missions appear on that destination's board. Participants acknowledge the public safety instructions before joining. Exact coordinates, organizer identity, permission reference and private plan are omitted from the public response.
6. During the approved schedule, the steward can activate the mission and view its private participant roster.

The board, steward workspace and review queue are at `/destinations/{id}`, `/steward` and `/review/missions`. Templates are in `data/mission_templates.json`. The API stores records in `MissionsTable` and `MissionMembersTable` from `infra/aws/community-reports.yaml`.

API endpoints:

- `GET /api/v1/mission-templates?destination_id=goa`
- `GET /api/v1/missions?destination_id=goa` for approved, in-window activity
- `POST /api/v1/missions` with `X-VAAYA-Steward-Token`
- `GET /api/v1/steward/missions` with `X-VAAYA-Steward-Token`
- `POST /api/v1/missions/{mission_id}/submit` with `X-VAAYA-Steward-Token`
- `POST /api/v1/missions/{mission_id}/start` with `X-VAAYA-Steward-Token`
- `GET /api/v1/missions/{mission_id}/roster` with `X-VAAYA-Steward-Token`
- `POST /api/v1/missions/{mission_id}/join` after participant acknowledgement
- `GET /api/v1/review/missions` with `X-VAAYA-Reviewer-Token`
- `POST /api/v1/review/missions/{mission_id}` with `X-VAAYA-Reviewer-Token`

Configure `VAAYA_MISSIONS_TABLE` and `VAAYA_MISSION_MEMBERS_TABLE` from the CloudFormation outputs, plus `VAAYA_STEWARD_TOKEN`, `VAAYA_STEWARD_ID`, `VAAYA_REVIEWER_TOKEN` and `VAAYA_REVIEWER_ID`. Steward and reviewer identities must differ. Tokens and identities are backend settings, never request-body fields. This is a private operator workflow; it does not provide per-person accounts or public abuse throttling.

Public safety instructions are participant-facing. The steward safety plan is private to the steward workspace and reviewer queue. The check-in coordinate is private to those same views; public mission responses contain only the destination and zone. A permission reference is a source for human review, not automated proof that an activity is authorised.

## Next lifecycle work

Mission evidence capture, member check-ins, unique bag or batch IDs, authorised handover receipts, independent evidence decisions, the reward ledger and impact totals remain separate features to build. The current status model reserves later states, but the current UI does not claim they are implemented or verified. This workflow issues no points.

## Operational limits

- Joining creates a pseudonymous roster entry. Individual accounts, join rate limits and duplicate prevention across devices are not implemented.
- AWS DynamoDB tables must be configured before the API can save or display missions. The UI reports unavailability instead of showing seeded or fabricated activity.
- Review approval applies to the submitted scope and schedule; the steward still checks local conditions on the day.
- Templates are generic starting points, not permission grants or destination-specific operational guidance.
