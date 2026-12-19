import os
import sys
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "scripts")]


class OfflineTest(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.dict(os.environ, {
            "AWS_EC2_METADATA_DISABLED": "true",
            "VAAYA_REVIEWER_TOKEN": "test-only-reviewer-not-a-live-secret",
            "VAAYA_REVIEWER_ID": "test-reviewer",
            "VAAYA_STEWARD_TOKEN": "test-only-steward-not-a-live-secret",
            "VAAYA_STEWARD_ID": "test-steward",
            "VAAYA_SOURCE_CURATOR_TOKEN": "test-only-curator-not-a-live-secret",
            "VAAYA_SOURCE_CURATOR_ID": "test-curator",
            "VAAYA_DEMO_PARTNER_TOKEN": "test-only-partner-not-a-live-secret",
        }, clear=True))
        for target in ("boto3.client", "boto3.resource", "boto3.session.Session.client", "boto3.session.Session.resource",
                       "socket.socket.connect", "socket.socket.connect_ex", "socket.create_connection"):
            self.stack.enter_context(patch(target, side_effect=AssertionError("Network/AWS access forbidden in local tests")))

    def mock(self, target, **kwargs):
        return self.stack.enter_context(patch(target, **kwargs))
