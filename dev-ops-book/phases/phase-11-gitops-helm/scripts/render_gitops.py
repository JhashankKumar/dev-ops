#!/usr/bin/env python3
"""Render Argo CD project and environment Applications from approved inputs."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


PHASE_DIR = Path(__file__).resolve().parents[1]
EXPECTED_SERVICES = {
    "frontend": 3000,
    "gateway": 8080,
    "user": 8081,
    "event": 8082,
    "booking": 8083,
    "payment": 8084,
    "notification": 8085,
}
ECR_REPOSITORY = re.compile(
    r"^[0-9]{12}\.dkr\.ecr\.[a-z0-9-]+\.amazonaws\.com/"
    r"ticketflow-dev/[a-z][a-z0-9-]*$"
)
GIT_REPOSITORY = re.compile(
    r"^(?:https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\.git"
    r"|git@github\.com:[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\.git)$"
)
IMAGE_TAG = re.compile(r"^(?:sha-[0-9a-f]{40}|[0-9]+\.[0-9]+\.[0-9]+)$")


def validate_repositories(repositories: Any) -> dict[str, str]:
    if not isinstance(repositories, dict) or set(repositories) != set(EXPECTED_SERVICES):
        raise ValueError("repository map must contain exactly the seven TicketFlow services")
    result: dict[str, str] = {}
    for service, repository in repositories.items():
        if not isinstance(repository, str) or not ECR_REPOSITORY.fullmatch(repository):
            raise ValueError(f"{service} must use a TicketFlow ECR repository URL")
        if not repository.endswith("/" + service):
            raise ValueError(f"{service} repository URL must end with /{service}")
        result[service] = repository
    return result


def render_application(
    environment: str,
    repository_url: str,
    repositories: dict[str, str],
    image_tag: str,
) -> str:
    namespace = f"ticketflow-{environment}"
    lines = [
        "apiVersion: argoproj.io/v1alpha1",
        "kind: Application",
        "metadata:",
        f"  name: ticketflow-{environment}",
        "  namespace: argocd",
        "spec:",
        "  project: ticketflow",
        "  source:",
        f"    repoURL: {repository_url}",
        "    targetRevision: main",
        "    path: dev-ops-book/phases/phase-11-gitops-helm/charts/ticketflow",
        "    helm:",
        "      parameters:",
        "        - name: global.imageTag",
        f"          value: {image_tag}",
    ]
    for service in EXPECTED_SERVICES:
        lines.extend(
            [
                f"        - name: services.{service}.image.repository",
                f"          value: {repositories[service]}",
            ]
        )
    lines.extend(
        [
            "  destination:",
            "    server: https://kubernetes.default.svc",
            f"    namespace: {namespace}",
        ]
    )
    if environment == "dev":
        lines.extend(
            [
                "  syncPolicy:",
                "    automated:",
                "      prune: true",
                "      selfHeal: true",
                "    syncOptions:",
                "      - CreateNamespace=true",
            ]
        )
    else:
        lines.extend(
            [
                "  syncPolicy:",
                "    syncOptions:",
                "      - CreateNamespace=true",
            ]
        )
    return "\n".join(lines) + "\n"


def render_manifests(
    repository_url: str,
    repositories: Any,
    tags: dict[str, str],
) -> dict[str, str]:
    if not GIT_REPOSITORY.fullmatch(repository_url):
        raise ValueError("repository URL must be an HTTPS or SSH GitHub URL without credentials")
    validated_repositories = validate_repositories(repositories)
    if not isinstance(tags, dict) or set(tags) != {"dev", "staging", "prod"}:
        raise ValueError("tags must define dev, staging, and prod")
    for environment, tag in tags.items():
        if not isinstance(tag, str) or not IMAGE_TAG.fullmatch(tag):
            raise ValueError(f"{environment} tag must be a version or full immutable SHA tag")

    project_template = (
        PHASE_DIR / "gitops" / "templates" / "ticketflow-project.yaml.in"
    ).read_text(encoding="utf-8")
    root_template = (
        PHASE_DIR / "gitops" / "templates" / "root-application.yaml.in"
    ).read_text(encoding="utf-8")
    project = project_template.replace("${REPOSITORY_URL}", repository_url)
    root_application = root_template.replace("${REPOSITORY_URL}", repository_url)
    if "${" in project or "${" in root_application:
        raise ValueError("unresolved GitOps bootstrap template value")

    output = {
        "ticketflow-project.yaml": project,
        "root-application.yaml": root_application,
    }
    for environment in ("dev", "staging", "prod"):
        output[f"apps/ticketflow-{environment}.yaml"] = render_application(
            environment,
            repository_url,
            validated_repositories,
            tags[environment],
        )
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository-url", required=True)
    parser.add_argument("--repositories", type=Path, required=True)
    parser.add_argument("--dev-tag", required=True)
    parser.add_argument("--staging-tag", required=True)
    parser.add_argument("--prod-tag", required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    try:
        repositories = json.loads(args.repositories.read_text(encoding="utf-8"))
        rendered = render_manifests(
            args.repository_url,
            repositories,
            {
                "dev": args.dev_tag,
                "staging": args.staging_tag,
                "prod": args.prod_tag,
            },
        )
    except OSError as error:
        parser.error(f"cannot read {args.repositories}: {error}")
    except json.JSONDecodeError as error:
        parser.error(f"invalid JSON in {args.repositories}: {error}")
    except ValueError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    for relative_path, content in rendered.items():
        output_path = args.output_dir / relative_path
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(content, encoding="utf-8")
    print(f"Rendered {len(rendered)} Argo CD manifests into {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
