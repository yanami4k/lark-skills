from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
sys.dont_write_bytecode = True
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
FIXTURES = ROOT / "tests" / "fixtures"
sys.path.insert(0, str(SCRIPTS))


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


LEARN = load_module("learning_validator", SCRIPTS / "validate_learning_artifact.py")
AUDIT = load_module("docxxml_audit", SCRIPTS / "audit_docxxml.py")
BASE_PLAN = json.loads((ROOT / "references" / "examples" / "concept-inventory.min.json").read_text(encoding="utf-8"))
BASE_COVERAGE = json.loads((ROOT / "references" / "examples" / "source-coverage.min.json").read_text(encoding="utf-8"))
BASE_XML = (FIXTURES / "core-valid.xml").read_text(encoding="utf-8")


def control_result(kind: str, data: dict) -> dict:
    schema = LEARN.load_json(LEARN.KINDS[kind])
    return LEARN.validate(kind, data, schema)


def audit_text(
    xml_text: str,
    *,
    role: str = "core",
    plan: dict | None = None,
    coverage: dict | None = None,
    before_text: str | None = None,
    manifest: dict | None = None,
) -> dict:
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        xml_path = folder / "latest.xml"
        xml_path.write_text(xml_text, encoding="utf-8")
        plan_path = None
        coverage_path = None
        before_path = None
        manifest_path = None
        if plan is not None:
            plan_path = folder / "plan.json"
            plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
        if coverage is not None:
            coverage_path = folder / "coverage.json"
            coverage_path.write_text(json.dumps(coverage, ensure_ascii=False), encoding="utf-8")
        if before_text is not None:
            before_path = folder / "before.xml"
            before_path.write_text(before_text, encoding="utf-8")
        if manifest is not None:
            manifest_path = folder / "change.json"
            manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        args = SimpleNamespace(
            xml_file=xml_path,
            role=role,
            require_visual=False,
            require_engineering=False,
            key_section=[],
            min_key_section_chars=500,
            concept_plan=plan_path,
            source_coverage=coverage_path,
            before=before_path,
            change_manifest=manifest_path,
            duplicate_threshold=0.92,
            max_section_chars=4500,
            max_section_blocks=35,
            max_sentence_chars=90,
            max_table_cell_chars=80,
            max_table_cell_sentences=2,
            max_table_text_ratio=0.35,
            min_tables_for_density=3,
            json_output=True,
        )
        return AUDIT.audit(args)


