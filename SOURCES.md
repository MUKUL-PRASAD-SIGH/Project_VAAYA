# SOURCES.md — VAAYA Four-Destination Source Register

Research snapshot: **19 December 2026**. VAAYA supports Gulmarg, Goa, Rann of Kutch and Kaziranga. This register distinguishes public APIs, public datasets, official webpages and first-party community evidence. It does not imply special access or permission to scrape.

The app reads the machine-readable source catalog from [data/sources.json](data/sources.json) and destination place references from [data/places.json](data/places.json). The first place seed contains eight Gulmarg references, fifteen Goa references across five zones, eight Rann references and eight Kaziranga references. They link to official tourism references. Their `osm_feature_id` values are intentionally empty and the UI marks exact OSM matching as pending; a place-name match is not a verified map pin. The Rann weather representative point is separately attributed to OSM. Coordinates for weather are destination-area context points, not boundaries or local station measurements.

The shared Open-Meteo forecast connector requests current model fields on demand and caches successful responses for ten minutes. If a refresh fails, it returns the last response as `stale`; without a successful response it returns `unavailable`. It labels model time and server fetch time separately. The public free API is limited to non-commercial use under the provider's terms.

## A. Shared public data sources for all four destinations

| Source | URL | Data/use | Access type | Limitations and implementation notes |
|---|---|---|---|---|
| Open-Meteo Forecast API | https://open-meteo.com/en/docs | Hourly/daily forecast for checked coordinates in Gulmarg, Goa, Rann of Kutch and Kaziranga | Public API, no key for eligible non-commercial use | Published terms include non-commercial fair-use limits and CC BY 4.0 attribution. It is model forecast data, not official safety or activity-opening confirmation. |
| Open-Meteo Marine API | https://open-meteo.com/en/docs/marine-weather-api | Modelled wave/marine context for coastal coordinates in Goa where variables/coverage support it | Public API subject to Open-Meteo terms | Model guidance only; not official beach safety, lifeguard status or permission to swim. |
| OpenStreetMap | https://www.openstreetmap.org/ | Public places, roads, zones and map geography across all four clusters | Open data, ODbL | Attribute OSM and comply with ODbL. Use appropriate extracts/providers; do not bulk-scrape public Nominatim or public map tiles. |
| Nominatim usage policy | https://operations.osmfoundation.org/policies/nominatim/ | Geocoding policy reference | Public service policy | Maximum one request/second; identified User-Agent/Referer; no systematic grid queries or periodic bulk POI harvesting. |

## B. Destination source packs

### 1. Gulmarg, Jammu & Kashmir

| Source | URL | Data/use | Access approach | Limits |
|---|---|---|---|---|
| J&K Cable Car Corporation notifications | https://www.jammukashmircablecar.com/notifications.html | Gondola timings, maintenance/reopening notices and operator announcements | Public official page; monitor only if terms/robots allow, otherwise link and manually verify | Public webpage, not a confirmed external status API. A notice may not provide granular live cabin/queue status. |
| J&K Cable Car Corporation | https://www.jammukashmircablecar.com/ | Official operator information and visitor guidance | Public website and links | Do not infer operational status from weather. |
| J&K Tourism | https://jktdc.co.in/ | Destination/visitor information and public tourism links | Public webpages, curated source references | Verify exact operating dates, current contact details and source timestamps. |
| Open-Meteo + OSM | Shared sources above | Weather/model context, geography and public visitor places | Public API/open data | Match forecasts to the correct coordinate/station and show geographic scope. |

### 2. Goa

| Source | URL | Data/use | Access approach | Limits |
|---|---|---|---|---|
| Goa Tourism events calendar | https://goatourism.gov.in/events-calendar/ | Domestic/international events and Goa state festivals | Public webpage; permitted low-frequency monitoring or manual source-linked curation | Confirm dates/location from event detail before promoting. |
| Goa Transport GTFS | https://goatransport.gov.in/GTFS | Bus routes, stops and scheduled service times | Public downloadable GTFS dataset; page identifies CC BY 4.0 | The page reports a 31 Jan 2025 update; validate before use. Static schedule, not real-time bus tracking or seat inventory. |
| Kadamba Transport GTFS | https://ktclgoa.com/gtfs/ | Additional public bus route/schedule data | Public downloadable GTFS dataset; page identifies CC BY 4.0 | Page reports a 20 Jan 2025 update; validate and display data date. |
| Beach Vigil API portal | https://touapi.goa.gov.in/ | Official reference for Goa's beach monitoring application | Public landing page and reference only | Do not assume third-party read access or undocumented endpoint access. Not an MVP dependency. |
| Goa Tourism / GTDC travel safety | https://goa-tourism.com/media-room/travel-safety/ | Published beach/tourist safety advice | Public webpage | Static guidance, not a live beach status feed. Follow lifeguard/authority instructions. |
| Goa Police tourist tips | https://citizen.goapolice.gov.in/web/guest/tips-for-tourists | Published tourist safety guidance | Public webpage | Recheck current contact details before display. |
| Goa Tourism contact | https://goatourism.gov.in/contact-us/ | Tourism helpline and official contact details | Public webpage | Page lists 1364; recheck before publication/demo. |
| Goa Waste Management Corporation | https://www.goa.gov.in/department/goa-waste-management-corporation/ | Institutional waste-management context and public referral | Public government page | Not a live municipal collection or beach-litter feed. |
| GWMC official website | https://gwmc.goa.gov.in/ | Waste-management information | Public webpages | Use for context/referrals, not current collection status unless a feed is found. |

### 3. Rann of Kutch, Gujarat

