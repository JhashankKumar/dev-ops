from __future__ import annotations

import unittest

from scripts.find_alb_zone import find_alb_zone


class FindAlbZoneTests(unittest.TestCase):
    def setUp(self) -> None:
        self.response = {
            "LoadBalancers": [
                {
                    "DNSName": "ticketflow-edge-123.us-east-1.elb.amazonaws.com",
                    "CanonicalHostedZoneId": "Z35SXDOTRQ7X7K",
                },
                {
                    "DNSName": "other-alb-456.us-east-1.elb.amazonaws.com",
                    "CanonicalHostedZoneId": "Z26RNL4JYFTOTI",
                },
            ]
        }

    def test_selects_exact_dns_name(self) -> None:
        self.assertEqual(
            find_alb_zone(
                self.response,
                "ticketflow-edge-123.us-east-1.elb.amazonaws.com",
            ),
            "Z35SXDOTRQ7X7K",
        )

    def test_rejects_missing_load_balancer(self) -> None:
        with self.assertRaisesRegex(ValueError, "exactly one"):
            find_alb_zone(self.response, "missing.us-east-1.elb.amazonaws.com")

    def test_rejects_duplicate_exact_matches(self) -> None:
        self.response["LoadBalancers"].append(self.response["LoadBalancers"][0])
        with self.assertRaisesRegex(ValueError, "exactly one"):
            find_alb_zone(
                self.response,
                "ticketflow-edge-123.us-east-1.elb.amazonaws.com",
            )

    def test_rejects_invalid_zone_id(self) -> None:
        response = {
            "LoadBalancers": [
                {
                    "DNSName": "ticketflow-edge-123.us-east-1.elb.amazonaws.com",
                    "CanonicalHostedZoneId": "",
                }
            ]
        }
        with self.assertRaisesRegex(ValueError, "valid canonical"):
            find_alb_zone(
                response,
                "ticketflow-edge-123.us-east-1.elb.amazonaws.com",
            )


if __name__ == "__main__":
    unittest.main()
