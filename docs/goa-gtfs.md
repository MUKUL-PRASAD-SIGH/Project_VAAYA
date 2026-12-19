# Goa public transport schedule data

Kadamba Transport Corporation invites travel planning apps to use its GTFS schedule and states CC BY 4.0 attribution on its [official GTFS page](https://ktclgoa.com/gtfs/). That page reports its file was last updated on 20 January 2025. The [Mobility Database feed record](https://mobilitydatabase.org/feeds/gtfs/mdb-3630) lists a service period from 1 September 2023 through 1 August 2025. It is expired as of this project check on 19 December 2026.

VAAYA therefore hides those old trips and does not publish route or departure predictions from them. The Goa hub shows the source's update date, indexed service range, CC BY 4.0 attribution, and a link to Kadamba's official site. The hub does not claim live bus locations, service alerts, seat availability or current service from the static feed.

## Validate a newly published archive

Download the archive from Kadamba's official GTFS page, then run:

```powershell
python scripts/validate_ktcl_gtfs.py .\gtfs.zip --as-of 2026-12-19 --output .\ktcl-gtfs-summary.json
```

The validator checks the required GTFS tables and columns, references between routes, trips and stops, stop-time formatting, calendar/feed date overlap and the feed's expiry date. It reports an approximate Goa filter summary only; the bounding box is a filtering aid, not an administrative boundary. Expired archives are rejected and produce no timetable output. The checked-in project contains no downloaded GTFS archive or route predictions.

After Kadamba publishes an in-date feed, the summary and actual schedule still require review and explicit import before the UI can display trips. This validation command does not enable live bus tracking.
