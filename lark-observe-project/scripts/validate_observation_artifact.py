#!/usr/bin/env python3
"""Validate lark-observe-project JSON artifacts with only the Python standard library."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any


KIND_NAMES = {
    "handoff": "handoff",
    "project-shape": "project_shape_manifest",
    "slice-manifest": "slice_manifest",
}
SCHEMA_PATH = (
    Path(__file__).resolve().parent.parent
    / "references"
    / "schemas"
    / "observation-artifacts-v1.schema.json"
)


def issue(code: str, path: str, message: str, **details: Any) -> dict[str, Any]:
    value: dict[str, Any] = {"code": code, "path": path, "message": message}
    value.update(details)
    return value


def load_json(path: Path) -> Any:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError(f"non_utf8_input: {path}: {error}") from error
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError(
            f"invalid_json: {path}:{error.lineno}:{error.colno}: {error.msg}"
        ) from error


def resolve_ref(root_schema: dict[str, Any], reference: str) -> dict[str, Any]:
    if not reference.startswith("#/"):
        raise ValueError(f"unsupported_schema_ref: {reference}")
    value: Any = root_schema
    for part in reference[2:].split("/"):
        value = value[part.replace("~1", "/").replace("~0", "~")]
    if not isinstance(value, dict):
        raise ValueError(f"schema_ref_not_object: {reference}")
    return value


def type_matches(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "null":
        return value is None
    return False


def validate_schema(
    value: Any,
    schema: dict[str, Any],
    root_schema: dict[str, Any],
    path: str = "$",
) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    if "$ref" in schema:
        return validate_schema(value, resolve_ref(root_schema, schema["$ref"]), root_schema, path)
    if "oneOf" in schema:
        branch_errors = [
            validate_schema(value, branch, root_schema, path) for branch in schema["oneOf"]
        ]
        matches = [items for items in branch_errors if not items]
        if len(matches) != 1:
            errors.append(
                issue(
                    "one_of_mismatch",
                    path,
                    "The value must match exactly one artifact schema.",
                    branch_error_codes=[[item["code"] for item in items[:4]] for items in branch_errors],
                )
            )
        return errors
    if "const" in schema and value != schema["const"]:
        errors.append(issue("const_mismatch", path, f"Expected {schema['const']!r}."))
        return errors
    if "enum" in schema and value not in schema["enum"]:
        errors.append(issue("enum_mismatch", path, f"Expected one of {schema['enum']!r}."))
        return errors
    expected = schema.get("type")
    if isinstance(expected, str) and not type_matches(value, expected):
        errors.append(issue("type_mismatch", path, f"Expected {expected}."))
        return errors
    if isinstance(value, dict):
        for name in schema.get("required", []):
            if name not in value:
                errors.append(issue("missing_required_field", f"{path}.{name}", "Required field is missing."))
        properties = schema.get("properties", {})
        for name, child in value.items():
            if name in properties:
                errors.extend(validate_schema(child, properties[name], root_schema, f"{path}.{name}"))
            elif schema.get("additionalProperties") is False:
                errors.append(issue("unexpected_field", f"{path}.{name}", "Additional field is not allowed."))
    if isinstance(value, list):
        minimum = schema.get("minItems")
        if isinstance(minimum, int) and len(value) < minimum:
            errors.append(issue("too_few_items", path, f"Expected at least {minimum} items."))
        if schema.get("uniqueItems"):
            encoded = [json.dumps(item, sort_keys=True, ensure_ascii=False) for item in value]
            if len(set(encoded)) != len(encoded):
                errors.append(issue("duplicate_items", path, "Array items must be unique."))
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, child in enumerate(value):
                errors.extend(validate_schema(child, item_schema, root_schema, f"{path}[{index}]"))
    if isinstance(value, str):
        minimum = schema.get("minLength")
        if isinstance(minimum, int) and len(value) < minimum:
            errors.append(issue("string_too_short", path, f"Expected at least {minimum} characters."))
        pattern = schema.get("pattern")
        if isinstance(pattern, str) and not re.search(pattern, value):
            errors.append(issue("pattern_mismatch", path, f"Value does not match {pattern!r}."))
        if schema.get("format") == "date-time":
            try:
                datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError:
                errors.append(issue("invalid_date_time", path, "Expected an ISO 8601 date-time."))
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(issue("below_minimum", path, f"Minimum is {schema['minimum']}."))
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(issue("above_maximum", path, f"Maximum is {schema['maximum']}."))
    return errors


def validate_slices(selection: Any, path: str) -> list[dict[str, Any]]:
    if not isinstance(selection, dict):
        return []
    errors: list[dict[str, Any]] = []
    candidates = selection.get("candidates")
    selected_ids = selection.get("selected_ids")
    if not isinstance(candidates, list) or not isinstance(selected_ids, list):
        return errors
    ids = [item.get("slice_id") for item in candidates if isinstance(item, dict)]
    duplicates = sorted({item for item in ids if item and ids.count(item) > 1})
    if duplicates:
        errors.append(issue("duplicate_slice_id", f"{path}.candidates", "slice_id values must be unique.", ids=duplicates))
    candidate_by_id = {item.get("slice_id"): item for item in candidates if isinstance(item, dict)}
    for index, item in enumerate(candidates):
        if not isinstance(item, dict):
            continue
        scores = item.get("criteria_scores")
        if isinstance(scores, dict) and all(isinstance(value, int) and not isinstance(value, bool) for value in scores.values()):
            actual = sum(scores.values())
            if item.get("total_score") != actual:
                errors.append(issue("slice_score_mismatch", f"{path}.candidates[{index}].total_score", f"Expected sum {actual}."))
        status = item.get("selection_status")
        reason = item.get("rejection_reason")
        if status in {"rejected", "deferred"} and (not isinstance(reason, str) or not reason.strip()):
            errors.append(issue("missing_rejection_reason", f"{path}.candidates[{index}].rejection_reason", "Rejected or deferred slices need a concrete reason."))
    unknown_selected = [item for item in selected_ids if item not in candidate_by_id]
    if unknown_selected:
        errors.append(issue("unknown_selected_slice", f"{path}.selected_ids", "Selected IDs must exist in candidates.", ids=unknown_selected))
    status_selected = {item.get("slice_id") for item in candidates if isinstance(item, dict) and item.get("selection_status") == "selected"}
    if set(selected_ids) != status_selected:
        errors.append(issue("selected_status_mismatch", path, "selected_ids must exactly match candidates marked selected."))
    deviation = selection.get("selection_deviation_reason")
    if not 1 <= len(selected_ids) <= 3 and (not isinstance(deviation, str) or not deviation.strip()):
        errors.append(issue("slice_count_without_deviation", f"{path}.selection_deviation_reason", "Selecting outside 1-3 slices requires a reason."))
    selected = [candidate_by_id[item] for item in selected_ids if item in candidate_by_id]
    if selected and not any(item.get("slice_type") == "primary_value" for item in selected):
        errors.append(issue("main_value_slice_missing", path, "At least one selected slice must represent primary_value."))
    for item in selected:
        locators = [item.get("entry"), *item.get("evidence_targets", [])]
        values = [locator.get("value", "") for locator in locators if isinstance(locator, dict)]
        if values and all(re.search(r"(^|[/\\])readme(?:\.[a-z0-9]+)?(?::|$)", value, re.IGNORECASE) for value in values):
            errors.append(issue("readme_only_slice_evidence", path, "A selected slice needs source, runtime, contract, or state evidence beyond README."))
    if candidates and selected:
        def risk(item: dict[str, Any]) -> int:
            scores = item.get("criteria_scores", {})
            return max(scores.get("failure_recovery_risk", 0), scores.get("external_integration_risk", 0)) if isinstance(scores, dict) else 0
        highest = max(risk(item) for item in candidates if isinstance(item, dict))
        if max(risk(item) for item in selected) < highest:
            errors.append(issue("highest_risk_slice_not_selected", path, "Selected slices must cover the highest failure or external risk candidate."))
    return errors


def validate_domain(artifact: Any, expected_kind: str) -> list[dict[str, Any]]:
    if not isinstance(artifact, dict):
        return []
    errors: list[dict[str, Any]] = []
    actual_kind = artifact.get("artifact_kind")
    if actual_kind != expected_kind:
        errors.append(issue("artifact_kind_mismatch", "$.artifact_kind", f"Expected {expected_kind!r}."))
    shape = artifact.get("project_shape")
    if isinstance(shape, dict) and shape.get("primary") in shape.get("overlays", []):
        errors.append(issue("primary_shape_repeated_as_overlay", "$.project_shape.overlays", "Primary shape must not be repeated as an overlay."))
    if "selected_slices" in artifact:
        errors.extend(validate_slices(artifact.get("selected_slices"), "$.selected_slices"))
    owner = artifact.get("write_owner")
    if isinstance(owner, dict):
        skill = owner.get("skill")
        target = owner.get("target")
        if (skill == "none") != (target == "none"):
            errors.append(issue("invalid_write_owner_pair", "$.write_owner", "none skill and none target must appear together."))
        action_owners = {item.get("owner") for item in artifact.get("next_actions", []) if isinstance(item, dict)}
        downstream_names = {"lark-build-and-audit-learning-materials", "lark-expand-learning-materials"}
        if action_owners.intersection(downstream_names) and skill not in downstream_names | {"none"}:
            errors.append(issue("combined_write_owner_mismatch", "$.write_owner.skill", "A combined Lark handoff must name lark-build-and-audit-learning-materials or remain read-only."))
    evidence = artifact.get("evidence_ledger")
    if isinstance(evidence, list):
        ids = [item.get("evidence_id") for item in evidence if isinstance(item, dict)]
        if len(ids) != len(set(ids)):
            errors.append(issue("duplicate_evidence_id", "$.evidence_ledger", "evidence_id values must be unique."))
    return errors


def duplicate_errors(artifact: Any, seen: Any) -> list[dict[str, Any]]:
    if not isinstance(artifact, dict):
        return []
    records = seen.get("artifacts", []) if isinstance(seen, dict) else seen
    if not isinstance(records, list):
        return [issue("invalid_seen_index", "$", "Seen index must be an array or an object with artifacts array.")]
    errors: list[dict[str, Any]] = []
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            continue
        if record.get("artifact_id") == artifact.get("artifact_id"):
            errors.append(issue("duplicate_artifact_id", "$.artifact_id", "artifact_id already exists.", seen_index=index))
        if record.get("idempotency_key") and record.get("idempotency_key") == artifact.get("idempotency_key"):
            errors.append(issue("duplicate_idempotency_key", "$.idempotency_key", "idempotency_key already exists.", seen_index=index))
    return errors


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path, help="UTF-8 JSON artifact")
    parser.add_argument("--kind", choices=tuple(KIND_NAMES), required=True)
    parser.add_argument("--schema", type=Path, default=SCHEMA_PATH)
    parser.add_argument("--seen-index", type=Path, help="Read-only JSON index for deduplication")
    parser.add_argument("--json", action="store_true", dest="json_output")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        artifact = load_json(args.artifact)
        schema = load_json(args.schema)
        if not isinstance(schema, dict):
            raise ValueError("invalid_schema: schema root must be an object")
        errors = validate_schema(artifact, schema, schema)
        errors.extend(validate_domain(artifact, KIND_NAMES[args.kind]))
        duplicate = []
        if args.seen_index:
            duplicate = duplicate_errors(artifact, load_json(args.seen_index))
    except (OSError, ValueError, KeyError) as error:
        result = {"passed": False, "fatal": str(error), "errors": []}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2
    result = {
        "passed": not errors and not duplicate,
        "artifact": str(args.artifact.resolve()),
        "schema": str(args.schema.resolve()),
        "kind": args.kind,
        "errors": errors,
        "duplicates": duplicate,
        "semantic_caveat": "Schema validation does not prove factual accuracy, representative slices, or runtime behavior.",
    }
    if args.json_output:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("PASS" if result["passed"] else "FAIL")
        for item in errors + duplicate:
            print(f"ERROR {item['code']} {item['path']}: {item['message']}")
        print(result["semantic_caveat"])
    if duplicate:
        return 3
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
