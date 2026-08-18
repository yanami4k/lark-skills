from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "validate_observation_artifact.py"
EXAMPLE = SKILL_ROOT / "references" / "examples" / "observation-handoff.min.json"
SCHEMA = SKILL_ROOT / "references" / "schemas" / "observation-artifacts-v1.schema.json"

SPEC = importlib.util.spec_from_file_location("observe_validator", SCRIPT)
assert SPEC and SPEC.loader
VALIDATOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VALIDATOR)


class ObserveArtifactTests(unittest.TestCase):
    def setUp(self) -> None:
        self.artifact = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        self.schema = json.loads(SCHEMA.read_text(encoding="utf-8"))

    def errors(self, artifact: dict, kind: str = "handoff") -> list[dict]:
        result = VALIDATOR.validate_schema(artifact, self.schema, self.schema)
        result.extend(VALIDATOR.validate_domain(artifact, VALIDATOR.KIND_NAMES[kind]))
        return result

    def test_observe_standalone_trigger_and_owner(self) -> None:
        skill = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("了解、接手、梳理、解释、审计、逆向分析或记录项目", skill)
        artifact = copy.deepcopy(self.artifact)
        artifact["write_owner"] = {
            "skill": "lark-observe-project",
            "target": "lark_document",
            "authorized": True,
        }
        artifact["next_actions"] = []
        self.assertEqual([], self.errors(artifact))

    def test_combined_handoff_has_unique_lark_owner(self) -> None:
        self.assertEqual([], self.errors(self.artifact))
        broken = copy.deepcopy(self.artifact)
        broken["write_owner"]["skill"] = "lark-observe-project"
        codes = {item["code"] for item in self.errors(broken)}
        self.assertIn("combined_write_owner_mismatch", codes)

    def test_legacy_protocol_skill_names_remain_readable(self) -> None:
        artifact = copy.deepcopy(self.artifact)
        artifact["producer_skill"] = "observe-project"
        artifact["write_owner"]["skill"] = "lark-expand-learning-materials"
        artifact["next_actions"][0]["owner"] = "lark-expand-learning-materials"
        self.assertEqual([], self.errors(artifact))

    def test_web_with_multi_repo_overlay(self) -> None:
        self.assertEqual("web-fullstack", self.artifact["project_shape"]["primary"])
        self.assertEqual(["multi-repo"], self.artifact["project_shape"]["overlays"])
        self.assertEqual([], self.errors(self.artifact))

    def test_unity_shape_routes(self) -> None:
        artifact = copy.deepcopy(self.artifact)
        artifact["project_shape"]["primary"] = "unity-game"
        artifact["project_shape"]["overlays"] = []
        self.assertEqual([], self.errors(artifact))
        self.assertTrue((SKILL_ROOT / "references" / "project-shapes" / "unity-game.md").exists())

    def test_cli_library_shape_routes(self) -> None:
        artifact = copy.deepcopy(self.artifact)
        artifact["project_shape"]["primary"] = "cli-library"
        artifact["project_shape"]["overlays"] = []
        self.assertEqual([], self.errors(artifact))
        self.assertTrue((SKILL_ROOT / "references" / "project-shapes" / "cli-library.md").exists())

    def test_standalone_shape_and_slice_manifests_validate(self) -> None:
        for filename, kind in (
            ("project-shape-manifest.min.json", "project-shape"),
            ("slice-manifest.min.json", "slice-manifest"),
        ):
            artifact = json.loads((SKILL_ROOT / "references" / "examples" / filename).read_text(encoding="utf-8"))
            errors = VALIDATOR.validate_schema(artifact, self.schema, self.schema)
            errors.extend(VALIDATOR.validate_domain(artifact, VALIDATOR.KIND_NAMES[kind]))
            self.assertEqual([], errors, filename)

    def test_readme_only_slice_is_rejected(self) -> None:
        artifact = copy.deepcopy(self.artifact)
        candidate = artifact["selected_slices"]["candidates"][0]
        candidate["entry"] = {"kind": "file_symbol", "value": "README.md"}
        candidate["evidence_targets"] = [{"kind": "file_symbol", "value": "docs/README.md"}]
        codes = {item["code"] for item in self.errors(artifact)}
        self.assertIn("readme_only_slice_evidence", codes)

    def test_rejected_important_slice_needs_reason(self) -> None:
        artifact = copy.deepcopy(self.artifact)
        rejected = copy.deepcopy(artifact["selected_slices"]["candidates"][0])
        rejected["slice_id"] = "slice-risk"
        rejected["slice_type"] = "failure_recovery"
        rejected["selection_status"] = "rejected"
        rejected["rejection_reason"] = ""
        rejected["criteria_scores"]["failure_recovery_risk"] = 5
        rejected["total_score"] = sum(rejected["criteria_scores"].values())
        artifact["selected_slices"]["candidates"].append(rejected)
        codes = {item["code"] for item in self.errors(artifact)}
        self.assertIn("missing_rejection_reason", codes)
        self.assertIn("highest_risk_slice_not_selected", codes)

    def test_missing_required_field_is_clear(self) -> None:
        artifact = copy.deepcopy(self.artifact)
        del artifact["artifact_id"]
        errors = self.errors(artifact)
        self.assertTrue(errors)

    def test_non_utf8_is_fatal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            path.write_bytes(b"\xff\xfe\x00")
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(path), "--kind", "handoff", "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
        self.assertEqual(2, result.returncode)
        self.assertIn("non_utf8_input", result.stdout)

    def test_deduplication_detects_id_and_idempotency_key(self) -> None:
        seen = [{"artifact_id": self.artifact["artifact_id"], "idempotency_key": self.artifact["idempotency_key"]}]
        errors = VALIDATOR.duplicate_errors(self.artifact, seen)
        self.assertEqual({"duplicate_artifact_id", "duplicate_idempotency_key"}, {item["code"] for item in errors})


if __name__ == "__main__":
    unittest.main()
