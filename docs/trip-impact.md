# Saved trips and Trip Impact demo

Open `/trips` from the landing page or a destination hub. The planner uses the shared place catalogue for all four destinations. A trip stores an ordered list of place IDs, the source IDs/names linked when each stop was added, a trip title and optional travel date in this browser's `localStorage`.

The planner can run one explicit test scenario against a stop. It labels the event `DEMO / SIMULATED`, names the source reference attached to the stop, marks the stop as affected, and suggests an alternative already curated for the same destination. The user can apply that alternative to the itinerary. The event does not modify public destination data or assert that a real source changed.

The itinerary is local to the browser and is not synchronized across devices or tied to an account. Place records do not currently contain checked travel times, opening hours, booking availability or route dependencies. The planner does not infer these facts. Automatic monitoring of official pages is a separate future connector; only a real, permission-checked source change can be presented as detected.

## Optional Bedrock explanation

After the deterministic Trip Impact logic has selected an affected place and an alternative, the user can request a short Bedrock explanation. The API accepts only destination/place/source IDs and the literal `DEMO / SIMULATED` event label; it resolves the place and source context from the checked-in catalog and rejects cross-destination or unlinked references. No user-written prompt is accepted. The model is instructed to use only that context and not claim a real closure, safety condition or detected change. The deterministic facts and source limitations remain visible beside the generated text.

The feature is disabled by default. To enable it, set `VAAYA_ENABLE_BEDROCK_TRIP_EXPLANATIONS=true` and `VAAYA_BEDROCK_MODEL_ID` on the API. At stack deployment, pass the exact permitted model or inference-profile resource ARN(s) in the `BedrockModelResourceArns` parameter and attach the output `BedrockTripExplanationAccessPolicyArn` to the API role. Use an API Gateway or equivalent request throttle before enabling this public endpoint because each explanation can incur model usage charges. The Converse call needs `bedrock:InvokeModel` permission. See the [Bedrock Converse API](https://docs.aws.amazon.com/bedrock/latest/APIReference/API_runtime_Converse.html) and [Converse inference guide](https://docs.aws.amazon.com/bedrock/latest/userguide/conversation-inference.html).

The browser's Generate action is the user's explicit request to send context to AWS Bedrock. The API sends only the selected curated place summaries, linked source metadata and simulated event label; it does not send the trip name, travel date or other saved stops. The trip remains in browser storage. Bedrock data handling and retention depend on the account/project configuration and model policy. The summary is advisory text, not a source fact or decision.

Endpoints:

- `GET /api/v1/trip-impact/explanation/status`
- `POST /api/v1/trip-impact/explanation`
