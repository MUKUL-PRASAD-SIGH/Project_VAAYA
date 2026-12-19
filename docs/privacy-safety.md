# Privacy and safety principles

- Collect only the information needed to provide the requested destination or community feature.
- Keep precise contributor coordinates private. Public views use a coarse destination zone unless a person has clearly chosen otherwise.
- Report submission associates the selected destination and zone; it does not collect precise device GPS.
- Require explicit consent before submitted report media can appear publicly after review. Keep S3 objects private and serve approved media through expiring signed URLs.
- Keep AWS Rekognition assistance separately opt-in. When selected and enabled by the operator, the report image or video is processed by Rekognition for content-label suggestions; show these only to reviewers. Never let model output decide publication, rejection, safety or operational status.
- Record server receipt time separately from optional device capture time. Do not treat a client timestamp as proof of when or where media was captured.
- Keep duplicate-detection hashes and report media only as long as the documented retention policy requires; set that policy before a public launch.
- Show when a statement came from an official source, a partner, a steward, a community report or a curated demo record.
- Do not present a single community report as an official closure, safety notice or operational fact.
- Do not publish sensitive wildlife locations, restricted routes or precise locations that could increase risk.
- Require explicit permission before a community mission is listed as approved.
- Keep mission evidence private to its participant, steward and independent reviewer until a separate public-media consent workflow exists.
- Use participant coordinates only for a one-time geofence check; retain the server time, rounded distance and reported accuracy rather than raw GPS.
- Participant wallets use a random pseudonymous ID and a high-entropy browser-held credential. The server stores only a hash of the credential and the profile creation time; no name, email, phone number or device identifier is required. The browser stores this credential locally, so clearing browser data loses access to that anonymous profile and there is no account recovery.
- Pseudonymous profiles are not identity verification. A person can create multiple profiles or use different devices, so capped demo points do not prevent duplicate-account abuse and must not be exchanged for cash or promised benefits.
- Impact Points are issued only once per profile and independently approved mission, subject to a configurable UTC-month cap. Experience points are tracked separately. Neither reward is calculated from submitted weight; both are non-cash demonstration values.
- Mission batch QR scans are decoded in the browser and store only the participant, registered batch code and server time. A scan is not proof of physical custody, handover or impact and does not issue a reward.
- Demo voucher codes are private to the participant profile and the configured demo partner console. They are illustrative, have no cash value, do not spend Impact Points and do not represent a real shop transaction.
- Saved trip stops and simulated impact events stay in browser `localStorage` and are not synchronized to another device. If the user explicitly requests a Bedrock explanation, the API receives only the selected destination, impacted place, alternative place and linked source IDs.
- A trip-impact explanation is sent to Bedrock only after the user selects Generate. The API resolves only the selected destination, place and linked source from the local catalog; it does not send the saved trip title, date or unrelated stops. Bedrock data handling and retention follow the configured account/project and model policy. Keep the explanation labelled simulated and advisory.
- Do not claim an environmental outcome until its evidence has been reviewed.

This document records product safeguards; it is not legal advice or a substitute for destination-specific permissions.
