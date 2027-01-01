from __future__ import annotations

import os
import subprocess
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "restore_rds_instance.sh"


class RestoreSafetyTests(unittest.TestCase):
    def test_requires_explicit_environment(self) -> None:
        result = subprocess.run(
            ["bash", str(SCRIPT)],
            capture_output=True,
            check=False,
            env={"PATH": os.environ.get("PATH", "")},
            text=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("AWS_PROFILE", result.stderr)

    def test_rejects_non_drill_target_before_aws_calls(self) -> None:
        environment = {
            **os.environ,
            "AWS_PROFILE": "ticketflow-dev",
            "AWS_REGION": "us-east-1",
            "EXPECTED_AWS_ACCOUNT_ID": "111122223333",
            "CONFIRM_NONPRODUCTION_RESTORE": "I_APPROVE_NONPRODUCTION_RESTORE",
            "SOURCE_DB_IDENTIFIER": "ticketflow-postgres",
            "RESTORE_DB_IDENTIFIER": "ticketflow-prod",
            "DB_SUBNET_GROUP": "ticketflow-data",
            "RDS_SECURITY_GROUP_ID": "sg-0123456789abcdef0",
        }
        result = subprocess.run(
            ["bash", str(SCRIPT)],
            capture_output=True,
            check=False,
            env=environment,
            text=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("must be a new ticketflow-drill-* identifier", result.stderr)

    def test_requires_nonproduction_approval_before_aws_calls(self) -> None:
        environment = {
            **os.environ,
            "AWS_PROFILE": "ticketflow-dev",
            "AWS_REGION": "us-east-1",
            "EXPECTED_AWS_ACCOUNT_ID": "111122223333",
            "SOURCE_DB_IDENTIFIER": "ticketflow-postgres",
            "RESTORE_DB_IDENTIFIER": "ticketflow-drill-20260115",
            "DB_SUBNET_GROUP": "ticketflow-data",
            "RDS_SECURITY_GROUP_ID": "sg-0123456789abcdef0",
        }
        result = subprocess.run(
            ["bash", str(SCRIPT)],
            capture_output=True,
            check=False,
            env=environment,
            text=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("approving a non-production restore", result.stderr)


if __name__ == "__main__":
    unittest.main()
