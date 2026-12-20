# Goa public transport schedule data

Kadamba Transport Corporation invites travel planning apps to use its GTFS schedule and states CC BY 4.0 attribution on its [official GTFS page](https://ktclgoa.com/gtfs/). That page reports its file was last updated on 20 January 2025. The [Mobility Database feed record](https://mobilitydatabase.org/feeds/gtfs/mdb-3630) lists a service period from 1 September 2023 through 1 August 2025. It is expired as of this project check on 19 December 2026.

VAAYA labels the feed as expired and never presents its trips as current departures. For the product demo, the Goa hub shows an archived snapshot count and a small sample of route/timetable examples indexed by BusMaps from Kadamba schedule data. The examples are explicitly historical; verify current service with Kadamba. No live bus locations, service alerts or seat availability are connected. The UI links to the operator and the individual BusMaps route pages.

## Validate a newly published archive

Download the archive from Kadamba's official GTFS page, then run:

```powershell
python scripts/validate_ktcl_gtfs.py .\gtfs.zip --as-of 2026-12-19 --output .\ktcl-gtfs-summary.json
```

The validator checks the required GTFS tables and columns, references between routes, trips and stops, stop-time formatting, calendar/feed date overlap and the feed's expiry date. It reports an approximate Goa filter summary only; the bounding box is a filtering aid, not an administrative boundary. Expired archives are rejected for current schedule import. The demo's small archived route preview is separately labeled and does not represent live or verified service.

After Kadamba publishes an in-date feed, the summary and actual schedule still require review and explicit import before the UI can display trips. This validation command does not enable live bus tracking.
