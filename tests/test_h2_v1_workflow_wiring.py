from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path


WORKFLOW = Path(".github/workflows/security-audit.yml")


def _job_id_script() -> str:
    source = WORKFLOW.read_text(encoding="utf-8")
    match = re.search(
        r'job_ids="\$\(python3 - <<\'PY\'\n(.*?)\n\s*PY\n\s*\)"',
        source,
        flags=re.DOTALL,
    )
    if not match:
        raise AssertionError("H2 legacy job-id extraction heredoc is missing")
    return textwrap.dedent(match.group(1))


class H2V1WorkflowWiringTests(unittest.TestCase):
    def test_workflow_fetches_report_apply_verify_through_the_bounded_helper(self):
        source = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("'Report pending migrations', 'Apply pending migrations', 'Verify target schema'", source)
        self.assertIn("test \"${#h2_job_ids[@]}\" -eq 3", source)
        self.assertIn("python3 -m scripts.security.fetch_h2_v1_job_log_markers", source)
        self.assertEqual(source.count("python3 -m scripts.security.validate_h2_main_evidence_v2"), 2)
        for argument in ("--report-job-id", "--apply-job-id", "--verify-job-id"):
            self.assertIn(argument, source)
        self.assertNotRegex(source, r"curl[^\n]*actions/jobs/.*/logs")

    def test_h2_gate_modules_start_without_pythonpath(self):
        for module in (
            "scripts.security.fetch_h2_v1_job_log_markers",
            "scripts.security.validate_h2_main_evidence_v2",
        ):
            with self.subTest(module=module):
                result = subprocess.run(
                    [sys.executable, "-m", module, "--help"],
                    cwd=Path.cwd(),
                    env={"PATH": os.environ["PATH"], "PYTHONDONTWRITEBYTECODE": "1"},
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=10,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("usage:", result.stdout.lower())

    def test_job_id_extraction_is_valid_python_and_returns_report_apply_verify(self):
        script = _job_id_script()
        compile(script, "h2-job-ids.py", "exec")
        with tempfile.TemporaryDirectory() as temporary:
            jobs_file = Path(temporary, "h2-v2-jobs.json")
            jobs_file.write_text(json.dumps({"jobs": [
                {"name": "Report pending migrations", "id": 11},
                {"name": "Apply pending migrations", "id": 12},
                {"name": "Verify target schema", "id": 13},
            ]}), encoding="utf-8")
            result = subprocess.run(
                ["python3", "-c", script],
                cwd=temporary,
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["11", "12", "13"])

    def test_job_id_extraction_rejects_duplicate_or_missing_jobs(self):
        script = _job_id_script()
        for jobs in (
            [
                {"name": "Report pending migrations", "id": 11},
                {"name": "Report pending migrations", "id": 14},
                {"name": "Apply pending migrations", "id": 12},
                {"name": "Verify target schema", "id": 13},
            ],
            [
                {"name": "Report pending migrations", "id": 11},
                {"name": "Apply pending migrations", "id": 12},
            ],
        ):
            with self.subTest(jobs=jobs), tempfile.TemporaryDirectory() as temporary:
                Path(temporary, "h2-v2-jobs.json").write_text(
                    json.dumps({"jobs": jobs}), encoding="utf-8"
                )
                result = subprocess.run(
                    ["python3", "-c", script],
                    cwd=temporary,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
