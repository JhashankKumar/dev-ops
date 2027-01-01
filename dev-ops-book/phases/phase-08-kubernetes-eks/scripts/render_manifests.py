#!/usr/bin/env python3
"""Render Kubernetes workloads from the canonical catalog and Terraform ECR output."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


PHASE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG = (
    PHASE_DIR.parent
    / "phase-01-foundations"
    / "architecture"
    / "service-catalog.json"
)
TEMPLATE_PATH = PHASE_DIR / "manifests" / "workload.yaml.in"
EXPECTED_PORTS = {
    "frontend": 3000,
    "gateway": 8080,
    "user": 8081,
    "event": 8082,
    "booking": 8083,
    "payment": 8084,
    "notification": 8085,
}
ECR_REPOSITORY = re.compile(
    r"(?P<registry>[0-9]{12}\.dkr\.ecr\.[a-z0-9-]+\.amazonaws\.com)"
    r"/(?P<project>[a-z0-9-]+)/(?P<service>[a-z][a-z0-9-]*)$"
)
IMAGE_TAG = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$")


def validate_catalog(catalog: Any) -> list[dict[str, Any]]:
    if (
        not isinstance(catalog, dict)
        or type(catalog.get("schemaVersion")) is not int
        or catalog.get("schemaVersion") != 1
        or catalog.get("system") != "TicketFlow"
    ):
        raise ValueError("catalog must describe TicketFlow")
    services = catalog.get("services")
    if not isinstance(services, list) or len(services) != len(EXPECTED_PORTS):
        raise ValueError("catalog must contain exactly seven service entries")

    actual: dict[str, int] = {}
    for service in services:
        if not isinstance(service, dict):
            raise ValueError("each service must be an object")
        name, port = service.get("name"), service.get("port")
        if (
            not isinstance(name, str)
            or isinstance(port, bool)
            or not isinstance(port, int)
        ):
            raise ValueError("each service requires a string name and integer port")
        actual[name] = port
    if actual != EXPECTED_PORTS:
        raise ValueError("service names and ports must match the Phase 1 contract")
    return services


def validate_repositories(repositories: Any) -> dict[str, str]:
    if not isinstance(repositories, dict) or set(repositories) != set(EXPECTED_PORTS):
        raise ValueError("repository map must contain exactly the seven TicketFlow services")

    validated: dict[str, str] = {}
    common_prefix: tuple[str, str] | None = None
    for service in EXPECTED_PORTS:
        repository = repositories[service]
        if not isinstance(repository, str):
            raise ValueError(f"{service} repository URL must be a string")
        match = ECR_REPOSITORY.fullmatch(repository)
        if match is None or match.group("service") != service:
            raise ValueError(f"{service} must map to its immutable AWS ECR repository")
        prefix = (match.group("registry"), match.group("project"))
        if common_prefix is not None and prefix != common_prefix:
            raise ValueError("all service repositories must use one ECR registry and project")
        common_prefix = prefix
        validated[service] = repository
    return validated


def render_manifests(catalog: Any, repositories: Any, tag: str) -> str:
    services = validate_catalog(catalog)
    validated_repositories = validate_repositories(repositories)
    if not IMAGE_TAG.fullmatch(tag) or tag.lower() == "latest":
        raise ValueError("tag must be an explicit non-latest image version")

    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    output = []
    for service in services:
        rendered = template
        values = {
            "SERVICE_NAME": service["name"],
            "PORT": str(service["port"]),
            "ECR_REPOSITORY": validated_repositories[service["name"]],
            "IMAGE_TAG": tag,
        }
        for key, value in values.items():
            rendered = rendered.replace("${" + key + "}", value)
        if "${" in rendered:
            raise ValueError(f"unresolved template value for {service['name']}")
        output.append(rendered.rstrip())
    return "\n---\n".join(output) + "\n"


def read_json(path: Path, parser: argparse.ArgumentParser) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError as error:
        parser.error(f"cannot read {path}: {error}")
    except json.JSONDecodeError as error:
        parser.error(f"invalid JSON in {path}: {error}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--repositories", type=Path, required=True)
    parser.add_argument("--tag", required=True, help="immutable release tag; not latest")
    args = parser.parse_args()

    catalog = read_json(args.catalog, parser)
    repositories = read_json(args.repositories, parser)
    try:
        output = render_manifests(catalog, repositories, args.tag)
    except ValueError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