| Source | URL | Data/use | Access approach | Limits |
|---|---|---|---|---|
| Gujarat Tourism — Rann Utsav | https://gujarattourism.com/fair-and-festival/rann-utsav.html | Seasonal festival dates, experience description and official visitor links | Public official page; monitor or manually curate source-linked records | Published information is not live tent/room inventory or a live show schedule. Recheck season dates before displaying. |
| Gujarat Tourism | https://www.gujarattourism.com/ | Destination/attraction details and official tourism information | Public webpages | Confirm exact venue, access permissions and dates; do not scrape protected booking flows. |
| Rann Utsav / Tent City booking information | Official booking links surfaced from Gujarat Tourism | Stay/experience booking handoff | Link out to official booking path | Do not claim room availability or price unless a current, authorised source provides it. |
| Open-Meteo + OSM | Shared sources above | Weather/model context and public visitor geography | Public API/open data | Weather is not a road/access clearance for the salt desert. |

### 4. Kaziranga, Assam

| Source | URL | Data/use | Access approach | Limits |
|---|---|---|---|---|
| Assam Tourism safari information | https://assamtourism.gov.in/Safari-packages.php | Safari packages, visitor information and booking pathway | Public official page; link to authorised booking | Booking page is not a confirmed public live vehicle/seat inventory API. |
| Nagaon district tourist place information | https://nagaon.assam.gov.in/tourist-place-detail/220 | Official district information about Kaziranga visitor context | Public official webpage | District page is static reference information, not live park gate/animal conditions. |
| Assam Tourism | https://assamtourism.gov.in/ | State tourism information and visitor guidance | Public webpages | Recheck park season dates and notices. |
| Park/forest authority notices | Relevant official Assam Forest/park pages linked from government sources | Park closures, visitor notices and protected-area guidance | Public official source links; monitor only if access terms permit | Do not infer safari availability or expose sensitive wildlife locations/sightings. |
| Open-Meteo + OSM | Shared sources above | Weather/model context and public visitor geography | Public API/open data | Use representative checked locations; never expose exact sensitive habitat coordinates. |

## C. First-party VAAYA community data (the distinctive layer)

| Data | Capture | Verification | Public display |
|---|---|---|---|
| Crowd observation | In-app short clip or structured report, server time and coarse zone | Duplicate/quality checks and independent corroboration; no false exact crowd count | Destination/zone, timestamp and `community_reported` or `community_corroborated` |
| Cleanliness issue | In-app capture and bounded public area | Steward triage; permission and mission approval before intervention | Public issue status; hide personal details and exact reporter coordinates |
| Local event/experience | Contributor details, time/location and optional media | Organiser or trusted local confirmation where possible | Source/trust label and date window |
| Facility/access issue | In-app report and optional evidence | Steward review or official/partner confirmation | Pending/confirmed/closed with status history |
| Cleanup participation | Mission capture session, roster, baseline/during/after, bag QR | Independent reviewer and authorised collector handover | Aggregated accepted mission outcomes |
| Reels/local videos | Consented short in-app capture | Moderation, duplicate checks and location-context review | Coarse zone and capture time; no exact contributor tracking |
| Activity/availability observation | Local guide/operator/visitor report | Partner or steward confirmation; expires quickly | Clearly labelled community/partner report, never official unless source proves it |

## D. Licence, access and operational notes

1. **Open-Meteo:** review current terms at https://open-meteo.com/en/terms. The free public API is intended for non-commercial use within published fair-use limits; attribution and CC BY 4.0 obligations apply. Suitable for the non-commercial hackathon prototype under those terms; not a blanket commercial licence.
2. **OpenStreetMap:** data is ODbL. Public Nominatim policy requires no more than one request per second, an identified User-Agent/Referer and prohibits systematic/bulk use. Follow map tile usage requirements and attribution.
3. **GTFS:** Goa/Kadamba feeds are static schedule data. Validate the downloaded archive and show its date. Do not call it live vehicle tracking or seat inventory.
4. **Public websites:** public visibility does not grant blanket scraping permission. Check robots.txt, site terms and request limits; use low-frequency conditional requests. Never bypass authentication, CAPTCHA, paywalls or bot controls. If automated access is not permitted, manually curate the source-linked fact and link to the source.
5. **Government app portals:** an API landing page does not prove open third-party access. Beach Vigil stays reference-only until usable public documentation and access terms are verified.
6. **Community evidence:** user reports are first-party content, not automatically truth. Obtain consent, minimise location data, protect children/identifiable bystanders, and label trust/verification state.
7. **Kaziranga and protected areas:** do not reveal precise sensitive wildlife locations or encourage access outside official visitor routes. Mission activity requires park/authority permission and must not disturb animals/habitats.
8. **Cleanup operations:** require permission for the activity area and an authorised waste handover pathway. VAAYA complements existing sanitation staff and contractors, not displaces them. Volunteers handle only pre-approved safe litter.
9. **Rewards:** any real partner-store credit needs sponsor funding and written merchant terms. Hackathon vouchers are demo-only, non-cash and have no real redemption value.

## E. Source coverage rule

Each destination pack must list sources by category and status:

- `live_api` — an API actually called successfully during the demo;
- `public_dataset` — downloaded/licensed dataset, with publication/update date;
- `official_page` — source link/monitor where permitted;
- `community` — VAAYA first-party contribution;
- `manual_curated` — manually checked record with source and review date;
- `unavailable` — expected source but no verified current data.

A destination is not labelled “fully live” merely because it has multiple source links. The UI should display exactly what is live, scheduled/static, manually curated, community-reported or unavailable.

This register is a research snapshot, not a guarantee that a source remains unchanged or accessible. Recheck pages, links, licences and update dates before demo or external publication.
