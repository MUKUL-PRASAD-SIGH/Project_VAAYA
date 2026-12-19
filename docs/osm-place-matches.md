# OpenStreetMap place references

The 40-row [human review worksheet](OSM_REVIEW_WORKSHEET.csv) records every
catalog place, candidate/direct object URLs, source evidence and blank human
sign-off fields. See [DATA_REVIEW_REPORT.md](DATA_REVIEW_REPORT.md) for the local
catalog/weather/GTFS check and its limits. No geometry is verified by the worksheet.

The place schema supports multiple OSM feature IDs because one visitor experience can span more than one mapped object. Candidate links are displayed as candidates until a reviewer checks the OSM objects and their geometry directly. They are never rendered as confirmed pins just because an identifier was found elsewhere.

The Gulmarg Gondola record links two candidate way IDs listed on the [Wikidata item for Gulmarg Gondola](https://www.wikidata.org/wiki/Q1554360), labelled there as the G1–G2 and G3–G4 lines. The destination hub links those OSM objects and the cross-reference. Their geometries still need direct OSM review before they can be called exact matches.

Each destination hub also embeds an OSM context map around its disclosed representative forecast coordinate. This gives visitors geographic context, not an official destination boundary or a verified attraction pin. The map deliberately has no place markers while exact place geometries remain unchecked.

All other place records retain the OSM name search and the `official_name_reference_pending_osm_match` state. Match each record only after checking its exact feature, geography and extent. Attribution is shown as `© OpenStreetMap contributors`; OSM data is available under the ODbL. A name search result alone is not a match.
