#!/usr/bin/env python3
"""Validate the machine-readable TicketFlow architecture contract."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


EXPECTED_SERVICES = {
    "frontend",
    "gateway",
    "user",
    "event",
    "booking",
    "payment",
    "notification",
}
EXPECTED_PLATFORM = {
    "edge": ["Route 53", "Application Load Balancer"],
    "compute": "Amazon EKS",
    "database": "Amazon RDS for PostgreSQL",
    "cache": "Redis",
    "messageQueue": "RabbitMQ",
}


def validate_catalog(catalog: Any) -> None:
    if not isinstance(catalog, dict):
        raise ValueError("catalog root must be a JSON object")
    if catalog.get("schemaVersion") != 1 or catalog.get("system") != "TicketFlow":
        raise ValueError("catalog must use schemaVersion 1 and system TicketFlow")

    services = catalog.get("services")
    if not isinstance(services, list):
        raise ValueError("services must be a JSON array")

    names: list[str] = []
    ports: list[int] = []
    for service in services:
        if not isinstance(service, dict):
            raise ValueError("each service must be a JSON object")
        name = service.get("name")
        port = service.get("port")
        if not isinstance(name, str) or not name:
            raise ValueError("every service must have a non-empty name")
        if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
            raise ValueError(f"{name} must have a TCP port from 1 through 65535")
        if not isinstance(service.get("responsibility"), str) or not service["responsibility"]:
            raise ValueError(f"{name} must have a non-empty responsibility")
        names.append(name)
        ports.append(port)

    if set(names) != EXPECTED_SERVICES or len(names) != len(EXPECTED_SERVICES):
        raise ValueError("service names must exactly match the seven TicketFlow services")
    if len(set(ports)) != len(ports):
        raise ValueError("service ports must be unique")

    for service in services:
        expected_owner = service["name"] if service["name"] in {
            "user",
            "event",
            "booking",
            "payment",
            "notification",
        } else None
        if service.get("dataOwner") != expected_owner:
            raise ValueError(f"{service['name']} has an unexpected dataOwner")

    if catalog.get("platform") != EXPECTED_PLATFORM:
        raise ValueError("platform must match the TicketFlow architecture contract")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, required=True, help="path to service-catalog.json")
    args = parser.parse_args()

    try:
        catalog = json.loads(args.catalog.read_text(encoding="utf-8"))
    except OSError as error:
        parser.error(f"cannot read {args.catalog}: {error}")
    except json.JSONDecodeError as error:
        parser.error(f"invalid JSON in {args.catalog}: {error}")

    try:
        validate_catalog(catalog)
    except ValueError as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1

    print("PASS: TicketFlow catalog has 7 services with unique valid ports")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
