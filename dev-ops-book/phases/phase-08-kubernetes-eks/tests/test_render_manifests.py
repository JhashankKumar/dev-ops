from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

from scripts.render_manifests import render_manifests


CATALOG_PATH = (
    Path(__file__).resolve().parents[2]
    / "phase-01-foundations"
    / "architecture"
    / "service-catalog.json"
)


class ManifestRenderingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
        self.repositories = {
            service["name"]: (
                "123456789012.dkr.ecr.us-east-1.amazonaws.com/"
                f"ticketflow-dev/{service['name']}"
            )
            for service in self.catalog["services"]
        }

    def test_renders_all_services_with_contract_ports_and_security(self) -> None:
        output = render_manifests(self.catalog, self.repositories, "0.1.0")
        self.assertEqual(output.count("kind: Deployment"), 7)
        self.assertEqual(output.count("kind: Service\n"), 7)
        self.assertEqual(output.count("kind: PodDisruptionBudget"), 7)
        self.assertIn("runAsUser: 65532", output)
        self.assertIn("readOnlyRootFilesystem: true", output)
        self.assertIn("image: 123456789012.dkr.ecr.us-east-1.amazonaws.com/ticketflow-dev/frontend:0.1.0", output)
        for service, port in (
            ("frontend", 3000),
            ("gateway", 8080),
            ("user", 8081),
            ("event", 8082),
            ("booking", 8083),
            ("payment", 8084),
            ("notification", 8085),
        ):
            self.assertIn(f"name: {service}", output)
            self.assertIn(f"containerPort: {port}", output)

    def test_rejects_latest_tag(self) -> None:
        with self.assertRaisesRegex(ValueError, "non-latest"):
            render_manifests(self.catalog, self.repositories, "latest")

    def test_rejects_registry_for_wrong_service(self) -> None:
        invalid = copy.deepcopy(self.repositories)
        invalid["frontend"] = invalid["gateway"]
        with self.assertRaisesRegex(ValueError, "frontend must map"):
            render_manifests(self.catalog, invalid, "0.1.0")

    def test_rejects_missing_repository(self) -> None:
        invalid = copy.deepcopy(self.repositories)
        invalid.pop("payment")
        with self.assertRaisesRegex(ValueError, "exactly the seven"):
            render_manifests(self.catalog, invalid, "0.1.0")

    def test_rejects_catalog_port_drift(self) -> None:
        invalid = copy.deepcopy(self.catalog)
        invalid["services"][0]["port"] = 3001
        with self.assertRaisesRegex(ValueError, "Phase 1 contract"):
            render_manifests(invalid, self.repositories, "0.1.0")

    def test_rejects_duplicate_catalog_service(self) -> None:
        invalid = copy.deepcopy(self.catalog)
        invalid["services"].append(copy.deepcopy(invalid["services"][0]))
        with self.assertRaisesRegex(ValueError, "exactly seven"):
            render_manifests(invalid, self.repositories, "0.1.0")


if __name__ == "__main__":
    unittest.main()
