from __future__ import annotations

import argparse
import copy
import json
import socket
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_loopback_port
import validate_service_catalog


CATALOG_PATH = (
    Path(__file__).resolve().parents[2]
    / "phase-01-foundations"
    / "architecture"
    / "service-catalog.json"
)


class ServiceCatalogTests(unittest.TestCase):
    def setUp(self) -> None:
        self.catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))

    def test_accepts_canonical_catalog(self) -> None:
        validate_service_catalog.validate_catalog(self.catalog)

    def test_rejects_duplicate_port(self) -> None:
        invalid = copy.deepcopy(self.catalog)
        invalid["services"][1]["port"] = invalid["services"][0]["port"]
        with self.assertRaisesRegex(ValueError, "ports must be unique"):
            validate_service_catalog.validate_catalog(invalid)

    def test_rejects_missing_service(self) -> None:
        invalid = copy.deepcopy(self.catalog)
        invalid["services"].pop()
        with self.assertRaisesRegex(ValueError, "exactly match"):
            validate_service_catalog.validate_catalog(invalid)

    def test_rejects_out_of_range_port(self) -> None:
        invalid = copy.deepcopy(self.catalog)
        invalid["services"][0]["port"] = 65536
        with self.assertRaisesRegex(ValueError, "TCP port"):
            validate_service_catalog.validate_catalog(invalid)


class LoopbackPortTests(unittest.TestCase):
    def test_accepts_a_listening_loopback_port(self) -> None:
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            port = listener.getsockname()[1]
            self.assertTrue(check_loopback_port.accepts_loopback(port))

    def test_rejects_an_unused_loopback_port(self) -> None:
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
        self.assertFalse(check_loopback_port.accepts_loopback(port))

    def test_rejects_invalid_port(self) -> None:
        with self.assertRaises(argparse.ArgumentTypeError):
            check_loopback_port.valid_port("65536")


if __name__ == "__main__":
    unittest.main()
