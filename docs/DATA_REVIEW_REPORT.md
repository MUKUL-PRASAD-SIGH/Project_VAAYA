# Local data review — 2026-12-19

## Catalog/API consistency

Offline tests compare all four destination detail, zone, place and source API
payloads to the checked-in catalogs. The source validator checks 40 places,
destination/zone/source integrity, declared dates, candidate OSM syntax and five
Goa zones. This does not certify the real-world correctness or current availability
of every linked tourism page.

## Representative weather-source check

One manual run called the existing Open-Meteo connector for each destination on
19 December 2026, without AWS. All four returned schema-valid `fresh` responses
with attribution, scope, source ID and provider observation time. The provider
observation string was `2026-12-19T20:30` in each point's `Asia/Kolkata` timezone.
These are model-context responses, not weather-station observations or access,
safari, mountain or beach-safety clearance. This was a local source check, not
the deployed four-hub/browser acceptance pass.

| Destination | Latitude, longitude | Coordinate source ID | Fetched at (UTC) | Scope |
|---|---|---|---|---|
| Gulmarg | 34.05363, 74.38188 | `open_meteo_geocoding` | 2026-12-19T15:02:28.696459Z | Town-area model context; mountain elevation/conditions vary |
| Goa | 15.49574, 73.82624 | `open_meteo_geocoding` | 2026-12-19T15:02:29.382045Z | Panjim representative point, not all coastal/inland locations |
| Rann of Kutch | 23.75849, 69.51056 | `openstreetmap` | 2026-12-19T15:02:30.053899Z | Dhordo visitor-area point, not the whole Rann |
| Kaziranga | 26.58925, 93.40847 | `open_meteo_geocoding` | 2026-12-19T15:02:30.752464Z | Representative park-area point; conditions vary across ranges/floodplain |

Each response attributes `Weather data by Open-Meteo.com`. The original source
definitions, limitations and license/attribution text remain in `data/sources.json`.
Coordinates and scope were checked for consistency with the catalog and response;
this run did not independently remap the intended geographic areas. Offline
tests also exercise unavailable, stale-cache and fresh-cache behavior.

## OSM human review worksheet

[`OSM_REVIEW_WORKSHEET.csv`](OSM_REVIEW_WORKSHEET.csv) contains all 40 IDs/names,
destination/zone, candidate object IDs and direct URLs where present, geometry
review status, evidence/source links, and blank human review date/reviewer/notes.
Thirty-nine entries are `unmatched`; Gulmarg Gondola is `candidate_unverified`
with two way references. No row claims that geometry was reviewed. No catalog
OSM ID or geography state was changed, and attraction pins remain withheld.

The human reviewer must inspect each intended place against the actual OSM
geometry and extent. Record reviewed evidence, date and identity before proposing
a verified match. Official name references and Wikidata cross-links are not
substitutes for that review. Keep unmatched rows unmatched when identity is
ambiguous. The worksheet is preparation, not completed human sign-off.

## Published KTCL feed check

A one-off GET of the [official GTFS page](https://ktclgoa.com/gtfs/) succeeded.
It still displayed “20th January 2025” and linked `/uploads/gtfs.zip`. The official
archive was downloaded to a temporary local path only (3,641,489 bytes); it was
not committed, imported or used to make predictions. Its calendar/feed metadata
still resolves to **2023-09-01 through 2025-08-01**, before this review date.

The strict validator rejected the actual archive with
`stop_times.arrival_time must use GTFS HH:MM:SS format` (exit 2). A separate
metadata-only inspection using the validator's calendar helpers established the
date range above; this did not override the validation failure. The catalog
therefore remains expired with zero loaded routes and no realtime predictions.

Synthetic GTFS tests cover a current static archive, expired/future service,
invalid references, invalid times and unsafe archive paths. A reproduced bug
allowed a not-yet-started feed to be labelled current; the validator now rejects
that case. A passing synthetic fixture is not evidence that a fresh operator feed
exists. Obtain and review a valid in-date published archive before any import.

No automated tourism/operator-page polling was enabled. Human source-term,
real-world permission, contributor-consent and place-geometry decisions remain
external release gates.
