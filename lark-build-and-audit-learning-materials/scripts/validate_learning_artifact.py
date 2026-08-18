#!/usr/bin/env python3
"""Validate learning-control JSON artifacts with the Python standard library."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
KINDS = {
    "concept-inventory": ROOT / "references" / "schemas" / "concept-inventory-v3.schema.json",
    "source-coverage": ROOT / "references" / "schemas" / "source-coverage-v1.schema.json",
    "change-manifest": ROOT / "references" / "schemas" / "change-manifest-v1.schema.json",
}
ROLE_PROFILES = {"root": "navigation_root", "index": "topic_index", "core": "core_learning"}


def item(code: str, path: str, message: str, **details: Any) -> dict[str, Any]:
    result: dict[str, Any] = {"code": code, "path": path, "message": message}
    result.update(details)
    return result


def load_json(path: Path) -> Any:
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError(f"non_utf8_input: {path}: {error}") from error
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError(f"invalid_json: {path}:{error.lineno}:{error.colno}: {error.msg}") from error


def type_matches(value: Any, expected: Any) -> bool:
    choices = expected if isinstance(expected, list) else [expected]
    for choice in choices:
        if choice == "object" and isinstance(value, dict):
            return True
        if choice == "array" and isinstance(value, list):
            return True
        if choice == "string" and isinstance(value, str):
            return True
        if choice == "integer" and isinstance(value, int) and not isinstance(value, bool):
            return True
        if choice == "number" and isinstance(value, (int, float)) and not isinstance(value, bool):
            return True
        if choice == "boolean" and isinstance(value, bool):
            return True
        if choice == "null" and value is None:
            return True
    return False


def validate_schema(value: Any, schema: dict[str, Any], path: str = "$") -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    if "anyOf" in schema:
        branches = [validate_schema(value, branch, path) for branch in schema["anyOf"]]
        if all(branch for branch in branches):
            errors.append(item("any_of_mismatch", path, "Value must satisfy at least one alternative."))
            return errors
    if "const" in schema and value != schema["const"]:
        return [item("const_mismatch", path, f"Expected {schema['const']!r}.")]
    if "enum" in schema and value not in schema["enum"]:
        return [item("enum_mismatch", path, f"Expected one of {schema['enum']!r}.")]
    if "type" in schema and not type_matches(value, schema["type"]):
        return [item("type_mismatch", path, f"Expected {schema['type']!r}.")]
    if isinstance(value, dict):
        for name in schema.get("required", []):
            if name not in value:
                errors.append(item("missing_required_field", f"{path}.{name}", "Required field is missing."))
        properties = schema.get("properties", {})
        for name, child in value.items():
            if name in properties:
                errors.extend(validate_schema(child, properties[name], f"{path}.{name}"))
            elif schema.get("additionalProperties") is False:
                errors.append(item("unexpected_field", f"{path}.{name}", "Additional field is not allowed."))
    if isinstance(value, list):
        if isinstance(schema.get("minItems"), int) and len(value) < schema["minItems"]:
            errors.append(item("too_few_items", path, f"Expected at least {schema['minItems']} items."))
        child_schema = schema.get("items")
        if isinstance(child_schema, dict):
            for index, child in enumerate(value):
                errors.extend(validate_schema(child, child_schema, f"{path}[{index}]"))
    if isinstance(value, str):
        if isinstance(schema.get("minLength"), int) and len(value) < schema["minLength"]:
            errors.append(item("string_too_short", path, "String must not be empty."))
        if isinstance(schema.get("pattern"), str) and not re.search(schema["pattern"], value):
            errors.append(item("pattern_mismatch", path, f"Value does not match {schema['pattern']!r}."))
        if schema.get("format") == "date-time":
            try:
                datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError:
                errors.append(item("invalid_date_time", path, "Expected an ISO 8601 date-time."))
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(item("below_minimum", path, f"Minimum is {schema['minimum']}."))
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(item("above_maximum", path, f"Maximum is {schema['maximum']}."))
    return errors


def duplicates(values: list[Any]) -> list[Any]:
    return sorted({value for value in values if value is not None and values.count(value) > 1})


def concept_domain(data: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if not isinstance(data, dict):
        return errors, warnings
    role = data.get("document_role")
    if role in ROLE_PROFILES and data.get("audit_profile") != ROLE_PROFILES[role]:
        errors.append(item("role_profile_mismatch", "$.audit_profile", f"{role} requires {ROLE_PROFILES[role]}."))
    concepts = data.get("concepts", [])
    if not isinstance(concepts, list):
        return errors, warnings
    names = [concept.get("name") for concept in concepts if isinstance(concept, dict)]
    repeated = duplicates(names)
    if repeated:
        errors.append(item("duplicate_concept_name", "$.concepts", "Concept names must be unique.", names=repeated))
    included = [concept for concept in concepts if isinstance(concept, dict) and concept.get("included")]
    if role in {"root", "index"} and any(concept.get("weight", 0) >= 3 for concept in included):
        errors.append(item("possible_core_role_downgrade", "$.document_role", "Root/index documents cannot own high-weight explanatory concepts; use core or move the concept."))
    visual_by_id = {visual.get("visual_id"): visual for visual in data.get("visuals", []) if isinstance(visual, dict)}
    weight_fives = 0
    weight_ones = 0
    for index, concept in enumerate(concepts):
        if not isinstance(concept, dict):
            continue
        name = concept.get("name", f"concept-{index}")
        weight = concept.get("weight")
        if weight == 5:
            weight_fives += 1
        if weight == 1:
            weight_ones += 1
        if concept.get("included"):
            sources = concept.get("derived_from", [])
            primary = [source for source in sources if isinstance(source, dict) and source.get("primary")]
            if not primary:
                errors.append(item("missing_primary_source", f"$.concepts[{index}].derived_from", "Each included concept needs at least one primary source.", concept=name))
            source_ids = {source.get("source_id") for source in sources if isinstance(source, dict)}
            for facet_index, facet in enumerate(concept.get("facets", [])):
                if not isinstance(facet, dict):
                    continue
                unknown = [source_ref for source_ref in facet.get("source_refs", []) if source_ref not in source_ids]
                if unknown:
                    errors.append(item("facet_unknown_source_ref", f"$.concepts[{index}].facets[{facet_index}].source_refs", "Facet source_refs must resolve within derived_from.", concept=name, source_refs=unknown))
        if weight in {4, 5} and not concept.get("visual_required"):
            errors.append(item("high_weight_visual_not_required", f"$.concepts[{index}].visual_required", "Weight 4-5 concepts require a visual.", concept=name))
        if weight in {4, 5} and not concept.get("main_model_or_slice_refs"):
            warnings.append(item("high_weight_missing_model_or_slice_ref", f"$.concepts[{index}].main_model_or_slice_refs", "High-weight concepts should connect to the main model or observed slice.", concept=name))
        if concept.get("merge_candidate"):
            warnings.append(item("merge_candidate_present", f"$.concepts[{index}]", "Resolve merge candidates before claiming the inventory is final.", concept=name))
        if weight == 1 and not concept.get("merge_candidate"):
            warnings.append(item("weight_one_not_merge_candidate", f"$.concepts[{index}]", "Weight 1 has no independent cognitive responsibility and should normally merge into its parent.", concept=name))
        if isinstance(weight, int) and weight <= 2 and concept.get("visual_required"):
            warnings.append(item("peripheral_visual_budget", f"$.concepts[{index}].visual_required", "Recheck whether a peripheral concept is consuming visual/page budget needed by the main model.", concept=name))
        if isinstance(name, str) and re.search(r"\b(API|参数|选项|方法|method|option)\b", name, re.IGNORECASE) and isinstance(weight, int) and weight >= 4:
            warnings.append(item("peripheral_api_overweighted", f"$.concepts[{index}].weight", "Peripheral API details may be overweighted.", concept=name))
        for visual_ref in concept.get("visual_refs", []):
            if visual_ref not in visual_by_id:
                errors.append(item("unknown_visual_ref", f"$.concepts[{index}].visual_refs", "visual_ref does not exist.", visual_ref=visual_ref))
    if included and weight_fives > max(2, len(included) // 2):
        warnings.append(item("too_many_weight_fives", "$.concepts", "Too many concepts are weight 5; recheck the single main model and merge candidates.", count=weight_fives))
    if weight_ones >= 3:
        warnings.append(item("over_split_weight_one_concepts", "$.concepts", "Several weight 1 entries suggest over-splitting; merge dependent fragments into parent concepts.", count=weight_ones))
    for visual_id, visual in visual_by_id.items():
        covered = visual.get("covered_concepts", [])
        locations = {entry.get("concept") for entry in visual.get("walkthrough_locations", []) if isinstance(entry, dict)}
        missing = [name for name in covered if name not in locations]
        if missing:
            errors.append(item("shared_visual_missing_walkthrough", "$.visuals", "Every covered concept needs its own walkthrough location.", visual_id=visual_id, concepts=missing))
    return errors, warnings


def coverage_domain(data: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if not isinstance(data, dict):
        return errors, warnings
    sources = data.get("sources", [])
    source_ids = [source.get("source_id") for source in sources if isinstance(source, dict)]
    if duplicates(source_ids):
        errors.append(item("duplicate_source_id", "$.sources", "source_id values must be unique."))
    known = set(source_ids)
    for index, entry in enumerate(data.get("coverage", [])):
        if not isinstance(entry, dict):
            continue
        status = entry.get("status")
        if entry.get("source_id") not in known:
            errors.append(item("unknown_coverage_source", f"$.coverage[{index}].source_id", "Coverage source_id is not declared."))
        if status == "mapped" and not entry.get("concept_refs"):
            errors.append(item("mapped_without_concept", f"$.coverage[{index}].concept_refs", "Mapped source sections need concept_refs."))
        if status == "excluded_with_reason" and (not entry.get("reason_code") or not str(entry.get("reason", "")).strip()):
            errors.append(item("excluded_without_reason", f"$.coverage[{index}]", "Excluded source sections need reason_code and reason."))
        if entry.get("applicable") and status == "unmapped":
            errors.append(item("applicable_source_unmapped", f"$.coverage[{index}]", "Applicable unmapped source blocks completeness."))
        if data.get("completeness_claim") and status in {"conflicting", "needs_verification"}:
            errors.append(item("unresolved_source_blocks_completeness", f"$.coverage[{index}]", "Conflicting or unverified source blocks prevent completeness_claim."))
        if entry.get("reason_code") == "missing_to_fill":
            errors.append(item("source_missing_to_fill", f"$.coverage[{index}]", "missing_to_fill is not a closed exclusion and blocks completeness."))
    return errors, warnings


def change_domain(data: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if not isinstance(data, dict):
        return errors, warnings
    actions = data.get("actions", [])
    ids = [action.get("action_id") for action in actions if isinstance(action, dict)]
    if duplicates(ids):
        errors.append(item("duplicate_action_id", "$.actions", "action_id values must be unique."))
    for index, action in enumerate(actions):
        if not isinstance(action, dict):
            continue
        kind = action.get("action")
        if kind == "move" and (not action.get("from_heading") or not action.get("to_heading")):
            errors.append(item("move_missing_headings", f"$.actions[{index}]", "Move actions require from_heading and to_heading."))
        if kind == "rename_heading" and (not action.get("from_heading") or not action.get("to_heading")):
            errors.append(item("rename_missing_headings", f"$.actions[{index}]", "rename_heading requires from_heading and to_heading."))
    return errors, warnings


DOMAIN = {
    "concept-inventory": concept_domain,
    "source-coverage": coverage_domain,
    "change-manifest": change_domain,
}


def validate(kind: str, data: Any, schema: dict[str, Any]) -> dict[str, Any]:
    errors = validate_schema(data, schema)
    domain_errors, warnings = DOMAIN[kind](data)
    errors.extend(domain_errors)
    return {
        "passed": not errors,
        "kind": kind,
        "errors": errors,
        "warnings": warnings,
        "info": [{"code": "semantic_review_required", "message": "Machine validation cannot prove knowledge completeness or explanation accuracy."}],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--kind", choices=tuple(KINDS), required=True)
    parser.add_argument("--schema", type=Path)
    parser.add_argument("--json", action="store_true", dest="json_output")
    args = parser.parse_args()
    schema_path = args.schema or KINDS[args.kind]
    try:
        result = validate(args.kind, load_json(args.artifact), load_json(schema_path))
    except (OSError, ValueError) as error:
        print(json.dumps({"passed": False, "fatal": str(error)}, ensure_ascii=False, indent=2))
        return 2
    result["artifact"] = str(args.artifact.resolve())
    result["schema"] = str(schema_path.resolve())
    if args.json_output:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("PASS" if result["passed"] else "FAIL")
        for entry in result["errors"]:
            print(f"ERROR {entry['code']} {entry['path']}: {entry['message']}")
        for entry in result["warnings"]:
            print(f"WARN  {entry['code']} {entry['path']}: {entry['message']}")
        print(result["info"][0]["message"])
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
