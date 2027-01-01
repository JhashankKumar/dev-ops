#!/usr/bin/env python3
"""Render the single public TicketFlow ALB Ingress."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


TEMPLATE = Path(__file__).resolve().parents[1] / "manifests" / "ingress.yaml.in"
HOSTNAME = re.compile(
    r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)"
    r"(?:\.(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?))+"
)
CERTIFICATE_ARN = re.compile(
    r"^arn:aws:acm:[a-z0-9-]+:[0-9]{12}:certificate/[0-9a-fA-F-]{36}$"
)


def render_ingress(host: str, certificate_arn: str) -> str:
    if not HOSTNAME.fullmatch(host):
        raise ValueError("host must be a lowercase DNS hostname with at least two labels")
    if not CERTIFICATE_ARN.fullmatch(certificate_arn):
        raise ValueError("certificate ARN must identify an ACM certificate in this AWS partition")

    template = TEMPLATE.read_text(encoding="utf-8")
    rendered = template.replace("${HOST}", host).replace(
        "${CERTIFICATE_ARN}", certificate_arn
    )
    if "${" in rendered:
        raise ValueError("unresolved Ingress template value")
    return rendered


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True, help="DNS hostname covered by the ACM certificate")
    parser.add_argument("--certificate-arn", required=True, help="issued ACM certificate ARN")
    args = parser.parse_args()

    try:
        rendered = render_ingress(args.host, args.certificate_arn)
    except ValueError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
