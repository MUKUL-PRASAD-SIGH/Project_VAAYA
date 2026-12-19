import io
import tempfile
from datetime import date
from pathlib import Path
from zipfile import ZipFile

from support import OfflineTest
from validate_ktcl_gtfs import FeedValidationError, validate_archive


class GTFSTests(OfflineTest):
    def archive(self, **changes):
        tables = {
            "agency.txt": "agency_name\nTEST ONLY synthetic operator\n",
            "stops.txt": "stop_id,stop_name,stop_lat,stop_lon\ns1,TEST ONLY,15.5,73.8\n",
            "routes.txt": "route_id,route_type\nr1,3\n",
            "trips.txt": "route_id,service_id,trip_id\nr1,service1,t1\n",
            "stop_times.txt": "trip_id,stop_id,stop_sequence,arrival_time,departure_time\nt1,s1,1,12:00:00,12:00:00\n",
            "calendar.txt": "service_id,start_date,end_date\nservice1,20260101,20261231\n",
            **changes,
        }
        directory = self.stack.enter_context(tempfile.TemporaryDirectory())
        path = Path(directory) / "fixture.zip"
        with ZipFile(path, "w") as archive:
            for filename, content in tables.items():
                archive.writestr(filename, content)
        return path

    def test_current_static_feed_is_not_realtime(self):
        result = validate_archive(self.archive(), date(2026, 12, 19))
        self.assertEqual(result["status"], "current_static")
        self.assertFalse(result["realtime_available"])
        self.assertEqual(result["counts"]["routes_with_a_stop_in_goa_filter"], 1)

    def test_expired_feed_rejected(self):
        path = self.archive(**{"calendar.txt": "service_id,start_date,end_date\nservice1,20230901,20250801\n"})
        with self.assertRaisesRegex(FeedValidationError, "expired"):
            validate_archive(path, date(2026, 12, 19))

    def test_future_feed_not_labelled_current(self):
        path = self.archive(**{"calendar.txt": "service_id,start_date,end_date\nservice1,20270101,20271231\n"})
        with self.assertRaisesRegex(FeedValidationError, "not started"):
            validate_archive(path, date(2026, 12, 19))

    def test_bad_references_times_and_archive_paths_rejected(self):
        for changes in (
            {"trips.txt": "route_id,service_id,trip_id\nunknown,service1,t1\n"},
            {"stop_times.txt": "trip_id,stop_id,stop_sequence,arrival_time,departure_time\nt1,s1,1,12:99:00,12:00:00\n"},
            {"../escape.txt": "TEST ONLY"},
        ):
            with self.subTest(changes=changes), self.assertRaises(FeedValidationError):
                validate_archive(self.archive(**changes), date(2026, 12, 19))
