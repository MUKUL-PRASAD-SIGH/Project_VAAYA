import ipaddress
import os
import socket
import sys
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "scripts")]

_ORIG_CONNECT = socket.socket.connect
_ORIG_CONNECT_EX = socket.socket.connect_ex
_ORIG_CREATE_CONNECTION = socket.create_connection


def _is_loopback_address(address) -> bool:
    if not isinstance(address, tuple) or not address:
        return False
    host = str(address[0]).split("%")[0]
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _guarded_connect(self, address):
    if not _is_loopback_address(address):
        raise AssertionError("Network/AWS access forbidden in local tests")
    return _ORIG_CONNECT(self, address)


def _guarded_connect_ex(self, address):
    if not _is_loopback_address(address):
        raise AssertionError("Network/AWS access forbidden in local tests")
    return _ORIG_CONNECT_EX(self, address)


def _guarded_create_connection(address, *args, **kwargs):
    if not _is_loopback_address(address):
        raise AssertionError("Network/AWS access forbidden in local tests")
    return _ORIG_CREATE_CONNECTION(address, *args, **kwargs)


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
        for target in ("boto3.client", "boto3.resource", "boto3.session.Session.client", "boto3.session.Session.resource"):
            self.stack.enter_context(patch(target, side_effect=AssertionError("Network/AWS access forbidden in local tests")))
        for target, replacement in (
            ("socket.socket.connect", _guarded_connect),
            ("socket.socket.connect_ex", _guarded_connect_ex),
            ("socket.create_connection", _guarded_create_connection),
        ):
            self.stack.enter_context(patch(target, replacement))

    def mock(self, target, **kwargs):
        return self.stack.enter_context(patch(target, **kwargs))
