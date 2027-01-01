from __future__ import annotations

import unittest

from scripts.render_gitops import render_manifests


class GitOpsRenderingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repositories = {
            service: (
                "123456789012.dkr.ecr.us-east-1.amazonaws.com/"
                f"ticketflow-dev/{service}"
            )
            for service in (
                "frontend",
                "gateway",
                "user",
                "event",
                "booking",
                "payment",
                "notification",
            )
        }
        self.tags = {
            "dev": "sha-" + "a" * 40,
            "staging": "sha-" + "b" * 40,
            "prod": "0.1.0",
        }

    def test_renders_project_root_and_three_environments(self) -> None:
        rendered = render_manifests(
            "https://github.com/example/ticketflow.git",
            self.repositories,
            self.tags,
        )
        self.assertEqual(len(rendered), 5)
        self.assertIn("namespace: ticketflow-dev", rendered["apps/ticketflow-dev.yaml"])
        self.assertIn("automated:", rendered["apps/ticketflow-dev.yaml"])
        self.assertNotIn("automated:", rendered["apps/ticketflow-staging.yaml"])
        self.assertNotIn("automated:", rendered["apps/ticketflow-prod.yaml"])
        self.assertIn("sha-" + "a" * 40, rendered["apps/ticketflow-dev.yaml"])
        self.assertIn("sourceRepos:", rendered["ticketflow-project.yaml"])
        self.assertIn("gitops/generated/apps", rendered["root-application.yaml"])

    def test_rejects_latest_tag(self) -> None:
        tags = dict(self.tags, dev="latest")
        with self.assertRaisesRegex(ValueError, "immutable SHA tag"):
            render_manifests(
                "https://github.com/example/ticketflow.git",
                self.repositories,
                tags,
            )

    def test_rejects_repository_url_with_credentials(self) -> None:
        with self.assertRaisesRegex(ValueError, "without credentials"):
            render_manifests(
                "https://user:token@github.com/example/ticketflow.git",
                self.repositories,
                self.tags,
            )

    def test_rejects_cross_service_ecr_repository(self) -> None:
        repositories = dict(self.repositories, frontend=self.repositories["gateway"])
        with self.assertRaisesRegex(ValueError, "end with /frontend"):
            render_manifests(
                "https://github.com/example/ticketflow.git",
                repositories,
                self.tags,
            )

    def test_rejects_incomplete_environment_tags(self) -> None:
        with self.assertRaisesRegex(ValueError, "define dev, staging, and prod"):
            render_manifests(
                "https://github.com/example/ticketflow.git",
                self.repositories,
                {"dev": self.tags["dev"]},
            )


if __name__ == "__main__":
    unittest.main()
