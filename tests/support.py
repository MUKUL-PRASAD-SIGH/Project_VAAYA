import os
import socket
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
        connect = socket.socket.connect
        def offline_connect(sock, address):
            if sys.platform == "win32" and sys._getframe(1).f_code is socket.socketpair.__code__ and address[0] in ("127.0.0.1", "::1"):
                return connect(sock, address)
            raise AssertionError("Network/AWS access forbidden in local tests")
        self.stack.enter_context(patch("socket.socket.connect", offline_connect))
        for target in ("boto3.client", "boto3.resource", "boto3.session.Session.client", "boto3.session.Session.resource",
                       "socket.socket.connect_ex", "socket.create_connection"):
            self.stack.enter_context(patch(target, side_effect=AssertionError("Network/AWS access forbidden in local tests")))

    def mock(self, target, **kwargs):
        return self.stack.enter_context(patch(target, **kwargs))
