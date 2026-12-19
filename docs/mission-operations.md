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
- `POST /api/v1/participants/profile` creates an anonymous profile and returns its credential once; the browser keeps it locally
- `GET /api/v1/participants/profile` validates the profile with `X-VAAYA-Participant-ID` and `X-VAAYA-Participant-Profile-Token`
- `POST /api/v1/missions/{mission_id}/join` after participant acknowledgement, using the stable pseudonymous profile
- `POST /api/v1/missions/{mission_id}/checkins` with the profile ID and credential
- `POST /api/v1/missions/{mission_id}/evidence/upload-url` and `POST /api/v1/missions/{mission_id}/evidence` for private, checksum-verified media
- `GET /api/v1/missions/{mission_id}/participant-records` with participant headers
- `POST /api/v1/missions/{mission_id}/batches` and `POST /api/v1/missions/{mission_id}/handover` with `X-VAAYA-Steward-Token`
- `GET /api/v1/steward/missions/{mission_id}/records` with `X-VAAYA-Steward-Token`
- `POST /api/v1/missions/{mission_id}/evidence/submit` with `X-VAAYA-Steward-Token`
- `GET /api/v1/review/missions` with `X-VAAYA-Reviewer-Token`
- `POST /api/v1/review/missions/{mission_id}` with `X-VAAYA-Reviewer-Token`
- `GET /api/v1/review/missions/evidence` and `GET /api/v1/review/missions/{mission_id}/evidence` with `X-VAAYA-Reviewer-Token`
- `POST /api/v1/review/missions/{mission_id}/evidence` with `X-VAAYA-Reviewer-Token`
- `GET /api/v1/rewards/me` with `X-VAAYA-Participant-ID` and `X-VAAYA-Participant-Profile-Token`
- `GET /api/v1/demo-vouchers?destination_id=goa` for the illustrative catalogue
- `GET /api/v1/demo-vouchers/me` and `POST /api/v1/demo-vouchers/{offer_id}/claim` with participant headers
- `GET /api/v1/demo-voucher-partner/vouchers?destination_id=goa` and `POST /api/v1/demo-voucher-partner/redeem` with `X-VAAYA-Demo-Partner-Token`
- `GET /api/v1/destinations/{destination_id}/impact` for aggregate independently reviewed outcomes
- `POST /api/v1/steward/missions/{mission_id}/rewards/reconcile` with `X-VAAYA-Steward-Token` to retry a pending issuance

Configure `VAAYA_MISSIONS_TABLE` and `VAAYA_MISSION_MEMBERS_TABLE` from the CloudFormation outputs, plus `VAAYA_STEWARD_TOKEN`, `VAAYA_STEWARD_ID`, `VAAYA_REVIEWER_TOKEN` and `VAAYA_REVIEWER_ID`. Configure `VAAYA_DEMO_VOUCHER_RECORDS_TABLE` and a separate `VAAYA_DEMO_PARTNER_TOKEN` for the partner console. Steward and reviewer identities must differ. Tokens and identities are backend settings, never request-body fields. This is a private operator workflow; it does not provide per-person accounts or public abuse throttling.

Public safety instructions are participant-facing. The steward safety plan is private to the steward workspace and reviewer queue. The check-in coordinate is private to those same views; public mission responses contain only the destination and zone. A permission reference is a source for human review, not automated proof that an activity is authorised.

## Evidence, check-ins and handover

The participant workspace is at `/missions/{id}/capture`. It records an arrival and departure check-in, accepts private photo/MP4 evidence in baseline, during, after and handover-receipt stages, supports batch QR scans, and shows the participant their own submitted records. Presigned S3 uploads are checked for declared type, file signature, length and SHA-256; duplicate file hashes are rejected. Consent to private mission review is recorded with the server receipt time.

Check-in coordinates are sent to the API only to calculate distance from the steward's private point. The database keeps the server time, reported accuracy and rounded distance, not raw participant coordinates. Browser location is client supplied and can be spoofed; it is a participation signal for human review, not proof of presence. Device capture times are optional and are not treated as proof.

Cleanup and other handover templates require multiple baseline and after views, at least one during view, and arrival/departure check-ins for every registered participant before completion review. A steward can register up to 20 unique non-hazardous batch labels after baseline evidence, download each QR as an SVG and print the physical label. Participants can scan labels with their camera or enter the printed code. The QR contains a versioned mission ID and batch code only; scans run in the browser and the API records one scan per participant and batch. A scan is an audit signal, not proof of physical custody, a substitute for handover, or a reward trigger. The steward records the handover to the partner approved on the mission, and the manifest must include every batch. Receipt reference and measured total weight are optional when unavailable; weight is an audit detail and never a per-kilogram reward input.

The independent evidence queue is at `/review/missions/evidence`. A reviewer can approve a mission as `approved_complete` or request changes with a reason. Stewards and reviewers can view private evidence through short-lived signed media URLs. A stable anonymous profile links the same participant across missions; the browser-held credential is the only way to recover that profile, and there is no account recovery.

## Verified rewards and destination impact

Approval sets reward issuance to pending, then attempts an idempotent ledger transaction for each registered participant. A ledger ID is unique per participant and mission; retries cannot duplicate XP or points. Impact Points are capped per participant by UTC month, XP is recorded separately, and no reward uses collection weight. If the reward tables or service are unavailable, mission approval remains saved with a pending ledger status; the mission steward can retry from `/steward`. Only the independent reviewer can approve completion.

The defaults are 10 Impact Points and 25 XP per approved mission, capped at 50 Impact Points and 250 XP per UTC month. Operators can change these with `VAAYA_REWARD_POINTS_PER_MISSION`, `VAAYA_REWARD_MONTHLY_CAP`, `VAAYA_REWARD_XP_PER_MISSION` and `VAAYA_REWARD_XP_MONTHLY_CAP`. They are provisional demonstration values, non-cash and not promises of benefits. Anonymous profiles are not identity verified, so multiple-profile abuse is possible; do not attach monetary value or merchant redemption to this ledger.

The participant wallet is at `/rewards`. The shared destination dashboard reads approved missions, their registered participant counts, evidence items, handed-over batches, reviewed handover records, reported handover weights and issued Impact Points. Weight appears only when a steward entered it, and is labelled self-reported rather than calibrated. Empty totals reflect configured records; the app does not seed activity or estimates.

The wallet also offers one illustrative demo voucher per anonymous participant and destination offer after the participant has an independently reviewed mission. The offer code does not spend Impact Points. At `/demo-partner`, an operator can replay the simulated redemption using the separately configured partner token. The voucher catalogue, partner names and redemptions are fictional demo records: they have zero cash value and do not imply a merchant agreement, product, discount, payment or reservation. The destination dashboard counts these only as demo redemptions.

## Operational limits

- Joining creates one pseudonymous roster entry per profile and mission. Profile creation is not identity verification; multiple profiles and cross-device duplication remain possible without sign-in and abuse throttling.
- AWS DynamoDB tables must be configured before the API can save or display missions. The UI reports unavailability instead of showing seeded or fabricated activity.
- Review approval applies to the submitted scope and schedule; the steward still checks local conditions on the day.
- Templates are generic starting points, not permission grants or destination-specific operational guidance.
- Participant media is kept private to the participant, steward and independent reviewer; photo/video metadata may remain in the original file. Avoid uploading faces, plates or personal details without consent.
- Camera scanning requires a secure browser context such as HTTPS or localhost; a printed batch code can be entered manually if camera access is unavailable. Bag weight calibration and automatic environmental measurement are not claimed.
