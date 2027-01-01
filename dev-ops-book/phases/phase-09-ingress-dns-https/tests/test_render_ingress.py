from __future__ import annotations

import unittest

from scripts.render_ingress import render_ingress


CERTIFICATE_ARN = (
    "arn:aws:acm:us-east-1:123456789012:"
    "certificate/12345678-1234-1234-1234-123456789abc"
)


class IngressRenderingTests(unittest.TestCase):
    def test_renders_only_frontend_https_ingress(self) -> None:
        manifest = render_ingress("tickets.example.com", CERTIFICATE_ARN)
        self.assertIn("host: tickets.example.com", manifest)
        self.assertIn(f"alb.ingress.kubernetes.io/certificate-arn: {CERTIFICATE_ARN}", manifest)
        self.assertIn('alb.ingress.kubernetes.io/ssl-redirect: "443"', manifest)
        self.assertIn(
            "alb.ingress.kubernetes.io/ssl-policy: "
            "ELBSecurityPolicy-TLS13-1-2-2021-06",
            manifest,
        )
        self.assertIn("name: frontend", manifest)
        self.assertIn("number: 3000", manifest)
        self.assertNotIn("${", manifest)
        self.assertNotIn("name: payment", manifest)

    def test_rejects_malformed_hostname(self) -> None:
        with self.assertRaisesRegex(ValueError, "DNS hostname"):
            render_ingress("*.example.com", CERTIFICATE_ARN)

    def test_rejects_malformed_certificate_arn(self) -> None:
        with self.assertRaisesRegex(ValueError, "ACM certificate"):
            render_ingress("tickets.example.com", "arn:aws:acm:bad")


if __name__ == "__main__":
    unittest.main()
