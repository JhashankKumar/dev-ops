from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

from scripts.validate_network_plan import validate_plan


PLAN_PATH = Path(__file__).resolve().parents[1] / "network" / "network-plan.json"


class NetworkPlanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))

    def test_accepts_canonical_plan(self) -> None:
        vpc, subnet_count = validate_plan(self.plan)
        self.assertEqual(str(vpc), "10.40.0.0/16")
        self.assertEqual(subnet_count, 6)

    def test_rejects_overlapping_subnets(self) -> None:
        invalid = copy.deepcopy(self.plan)
        invalid["subnets"][1]["cidr"] = invalid["subnets"][0]["cidr"]
        with self.assertRaisesRegex(ValueError, "overlaps"):
            validate_plan(invalid)

    def test_rejects_subnet_outside_vpc(self) -> None:
        invalid = copy.deepcopy(self.plan)
        invalid["subnets"][0]["cidr"] = "10.41.0.0/24"
        with self.assertRaisesRegex(ValueError, "subnet of"):
            validate_plan(invalid)

    def test_rejects_missing_az_tier(self) -> None:
        invalid = copy.deepcopy(self.plan)
        invalid["subnets"].pop()
        with self.assertRaisesRegex(ValueError, "exactly one subnet"):
            validate_plan(invalid)

    def test_rejects_malformed_tier_type(self) -> None:
        invalid = copy.deepcopy(self.plan)
        invalid["subnets"][0]["tier"] = []
        with self.assertRaisesRegex(ValueError, "unknown subnet tier"):
            validate_plan(invalid)

    def test_rejects_non_string_vpc_cidr(self) -> None:
        invalid = copy.deepcopy(self.plan)
        invalid["vpcCidr"] = 123
        with self.assertRaisesRegex(ValueError, "canonical IPv4"):
            validate_plan(invalid)


if __name__ == "__main__":
    unittest.main()
