#!/usr/bin/env python3
"""Validate TicketFlow's two-AZ VPC subnet plan."""

from __future__ import annotations

import argparse
import ipaddress
import json
import sys
from pathlib import Path
from typing import Any


EXPECTED_TIERS = {"public", "application", "data"}


def validate_plan(plan: Any) -> tuple[ipaddress.IPv4Network, int]:
    if (
        not isinstance(plan, dict)
        or type(plan.get("schemaVersion")) is not int
        or plan.get("schemaVersion") != 1
    ):
        raise ValueError("plan must be an object with schemaVersion 1")
    if plan.get("system") != "TicketFlow":
        raise ValueError("plan system must be TicketFlow")

    vpc_cidr = plan.get("vpcCidr")
    if not isinstance(vpc_cidr, str):
        raise ValueError("vpcCidr must be a canonical IPv4 network")
    try:
        vpc = ipaddress.ip_network(vpc_cidr, strict=True)
    except (KeyError, ValueError, TypeError) as error:
        raise ValueError("vpcCidr must be a canonical IPv4 network") from error
    if not isinstance(vpc, ipaddress.IPv4Network):
        raise ValueError("vpcCidr must be IPv4")

    az_count = plan.get("availabilityZones")
    if isinstance(az_count, bool) or not isinstance(az_count, int) or az_count < 2:
        raise ValueError("availabilityZones must be an integer of at least 2")

    subnets = plan.get("subnets")
    if not isinstance(subnets, list) or not subnets:
        raise ValueError("subnets must be a non-empty array")

    names: set[str] = set()
    seen: list[tuple[str, ipaddress.IPv4Network]] = []
    tier_az_pairs: set[tuple[str, int]] = set()
    for subnet in subnets:
        if not isinstance(subnet, dict):
            raise ValueError("each subnet must be an object")
        name, tier, az = (
            subnet.get("name"),
            subnet.get("tier"),
            subnet.get("availabilityZone"),
        )
        if not isinstance(name, str) or not name:
            raise ValueError("every subnet must have a non-empty name")
        if name in names:
            raise ValueError(f"duplicate subnet name: {name}")
        names.add(name)
        if not isinstance(tier, str) or tier not in EXPECTED_TIERS:
            raise ValueError(f"{name} has an unknown subnet tier")
        if isinstance(az, bool) or not isinstance(az, int) or not 1 <= az <= az_count:
            raise ValueError(f"{name} has an invalid availabilityZone")

        cidr = subnet.get("cidr")
        if not isinstance(cidr, str):
            raise ValueError(f"{name} must have a canonical IPv4 CIDR")
        try:
            network = ipaddress.ip_network(cidr, strict=True)
        except (KeyError, ValueError, TypeError) as error:
            raise ValueError(f"{name} must have a canonical IPv4 CIDR") from error
        if not isinstance(network, ipaddress.IPv4Network) or not network.subnet_of(vpc):
            raise ValueError(f"{name} must be an IPv4 subnet of {vpc}")
        for other_name, other in seen:
            if network.overlaps(other):
                raise ValueError(f"{name} overlaps {other_name}")
        seen.append((name, network))

        pair = (tier, az)
        if pair in tier_az_pairs:
            raise ValueError(f"tier {tier} has more than one subnet in AZ {az}")
        tier_az_pairs.add(pair)

    expected_pairs = {
        (tier, az)
        for tier in EXPECTED_TIERS
        for az in range(1, az_count + 1)
    }
    if tier_az_pairs != expected_pairs:
        raise ValueError("each subnet tier must have exactly one subnet in every AZ")
    return vpc, len(seen)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True, help="path to network-plan.json")
    args = parser.parse_args()

    try:
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
    except OSError as error:
        parser.error(f"cannot read {args.plan}: {error}")
    except json.JSONDecodeError as error:
        parser.error(f"invalid JSON in {args.plan}: {error}")

    try:
        vpc, subnet_count = validate_plan(plan)
    except ValueError as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1

    print(
        f"PASS: {plan['availabilityZones']} AZs, {subnet_count} "
        f"non-overlapping subnets in {vpc}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
