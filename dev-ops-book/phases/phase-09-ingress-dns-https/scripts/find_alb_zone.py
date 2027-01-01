#!/usr/bin/env python3
"""Find the exact ALB canonical hosted zone ID from AWS CLI JSON output."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def find_alb_zone(response: Any, dns_name: str) -> str:
    if not isinstance(response, dict):
        raise ValueError("load balancer response must be a JSON object")
    load_balancers = response.get("LoadBalancers")
    if not isinstance(load_balancers, list):
        raise ValueError("response must contain a LoadBalancers array")

    matches = [
        load_balancer
        for load_balancer in load_balancers
        if isinstance(load_balancer, dict)
        and load_balancer.get("DNSName") == dns_name
    ]
    if len(matches) != 1:
        raise ValueError(f"expected exactly one load balancer for {dns_name}")

    zone_id = matches[0].get("CanonicalHostedZoneId")
    if not isinstance(zone_id, str) or not zone_id.startswith("Z"):
        raise ValueError(f"{dns_name} has no valid canonical hosted zone ID")
    return zone_id


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dns-name", required=True, help="exact ALB DNS name")
    parser.add_argument("--response", type=Path, required=True, help="ELBv2 describe output JSON")
    args = parser.parse_args()

    try:
        response = json.loads(args.response.read_text(encoding="utf-8"))
        zone_id = find_alb_zone(response, args.dns_name)
    except OSError as error:
        parser.error(f"cannot read {args.response}: {error}")
    except json.JSONDecodeError as error:
        parser.error(f"invalid JSON in {args.response}: {error}")
    except ValueError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    print(zone_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