class LearningMaterialTests(unittest.TestCase):
    def test_lark_standalone_trigger_and_examples(self) -> None:
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("创建、审计、原位修改、重组或增量扩写", skill)
        self.assertTrue(control_result("concept-inventory", BASE_PLAN)["passed"])
        self.assertTrue(control_result("source-coverage", BASE_COVERAGE)["passed"])

    def test_combined_contract_references_single_upstream_schema(self) -> None:
        accepted = json.loads((ROOT / "references" / "accepted-handoff-versions.json").read_text(encoding="utf-8"))
        self.assertEqual(["observe.handoff/1.x"], accepted["accepted_schema_versions"])
        schema = (ROOT / accepted["normative_schema"]).resolve()
        self.assertTrue(schema.exists())
        self.assertFalse((ROOT / "references" / "schemas" / "observation-artifacts-v1.schema.json").exists())

    def test_applicable_unmapped_source_blocks_completeness(self) -> None:
        coverage = copy.deepcopy(BASE_COVERAGE)
        coverage["coverage"][0]["status"] = "unmapped"
        coverage["coverage"][0]["concept_refs"] = []
        codes = {entry["code"] for entry in control_result("source-coverage", coverage)["errors"]}
        self.assertIn("applicable_source_unmapped", codes)

    def test_excluded_source_with_reason_passes(self) -> None:
        coverage = copy.deepcopy(BASE_COVERAGE)
        entry = coverage["coverage"][0]
        entry.update({"applicable": False, "status": "excluded_with_reason", "concept_refs": [], "reason_code": "version_not_applicable", "reason": "Only applies before version 2."})
        self.assertTrue(control_result("source-coverage", coverage)["passed"])

    def test_missing_to_fill_is_not_a_closed_exclusion(self) -> None:
        coverage = copy.deepcopy(BASE_COVERAGE)
        entry = coverage["coverage"][0]
        entry.update({"status": "excluded_with_reason", "concept_refs": [], "reason_code": "missing_to_fill", "reason": "正文仍需补齐。"})
        self.assertIn("source_missing_to_fill", {item["code"] for item in control_result("source-coverage", coverage)["errors"]})

    def test_many_weight_fives_warn(self) -> None:
        plan = copy.deepcopy(BASE_PLAN)
        for index in range(2):
            concept = copy.deepcopy(plan["concepts"][0])
            concept["name"] = f"主轴{index}"
            concept["heading_pattern"] = f"主轴{index}"
            concept["facets"][0]["name"] = f"责任{index}"
            concept["visual_refs"] = []
            plan["concepts"].append(concept)
        codes = {entry["code"] for entry in control_result("concept-inventory", plan)["warnings"]}
        self.assertIn("too_many_weight_fives", codes)

    def test_missing_weight_reason_and_cognitive_responsibility(self) -> None:
        plan = copy.deepcopy(BASE_PLAN)
        del plan["concepts"][0]["weight_reason"]
        del plan["concepts"][0]["cognitive_responsibility"]
        errors = control_result("concept-inventory", plan)["errors"]
        paths = {entry["path"] for entry in errors}
        self.assertIn("$.concepts[0].weight_reason", paths)
        self.assertIn("$.concepts[0].cognitive_responsibility", paths)

    def test_root_index_core_profiles_differ_and_guard_downgrade(self) -> None:
        root_result = audit_text(BASE_XML, role="root")
        index_result = audit_text(BASE_XML, role="index")
        core_result = audit_text(BASE_XML, role="core")
        self.assertNotIn("missing_concept_plan", {entry["code"] for entry in root_result["errors"]})
        self.assertNotIn("missing_concept_plan", {entry["code"] for entry in index_result["errors"]})
        self.assertIn("missing_concept_plan", {entry["code"] for entry in core_result["errors"]})
        plan = copy.deepcopy(BASE_PLAN)
        plan.update({"document_role": "root", "audit_profile": "navigation_root"})
        self.assertIn("possible_core_role_downgrade", {entry["code"] for entry in control_result("concept-inventory", plan)["errors"]})

    def test_facet_evidence_must_exist_and_be_unique(self) -> None:
        plan = copy.deepcopy(BASE_PLAN)
        plan["concepts"][0]["facets"][0]["evidence"]["value"] = "不存在的稳定锚点"
        codes = {entry["code"] for entry in audit_text(BASE_XML, plan=plan, coverage=BASE_COVERAGE)["errors"]}
        self.assertIn("facet_evidence_not_found", codes)
        duplicated = BASE_XML.replace("</p>\n  <whiteboard", " 创建后状态由 API 写为 queued。</p>\n  <whiteboard", 1)
        plan = copy.deepcopy(BASE_PLAN)
        plan["concepts"][0]["facets"][0]["evidence"]["value"] = "创建后状态由 API 写为 queued"
        result = audit_text(duplicated, plan=plan, coverage=BASE_COVERAGE)
        self.assertIn("facet_evidence_not_unique", {entry["code"] for entry in result["errors"]})

    def test_included_concept_requires_primary_source(self) -> None:
        plan = copy.deepcopy(BASE_PLAN)
        plan["concepts"][0]["derived_from"][0]["primary"] = False
        codes = {entry["code"] for entry in audit_text(BASE_XML, plan=plan, coverage=BASE_COVERAGE)["errors"]}
        self.assertIn("missing_primary_source", codes)

    def test_required_visual_must_be_in_or_adjacent_to_concept(self) -> None:
        visual = "  <whiteboard block_id=\"visual-task\"><p>draft → queued → complete；queued → failed → queued</p></whiteboard>\n"
        xml = BASE_XML.replace(visual, "").replace("</root>", visual + "</root>")
        codes = {entry["code"] for entry in audit_text(xml, plan=BASE_PLAN, coverage=BASE_COVERAGE)["errors"]}
        self.assertIn("concept_missing_required_visual", codes)

    def test_required_visual_needs_walkthrough_after_it(self) -> None:
        xml = BASE_XML.replace(
            "首先从 draft 创建任务；随后 API 把状态推进到 queued；Worker 完成工作后写为 complete。若进入 failed，恢复步骤先核对幂等键，再重新排队，最后确认权威状态收敛。图中的箭头只表示合法转换，不表示每次执行都成功。",
            "图示。",
        )
        codes = {entry["code"] for entry in audit_text(xml, plan=BASE_PLAN, coverage=BASE_COVERAGE)["errors"]}
        self.assertIn("visual_missing_walkthrough", codes)

    def test_visual_false_requires_reason(self) -> None:
        plan = copy.deepcopy(BASE_PLAN)
        concept = plan["concepts"][0]
        concept.update({"weight": 3, "visual_required": False, "visual_reason": "", "visual_refs": []})
        codes = {entry["code"] for entry in control_result("concept-inventory", plan)["errors"]}
        self.assertIn("string_too_short", codes)

    def test_duplicate_text_warning_has_locations_and_similarity(self) -> None:
        paragraph = "这一段解释权威状态、失败恢复、版本边界和工程影响，并且为了测试重复探测而包含足够长的连续说明。" * 3
        xml = f"<root><h1>A</h1><p>{paragraph}</p><h1>B</h1><p>{paragraph}</p><h1>官方资料</h1><p><a href=\"https://example.com\">source</a></p></root>"
        result = audit_text(xml, role="root")
        warning = next(entry for entry in result["warnings"] if entry["code"] == "duplicate_text")
        self.assertEqual("inter_concept", warning["matches"][0]["scope"])
        self.assertEqual(1.0, warning["matches"][0]["similarity"])

    def test_readability_heuristics_warn_without_failing_the_document(self) -> None:
        long_sentence = "这个句子同时解释业务目标、状态所有权、失败恢复、权限边界、观测证据和上线策略，并且继续叠加多个条件与转折，让读者必须在一句话里保持过多上下文才能理解完整含义，同时还要记住版本差异、人工审批、回滚条件以及每一种异常路径怎样影响最终结果。"
        dense_cell = "先判断输入是否合法。随后读取权威状态。接着执行有副作用的动作。最后写回结果并完成对账。"
        tables = "".join(
            f"<table><tr><th>项目</th><th>说明</th></tr><tr><td>{index}</td><td>{dense_cell}</td></tr></table>"
            for index in range(3)
        )
        xml = f"<root><h1>正文</h1><p>{long_sentence}</p>{tables}<h1>官方资料</h1><p><a href=\"https://example.com\">source</a></p></root>"
        result = audit_text(xml, role="root")
        warning_codes = {entry["code"] for entry in result["warnings"]}
        self.assertTrue({"long_sentence_readability", "dense_table_cells", "table_heavy_document", "consecutive_tables"}.issubset(warning_codes))
        self.assertTrue(result["passed"])
        self.assertGreater(result["metrics"]["readability"]["table_text_ratio"], 0.35)

    def test_compact_prose_and_small_comparison_table_do_not_trigger_density_warnings(self) -> None:
        xml = """<root>
  <h1>正文</h1>
  <p>先确认业务目标。随后解释状态边界。最后说明失败恢复。</p>
  <table><tr><th>方案</th><th>特点</th></tr><tr><td>A</td><td>固定步骤</td></tr><tr><td>B</td><td>动态决策</td></tr></table>
  <p>这张表只比较重复字段。机制细节由正文继续解释。</p>
  <h1>官方资料</h1>
  <p><a href="https://example.com">source</a></p>
</root>"""
        result = audit_text(xml, role="root")
        warning_codes = {entry["code"] for entry in result["warnings"]}
        self.assertTrue({"long_sentence_readability", "dense_table_cells", "table_heavy_document", "consecutive_tables"}.isdisjoint(warning_codes))

    def test_readability_cli_rejects_unsafe_thresholds(self) -> None:
        run = subprocess.run(
            [sys.executable, str(SCRIPTS / "audit_docxxml.py"), str(FIXTURES / "core-valid.xml"), "--max-sentence-chars", "0", "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(2, run.returncode)
        self.assertIn("positive integer", run.stderr)
        run = subprocess.run(
            [sys.executable, str(SCRIPTS / "audit_docxxml.py"), str(FIXTURES / "core-valid.xml"), "--max-table-text-ratio", "1.5", "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(2, run.returncode)
        self.assertIn("between 0 and 1", run.stderr)

    def test_before_detects_unexpected_loss_duplicate_and_wrong_move(self) -> None:
        before = (FIXTURES / "diff-before.xml").read_text(encoding="utf-8")
        after = """<root>
  <h1 block_id="h-main">任务状态生命周期</h1>
  <p block_id="keep">核心状态由 API 持有。</p>
  <p block_id="keep">重复ID。</p>
  <h1 block_id="h-extra">附加说明</h1>
  <p block_id="move-me">重试属于失败恢复。</p>
  <h1 block_id="h-sources">官方资料</h1>
</root>"""
        manifest = {
            "schema_version": "change.manifest/1.0",
            "artifact_id": "wrong-move",
            "task_id": "test",
            "created_at": "2026-08-17T10:00:00+08:00",
            "before_ref": "before.xml",
            "after_ref": "after.xml",
            "actions": [{"action_id": "move", "action": "move", "block_ids": ["move-me"], "from_heading": "附加说明", "to_heading": "任务状态生命周期", "reason": "归位"}],
        }
        result = audit_text(after, role="root", before_text=before, manifest=manifest)
        codes = {entry["code"] for entry in result["errors"]}
        self.assertTrue({"unexpected_block_removal", "official_link_loss", "duplicate_block_id", "planned_move_wrong_destination"}.issubset(codes))

    def test_before_detects_unplanned_heading_and_resource_loss(self) -> None:
        after = BASE_XML.replace("任务状态生命周期</h1>", "任务生命周期改名</h1>", 1)
        visual = "  <whiteboard block_id=\"visual-task\"><p>draft → queued → complete；queued → failed → queued</p></whiteboard>\n"
        after = after.replace(visual, "")
        result = audit_text(after, role="root", before_text=BASE_XML)
        codes = {entry["code"] for entry in result["errors"]}
        self.assertIn("unplanned_heading_change", codes)
        self.assertIn("resource_count_loss", codes)

    def test_manifest_planned_delete_and_move_are_not_false_positives(self) -> None:
        result = audit_text(
            (FIXTURES / "diff-after-planned.xml").read_text(encoding="utf-8"),
            role="root",
            before_text=(FIXTURES / "diff-before.xml").read_text(encoding="utf-8"),
            manifest=json.loads((FIXTURES / "diff-change-manifest.json").read_text(encoding="utf-8")),
        )
        self.assertTrue(result["passed"])
        self.assertEqual([], result["change_audit"]["removed_unexpected"])
        self.assertEqual("move-me", result["change_audit"]["moved"][0]["block_id"])

    def test_old_audit_cli_and_v2_plan_remain_compatible(self) -> None:
        plan = {
            "version": 2,
            "concepts": [{
                "name": "任务状态生命周期",
                "heading_pattern": "任务状态生命周期",
                "weight": 4,
                "reason": "核心状态模型",
                "explanation_goal": "解释完整状态变化",
                "facets": [{"name": "状态转换", "evidence": "正文与图"}],
                "visual_required": True,
                "visual_reason": "多状态转换"
            }],
        }
        with tempfile.TemporaryDirectory() as directory:
            plan_path = Path(directory) / "v2.json"
            plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
            run = subprocess.run(
                [sys.executable, str(SCRIPTS / "audit_docxxml.py"), str(FIXTURES / "core-valid.xml"), "--role", "core", "--concept-plan", str(plan_path), "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
        self.assertEqual(0, run.returncode, run.stdout + run.stderr)
        self.assertTrue(json.loads(run.stdout)["passed"])

    def test_invalid_encoding_corruption_and_schema_errors_are_clear(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            bad = Path(directory) / "bad.json"
            bad.write_bytes(b"\xff\xfe\x00")
            run = subprocess.run(
                [sys.executable, str(SCRIPTS / "validate_learning_artifact.py"), str(bad), "--kind", "concept-inventory", "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
        self.assertEqual(2, run.returncode)
        self.assertIn("non_utf8_input", run.stdout)
        corrupted = audit_text("<root><h1>标题</h1><p>" + "?" * 3 + " " + chr(0xFFFD) + "</p></root>", role="root")
        self.assertIn("corruption", {entry["code"] for entry in corrupted["errors"]})
        invalid = copy.deepcopy(BASE_PLAN)
        del invalid["artifact_id"]
        self.assertIn("$.artifact_id", {entry["path"] for entry in control_result("concept-inventory", invalid)["errors"]})


if __name__ == "__main__":
    unittest.main()
