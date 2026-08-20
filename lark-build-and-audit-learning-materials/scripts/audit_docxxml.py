#!/usr/bin/env python3
"""Audit Lark DocxXML structure without claiming semantic completeness."""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Iterable
from urllib.parse import urlsplit, urlunsplit
import xml.etree.ElementTree as ET

from audit_readability import readability_audit
from validate_learning_artifact import KINDS as CONTROL_SCHEMAS
from validate_learning_artifact import load_json as load_control_json
from validate_learning_artifact import validate as validate_control_artifact


HEADING_RE = re.compile(r"h([1-6])$")
SUPPLEMENT_RE = re.compile(r"系统化补充|系统化详解|进阶补充|其他知识")
CORRUPTION_RE = re.compile(r"\?{3,}|\ufffd")
SOURCE_RE = re.compile(r"官方资料|官方来源")
BOUNDARY_RE = re.compile(r"边界|限制|前提|例外|版本|取舍|规则")
PITFALL_RE = re.compile(r"误区|易错|失败|故障|排障|诊断|风险|权衡")
ENGINEERING_RE = re.compile(
    r"Agent|工程|项目|调试|性能|安全|恢复|可观测|Node\.js|Unity|浏览器"
)
VISUAL_TAGS = {"whiteboard", "table", "img", "image", "diagram"}
RESOURCE_TAGS = VISUAL_TAGS | {"pre"}
VALID_WEIGHTS = {1, 2, 3, 4, 5}
WALKTHROUGH_RE = re.compile(r"走读|阶段|步骤|首先|随后|接着|最后|箭头|节点|状态|从.+到|step|stage|first|then|finally", re.IGNORECASE)
BLOCK_ID_ATTRIBUTES = ("block_id", "block-id", "id", "data-block-id")
EFFECTIVE_TEXT_EXCLUDED_TAGS = {
    "a",
    "pre",
    "table",
    "whiteboard",
    "img",
    "image",
    "diagram",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
}


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_fragment(path: Path) -> ET.Element:
    text = path.read_text(encoding="utf-8-sig")
    try:
        root = ET.fromstring(text)
        if local_name(root.tag) == "root":
            return root
    except ET.ParseError:
        pass
    return ET.fromstring(f"<root>{text}</root>")


def direct_elements(root: ET.Element) -> list[ET.Element]:
    return [child for child in list(root) if isinstance(child.tag, str)]


def text_of(element: ET.Element) -> str:
    return "".join(element.itertext()).strip()


def effective_text_of(element: ET.Element) -> str:
    """Return explanatory prose, excluding headings, code, visuals, tables and link labels."""

    def collect(node: ET.Element) -> str:
        if local_name(node.tag) in EFFECTIVE_TEXT_EXCLUDED_TAGS:
            return node.tail or ""
        parts = [node.text or ""]
        for child in list(node):
            parts.append(collect(child))
        parts.append(node.tail or "")
        return "".join(parts)

    return re.sub(r"\s+", "", collect(element))


def urls_in(element: ET.Element) -> list[str]:
    urls: list[str] = []
    for node in element.iter():
        if local_name(node.tag) == "a" and node.get("href"):
            urls.append(normalize_url(node.get("href", "")))
    return list(dict.fromkeys(url for url in urls if url))


def normalize_url(url: str) -> str:
    value = url.strip()
    try:
        parts = urlsplit(value)
    except ValueError:
        return value
    if parts.scheme not in {"http", "https"}:
        return value
    return urlunsplit(
        (parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), parts.query, parts.fragment)
    )


def reference_units(element: ET.Element) -> Iterable[ET.Element]:
    if local_name(element.tag) in {"ul", "ol"}:
        yield from (child for child in list(element) if local_name(child.tag) == "li")
    else:
        yield element


def heading_level(element: ET.Element) -> int | None:
    match = HEADING_RE.match(local_name(element.tag))
    return int(match.group(1)) if match else None


def sections_for_heading(
    top: list[ET.Element], pattern: str
) -> list[tuple[ET.Element, list[ET.Element]]]:
    expression = re.compile(pattern, re.IGNORECASE)
    found: list[tuple[ET.Element, list[ET.Element]]] = []
    for start, element in enumerate(top):
        level = heading_level(element)
        if level is None or not expression.search(text_of(element)):
            continue
        end = len(top)
        for index in range(start + 1, len(top)):
            next_level = heading_level(top[index])
            if next_level is not None and next_level <= level:
                end = index
                break
        found.append((element, top[start + 1 : end]))
    return found


def section_metrics(
    pattern: str, heading: ET.Element, blocks: list[ET.Element]
) -> dict[str, object]:
    section_tags = Counter(local_name(node.tag) for block in blocks for node in block.iter())
    section_visuals = sum(section_tags[tag] for tag in VISUAL_TAGS)
    effective_characters = sum(len(effective_text_of(block)) for block in blocks)
    effective_blocks = sum(
        1
        for block in blocks
        if effective_text_of(block)
        or any(local_name(node.tag) in VISUAL_TAGS for node in block.iter())
    )
    return {
        "pattern": pattern,
        "heading": text_of(heading),
        "effective_characters": effective_characters,
        "content_blocks": effective_blocks,
        "visuals": section_visuals,
        "code_blocks": section_tags["pre"],
    }


def block_id(element: ET.Element) -> str | None:
    for name in BLOCK_ID_ATTRIBUTES:
        value = element.get(name)
        if value:
            return value
    return None


def stable_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def element_digest(element: ET.Element) -> str:
    tail = element.tail
    try:
        element.tail = None
        payload = ET.tostring(element, encoding="utf-8")
    finally:
        element.tail = tail
    return hashlib.sha256(payload).hexdigest()


def heading_contexts(top: list[ET.Element]) -> list[str]:
    current = "<document>"
    contexts: list[str] = []
    for element in top:
        if heading_level(element) is not None:
            current = text_of(element)
        contexts.append(current)
    return contexts


def element_records(top: list[ET.Element]) -> list[dict[str, object]]:
    contexts = heading_contexts(top)
    records: list[dict[str, object]] = []
    for index, element in enumerate(top):
        value = stable_text(text_of(element))
        records.append(
            {
                "index": index,
                "block_id": block_id(element),
                "tag": local_name(element.tag),
                "heading": contexts[index],
                "text": value,
                "digest": element_digest(element),
                "urls": urls_in(element),
                "element": element,
            }
        )
    return records


def visual_indexes(top: list[ET.Element]) -> list[int]:
    return [
        index
        for index, element in enumerate(top)
        if any(local_name(node.tag) in VISUAL_TAGS for node in element.iter())
    ]


def locate_heading_span(
    top: list[ET.Element], pattern: str
) -> tuple[int, int] | None:
    expression = re.compile(pattern, re.IGNORECASE)
    matches: list[tuple[int, int]] = []
    for start, element in enumerate(top):
        level = heading_level(element)
        if level is None or not expression.search(text_of(element)):
            continue
        end = len(top)
        for index in range(start + 1, len(top)):
            next_level = heading_level(top[index])
            if next_level is not None and next_level <= level:
                end = index
                break
        matches.append((start, end))
    return matches[0] if len(matches) == 1 else None


def locator_matches(root: ET.Element, top: list[ET.Element], locator: object) -> list[str]:
    if not isinstance(locator, dict):
        return []
    kind = locator.get("kind")
    value = locator.get("value")
    if not isinstance(value, str) or not value:
        return []
    if kind == "heading":
        return [text_of(element) for element in top if heading_level(element) is not None and value in text_of(element)]
    if kind == "block_id":
        return [
            block_id(element) or ""
            for element in root.iter()
            if block_id(element) == value
        ]
    if kind == "stable_anchor":
        matches: list[str] = []
        for index, element in enumerate(top):
            count = text_of(element).count(value)
            matches.extend(f"block:{index}:occurrence:{occurrence + 1}" for occurrence in range(count))
        return matches
    return []


def duplicate_text_matches(
    top: list[ET.Element], threshold: float
) -> list[dict[str, object]]:
    contexts = heading_contexts(top)
    candidates: list[tuple[int, str, str]] = []
    for index, element in enumerate(top):
        if local_name(element.tag) in {"pre", "table", "whiteboard", "img", "image", "diagram"}:
            continue
        normalized = re.sub(r"\W+", "", text_of(element)).lower()
        if len(normalized) >= 80:
            candidates.append((index, contexts[index], normalized))
    matches: list[dict[str, object]] = []
    for left_index in range(len(candidates)):
        for right_index in range(left_index + 1, len(candidates)):
            left = candidates[left_index]
            right = candidates[right_index]
            ratio = difflib.SequenceMatcher(None, left[2], right[2]).ratio()
            if ratio >= threshold:
                matches.append(
                    {
                        "left": {"block_index": left[0], "heading": left[1]},
                        "right": {"block_index": right[0], "heading": right[1]},
                        "scope": "intra_concept" if left[1] == right[1] else "inter_concept",
                        "similarity": round(ratio, 4),
                    }
                )
                if len(matches) >= 50:
                    return matches
    return matches


def source_section_urls(top: list[ET.Element]) -> set[str]:
    source_index = next(
        (
            index
            for index, element in enumerate(top)
            if local_name(element.tag) == "h1" and SOURCE_RE.search(text_of(element))
        ),
        -1,
    )
    if source_index < 0:
        return set()
    return {url for element in top[source_index + 1 :] for url in urls_in(element)}


def manifest_actions(manifest: object) -> dict[str, list[dict[str, object]]]:
    result: dict[str, list[dict[str, object]]] = {}
    if not isinstance(manifest, dict):
        return result
    for action in manifest.get("actions", []):
        if not isinstance(action, dict):
            continue
        for identifier in action.get("block_ids", []):
            if isinstance(identifier, str):
                result.setdefault(identifier, []).append(action)
    return result


def compare_documents(
    before_root: ET.Element,
    after_root: ET.Element,
    manifest: object,
) -> tuple[dict[str, object], list[dict[str, object]], list[dict[str, object]], list[dict[str, object]]]:
    before_top = direct_elements(before_root)
    after_top = direct_elements(after_root)
    before_records = element_records(before_top)
    after_records = element_records(after_top)
    errors: list[dict[str, object]] = []
    warnings: list[dict[str, object]] = []
    info: list[dict[str, object]] = []

    after_ids = [record["block_id"] for record in after_records if record["block_id"]]
    duplicate_ids = sorted(
        identifier
        for identifier, count in Counter(after_ids).items()
        if count > 1
    )
    if duplicate_ids:
        errors.append({"code": "duplicate_block_id", "block_ids": duplicate_ids})

    before_by_id = {
        record["block_id"]: record for record in before_records if record["block_id"]
    }
    after_by_id = {
        record["block_id"]: record for record in after_records if record["block_id"]
    }
    actions = manifest_actions(manifest)
    preserved: list[str] = []
    moved: list[dict[str, object]] = []
    modified: list[dict[str, object]] = []
    added: list[str] = []
    removed_planned: list[dict[str, object]] = []
    removed_unexpected: list[str] = []
    unresolved: list[dict[str, object]] = []

    for identifier, before in before_by_id.items():
        after = after_by_id.get(identifier)
        planned = actions.get(identifier, [])
        if after is None:
            destructive = [
                action
                for action in planned
                if action.get("action") in {"delete", "replace", "split", "merge", "rebuild"}
            ]
            if destructive:
                removed_planned.append(
                    {"block_id": identifier, "actions": [action.get("action_id") for action in destructive]}
                )
            else:
                removed_unexpected.append(identifier)
            continue
        same_digest = before["digest"] == after["digest"]
        same_heading = before["heading"] == after["heading"]
        if same_digest and same_heading:
            preserved.append(identifier)
        elif same_digest:
            record = {
                "block_id": identifier,
                "from_heading": before["heading"],
                "to_heading": after["heading"],
            }
            moved.append(record)
        else:
            modified.append(
                {
                    "block_id": identifier,
                    "from_heading": before["heading"],
                    "to_heading": after["heading"],
                }
            )
            before_tag = local_name(before["element"].tag)
            after_tag = local_name(after["element"].tag)
            if before_tag in {f"h{level}" for level in range(1, 7)} or after_tag in {f"h{level}" for level in range(1, 7)}:
                if not any(action.get("action") == "rename_heading" for action in planned):
                    errors.append(
                        {
                            "code": "unplanned_heading_change",
                            "block_id": identifier,
                            "before": {"tag": before_tag, "text": before["text"]},
                            "after": {"tag": after_tag, "text": after["text"]},
                        }
                    )

        for action in planned:
            if action.get("action") == "move":
                expected = action.get("to_heading")
                if after["heading"] != expected:
                    errors.append(
                        {
                            "code": "planned_move_wrong_destination",
                            "block_id": identifier,
                            "expected_heading": expected,
                            "actual_heading": after["heading"],
                        }
                    )
            if action.get("action") == "rename_heading" and local_name(after["element"].tag) in {f"h{level}" for level in range(1, 7)}:
                if after["text"] != action.get("to_heading"):
                    errors.append(
                        {
                            "code": "planned_heading_rename_mismatch",
                            "block_id": identifier,
                            "expected_heading": action.get("to_heading"),
                            "actual_heading": after["text"],
                        }
                    )

    added.extend(sorted(identifier for identifier in after_by_id if identifier not in before_by_id))
    if removed_unexpected:
        errors.append({"code": "unexpected_block_removal", "block_ids": removed_unexpected})

    expected_resource_loss = Counter()
    expected_url_loss: set[str] = set()
    for identifier, planned in actions.items():
        if identifier not in before_by_id or not any(action.get("action") in {"delete", "replace", "split", "merge", "rebuild"} for action in planned):
            continue
        before_record = before_by_id[identifier]
        after_record = after_by_id.get(identifier)
        before_resources = Counter(
            local_name(node.tag)
            for node in before_record["element"].iter()
            if local_name(node.tag) in RESOURCE_TAGS
        )
        after_resources = Counter()
        after_urls: set[str] = set()
        if after_record:
            after_resources.update(
                local_name(node.tag)
                for node in after_record["element"].iter()
                if local_name(node.tag) in RESOURCE_TAGS
            )
            after_urls.update(after_record["urls"])
        for tag in RESOURCE_TAGS:
            expected_resource_loss[tag] += max(0, before_resources[tag] - after_resources[tag])
        expected_url_loss.update(set(before_record["urls"]) - after_urls)

    before_counts = Counter(local_name(node.tag) for node in before_root.iter())
    after_counts = Counter(local_name(node.tag) for node in after_root.iter())
    resource_losses: list[dict[str, object]] = []
    for tag in sorted(RESOURCE_TAGS):
        unexplained = before_counts[tag] - after_counts[tag] - expected_resource_loss[tag]
        if unexplained > 0:
            resource_losses.append(
                {
                    "tag": tag,
                    "before": before_counts[tag],
                    "after": after_counts[tag],
                    "planned_loss": expected_resource_loss[tag],
                    "unexpected_loss": unexplained,
                }
            )
    if resource_losses:
        errors.append({"code": "resource_count_loss", "resources": resource_losses})

    lost_urls = sorted(
        source_section_urls(before_top)
        - source_section_urls(after_top)
        - expected_url_loss
    )
    if lost_urls:
        errors.append({"code": "official_link_loss", "urls": lost_urls})

    for identifier, planned in actions.items():
        for action in planned:
            kind = action.get("action")
            if identifier not in before_by_id:
                warnings.append(
                    {
                        "code": "change_manifest_unknown_block",
                        "block_id": identifier,
                        "action_id": action.get("action_id"),
                    }
                )
            elif kind in {"delete", "replace", "split", "merge", "rebuild"} and identifier in after_by_id and before_by_id[identifier]["digest"] == after_by_id[identifier]["digest"]:
                unresolved.append(
                    {"block_id": identifier, "action_id": action.get("action_id"), "reason": "planned change not observed"}
                )

    no_id_before = [record["index"] for record in before_records if not record["block_id"]]
    no_id_after = [record["index"] for record in after_records if not record["block_id"]]
    if no_id_before or no_id_after:
        info.append(
            {
                "code": "blocks_without_ids_unresolved",
                "before_indexes": no_id_before,
                "after_indexes": no_id_after,
            }
        )
    change = {
        "preserved": preserved,
        "moved": moved,
        "modified": modified,
        "added": added,
        "removed_planned": removed_planned,
        "removed_unexpected": removed_unexpected,
        "duplicated": duplicate_ids,
        "unresolved": unresolved,
        "resource_counts": {
            "before": {tag: before_counts[tag] for tag in sorted(RESOURCE_TAGS)},
            "after": {tag: after_counts[tag] for tag in sorted(RESOURCE_TAGS)},
        },
        "official_links_lost": lost_urls,
    }
    return change, errors, warnings, info


def audit_document_shell(
    root: ET.Element,
    top: list[ET.Element],
    full_text: str,
    args: argparse.Namespace,
) -> dict[str, object]:
    errors: list[dict[str, object]] = []
    warnings: list[dict[str, object]] = []
    headings = [
        (int(match.group(1)), text_of(element))
        for element in top
        if (match := HEADING_RE.match(local_name(element.tag)))
    ]

    corruption_count = len(CORRUPTION_RE.findall(ET.tostring(root, encoding="unicode")))
    if corruption_count:
        errors.append({"code": "corruption", "count": corruption_count})
    markers = SUPPLEMENT_RE.findall(full_text)
    if markers:
        errors.append({"code": "supplement_tail", "markers": sorted(set(markers))})
    if headings and headings[0][0] != 1:
        errors.append({"code": "first_heading_not_h1", "level": headings[0][0]})
    for previous, current in zip(headings, headings[1:]):
        if current[0] > previous[0] + 1:
            errors.append({"code": "heading_level_jump", "from": previous, "to": current})
    empty_headings = [level for level, title in headings if not title]
    if empty_headings:
        errors.append({"code": "empty_heading", "levels": empty_headings})

    h1_titles = [title for level, title in headings if level == 1]
    duplicate_h1 = sorted(title for title, count in Counter(h1_titles).items() if count > 1)
    if duplicate_h1:
        errors.append({"code": "duplicate_h1", "titles": duplicate_h1})

    source_index = next(
        (
            index
            for index in range(len(top) - 1, -1, -1)
            if local_name(top[index].tag) == "h1" and SOURCE_RE.search(text_of(top[index]))
        ),
        -1,
    )
    if args.role == "core":
        if source_index < 0:
            errors.append({"code": "missing_official_sources_section"})
        elif source_index != max((i for i, node in enumerate(top) if local_name(node.tag) == "h1"), default=-1):
            errors.append({"code": "official_sources_not_final_h1"})

    reference_urls = [
        url
        for element in top[source_index + 1 :] if source_index >= 0
        for unit in reference_units(element)
        for url in urls_in(unit)
    ]
    duplicate_urls = sorted(url for url, count in Counter(reference_urls).items() if count > 1)
    if duplicate_urls:
        warnings.append({"code": "duplicate_official_url", "urls": duplicate_urls})

    dense_sections: list[dict[str, object]] = []
    h1_indexes = [i for i, node in enumerate(top) if local_name(node.tag) == "h1"]
    for position, start in enumerate(h1_indexes):
        end = h1_indexes[position + 1] if position + 1 < len(h1_indexes) else len(top)
        blocks = top[start:end]
        chars = sum(len(text_of(block)) for block in blocks)
        if chars > args.max_section_chars or len(blocks) > args.max_section_blocks:
            dense_sections.append({"heading": text_of(top[start]), "characters": chars, "blocks": len(blocks)})
    if dense_sections:
        warnings.append({"code": "dense_h1_section", "sections": dense_sections})

    readability_metrics, readability_warnings = readability_audit(top, args)
    warnings.extend(readability_warnings)
    tag_counts = Counter(local_name(node.tag) for node in root.iter())
    visual_count = sum(tag_counts[tag] for tag in VISUAL_TAGS)
    links_count = tag_counts["a"]
    if args.require_visual and visual_count == 0:
        errors.append({"code": "missing_visual"})
    if args.role == "core" and links_count == 0:
        errors.append({"code": "missing_links"})

    completeness_signals = {
        "boundary_or_exception": bool(BOUNDARY_RE.search(full_text)),
        "pitfall_or_diagnostics": bool(PITFALL_RE.search(full_text)),
        "engineering_impact": bool(ENGINEERING_RE.search(full_text)),
        "official_sources": source_index >= 0,
        "visual": visual_count > 0,
    }
    if args.require_engineering and not completeness_signals["engineering_impact"]:
        errors.append({"code": "missing_engineering_impact_signal"})
    warnings.extend(
        {"code": "missing_completeness_signal", "signal": signal}
        for signal, present in completeness_signals.items()
        if not present
    )
    return {
        "errors": errors,
        "warnings": warnings,
        "headings": headings,
        "h1_titles": h1_titles,
        "reference_urls": reference_urls,
        "tag_counts": tag_counts,
        "links_count": links_count,
        "readability_metrics": readability_metrics,
        "completeness_signals": completeness_signals,
    }


def audit_key_sections(top: list[ET.Element], args: argparse.Namespace) -> dict[str, object]:
    records: list[dict[str, object]] = []
    errors: list[dict[str, object]] = []
    for pattern in args.key_section:
        located = sections_for_heading(top, pattern)
        if not located:
            errors.append({"code": "missing_key_section", "pattern": pattern})
            continue
        if len(located) > 1:
            errors.append({"code": "ambiguous_key_section", "pattern": pattern, "headings": [text_of(item[0]) for item in located]})
            continue
        heading, blocks = located[0]
        record = section_metrics(pattern, heading, blocks)
        records.append(record)
        if record["effective_characters"] < args.min_key_section_chars:
            errors.append({"code": "key_section_too_shallow", **record, "minimum_characters": args.min_key_section_chars, "note": "字符数仅是浅层启发式；仍需由Skill内部复审完整流程和因果解释。"})
        if record["visuals"] == 0:
            errors.append({"code": "key_section_missing_visual", **record})
    return {"records": records, "errors": errors}


def audit_concept_plan(root: ET.Element, top: list[ET.Element], args: argparse.Namespace) -> dict[str, object]:
    errors: list[dict[str, object]] = []
    warnings: list[dict[str, object]] = []
    info: list[dict[str, object]] = []
    records: list[dict[str, object]] = []
    plan: object = None
    plan_is_v3 = False
    if args.role == "core" and not args.concept_plan:
        errors.append({"code": "missing_concept_plan"})
    if not args.concept_plan:
        return {"errors": errors, "warnings": warnings, "info": info, "records": records, "plan": plan, "plan_is_v3": plan_is_v3}

    plan = load_control_json(args.concept_plan)
    plan_is_v3 = isinstance(plan, dict) and bool(re.match(r"^concept\.inventory/3\.[0-9]+$", str(plan.get("schema_version", ""))))
    if plan_is_v3:
        control = validate_control_artifact("concept-inventory", plan, load_control_json(CONTROL_SCHEMAS["concept-inventory"]))
        errors.extend({**entry, "source": "concept_inventory"} for entry in control["errors"])
        warnings.extend({**entry, "source": "concept_inventory"} for entry in control["warnings"])
        if isinstance(plan, dict) and plan.get("document_role") != args.role:
            errors.append({"code": "document_role_mismatch", "plan_role": plan.get("document_role"), "cli_role": args.role})
    elif not isinstance(plan, dict) or plan.get("version") != 2:
        errors.append({"code": "invalid_concept_plan_version", "expected": [2, "concept.inventory/3.x"]})

    concepts = plan.get("concepts") if isinstance(plan, dict) else None
    if not isinstance(concepts, list) or (args.role == "core" and not concepts):
        errors.append({"code": "invalid_concept_plan", "reason": "core文档的concepts必须为非空数组"})
        concepts = []
    names = [entry.get("name") for entry in concepts if isinstance(entry, dict)]
    duplicate_names = sorted(name for name, count in Counter(names).items() if name and count > 1)
    if duplicate_names:
        errors.append({"code": "duplicate_concept_name", "names": duplicate_names})

    all_visual_indexes = visual_indexes(top)
    for index, concept in enumerate(concepts):
        if not isinstance(concept, dict):
            errors.append({"code": "invalid_concept_entry", "index": index})
            continue
        name = concept.get("name")
        pattern = concept.get("heading_pattern")
        weight = concept.get("weight")
        reason = concept.get("weight_reason") if plan_is_v3 else concept.get("reason")
        explanation_goal = concept.get("explanation_goal")
        facets = concept.get("facets")
        visual_required = concept.get("visual_required")
        visual_reason = concept.get("visual_reason")
        if not isinstance(name, str) or not name.strip():
            errors.append({"code": "invalid_concept_name", "index": index})
            continue
        if plan_is_v3 and concept.get("included") is False:
            info.append({"code": "excluded_concept_not_audited_in_body", "concept": name})
            continue
        if not isinstance(pattern, str) or not pattern.strip():
            errors.append({"code": "missing_concept_heading_pattern", "concept": name})
            continue
        if not isinstance(weight, int) or isinstance(weight, bool) or weight not in VALID_WEIGHTS:
            errors.append({"code": "invalid_concept_weight", "concept": name, "weight": weight})
            continue
        if not isinstance(reason, str) or not reason.strip():
            errors.append({"code": "missing_concept_weight_reason", "concept": name})
        if plan_is_v3 and not str(concept.get("cognitive_responsibility", "")).strip():
            errors.append({"code": "missing_cognitive_responsibility", "concept": name})
        if not isinstance(explanation_goal, str) or not explanation_goal.strip():
            errors.append({"code": "missing_explanation_goal", "concept": name})

        if not isinstance(facets, list) or not facets:
            errors.append({"code": "missing_adaptive_facets", "concept": name})
            facets = []
        facet_names: list[str] = []
        source_ids = {source.get("source_id") for source in concept.get("derived_from", []) if isinstance(source, dict)}
        for facet_index, facet in enumerate(facets):
            if not isinstance(facet, dict):
                errors.append({"code": "invalid_adaptive_facet", "concept": name, "facet_index": facet_index})
                continue
            facet_name = facet.get("name")
            evidence = facet.get("evidence")
            if not isinstance(facet_name, str) or not facet_name.strip():
                errors.append({"code": "missing_adaptive_facet_name", "concept": name, "facet_index": facet_index})
            else:
                facet_names.append(facet_name.strip())
            if plan_is_v3:
                matches = locator_matches(root, top, evidence)
                if not matches:
                    errors.append({"code": "facet_evidence_not_found", "concept": name, "facet": facet_name, "locator": evidence})
                elif len(matches) > 1:
                    errors.append({"code": "facet_evidence_not_unique", "concept": name, "facet": facet_name, "locator": evidence, "matches": matches})
                unknown_sources = [ref for ref in facet.get("source_refs", []) if ref not in source_ids]
                if unknown_sources:
                    errors.append({"code": "facet_unknown_source_ref", "concept": name, "facet": facet_name, "source_refs": unknown_sources})
            elif not isinstance(evidence, str) or not evidence.strip():
                errors.append({"code": "missing_adaptive_facet_evidence", "concept": name, "facet": facet_name})
        duplicate_facets = sorted(facet for facet, count in Counter(facet_names).items() if count > 1)
        if duplicate_facets:
            errors.append({"code": "duplicate_adaptive_facet", "concept": name, "facets": duplicate_facets})

        if not isinstance(visual_required, bool):
            errors.append({"code": "invalid_visual_required", "concept": name})
            visual_required = weight >= 4
        if not isinstance(visual_reason, str) or not visual_reason.strip():
            errors.append({"code": "missing_visual_reason", "concept": name})
        if weight >= 4 and not visual_required:
            errors.append({"code": "high_weight_concept_visual_not_required", "concept": name})
            visual_required = True

        target_min_chars = concept.get("target_min_chars")
        target_max_chars = concept.get("target_max_chars")
        if target_min_chars is not None and (not isinstance(target_min_chars, int) or isinstance(target_min_chars, bool) or target_min_chars < 1):
            errors.append({"code": "invalid_target_min_chars", "concept": name})
            target_min_chars = None
        if target_max_chars is not None and (not isinstance(target_max_chars, int) or isinstance(target_max_chars, bool) or target_max_chars < 1):
            errors.append({"code": "invalid_target_max_chars", "concept": name})
            target_max_chars = None
        if isinstance(target_min_chars, int) and isinstance(target_max_chars, int) and target_min_chars > target_max_chars:
            errors.append({"code": "invalid_target_char_range", "concept": name})
        try:
            located = sections_for_heading(top, pattern)
            span = locate_heading_span(top, pattern)
        except re.error as error:
            errors.append({"code": "invalid_concept_heading_regex", "concept": name, "error": str(error)})
            continue
        if not located:
            errors.append({"code": "missing_concept_section", "concept": name, "pattern": pattern})
            continue
        if len(located) > 1:
            errors.append({"code": "ambiguous_concept_section", "concept": name, "pattern": pattern, "headings": [text_of(entry[0]) for entry in located]})
            continue

        heading, blocks = located[0]
        nearby_visuals: list[int] = []
        if span:
            start, end = span
            nearby_visuals = [position for position in all_visual_indexes if max(0, start - 1) <= position < end]
        record = {
            "name": name,
            "weight": weight,
            "explanation_goal": explanation_goal,
            "adaptive_facets": facet_names,
            "target_min_characters": target_min_chars,
            "target_max_characters": target_max_chars,
            "visual_required": visual_required,
            "nearby_visual_block_indexes": nearby_visuals,
            **section_metrics(pattern, heading, blocks),
        }
        records.append(record)
        if isinstance(target_min_chars, int) and record["effective_characters"] < target_min_chars:
            warnings.append({"code": "concept_below_target_chars", "concept": name, **record})
        if isinstance(target_max_chars, int) and record["effective_characters"] > target_max_chars:
            warnings.append({"code": "concept_above_target_chars", "concept": name, **record})
        if visual_required and not nearby_visuals:
            errors.append({"code": "concept_missing_required_visual", "concept": name, **record})
        if visual_required and nearby_visuals and span:
            _, end = span
            visual_position = nearby_visuals[0]
            prose_after = " ".join(text_of(block) for block in top[visual_position + 1 : end])
            if len(re.sub(r"\s+", "", prose_after)) < 40 or not WALKTHROUGH_RE.search(prose_after):
                errors.append({"code": "visual_missing_walkthrough", "concept": name, "visual_block_index": visual_position, "expected": "图后至少一个明确逐阶段/节点走读段落"})
    return {"errors": errors, "warnings": warnings, "info": info, "records": records, "plan": plan, "plan_is_v3": plan_is_v3}


def audit_source_coverage(plan: object, plan_is_v3: bool, args: argparse.Namespace) -> dict[str, object]:
    errors: list[dict[str, object]] = []
    warnings: list[dict[str, object]] = []
    summary: dict[str, object] | None = None
    if args.source_coverage:
        coverage = load_control_json(args.source_coverage)
        control = validate_control_artifact("source-coverage", coverage, load_control_json(CONTROL_SCHEMAS["source-coverage"]))
        errors.extend({**entry, "source": "source_coverage"} for entry in control["errors"])
        warnings.extend({**entry, "source": "source_coverage"} for entry in control["warnings"])
        summary = {
            "file": str(args.source_coverage.resolve()),
            "entries": len(coverage.get("coverage", [])) if isinstance(coverage, dict) else 0,
            "completeness_claim": coverage.get("completeness_claim") if isinstance(coverage, dict) else None,
        }
        if plan_is_v3 and isinstance(plan, dict) and isinstance(coverage, dict):
            concept_names = {entry.get("name") for entry in plan.get("concepts", []) if isinstance(entry, dict) and entry.get("included")}
            coverage_names = {name for entry in coverage.get("coverage", []) if isinstance(entry, dict) for name in entry.get("concept_refs", [])}
            missing_coverage = sorted(name for name in concept_names if name not in coverage_names)
            if missing_coverage:
                errors.append({"code": "concept_missing_source_coverage", "concepts": missing_coverage})
    elif plan_is_v3 and args.role == "core":
        errors.append({"code": "missing_source_coverage"})
    return {"errors": errors, "warnings": warnings, "summary": summary}


def audit_changes(root: ET.Element, args: argparse.Namespace) -> dict[str, object]:
    errors: list[dict[str, object]] = []
    warnings: list[dict[str, object]] = []
    info: list[dict[str, object]] = []
    change_audit: dict[str, object] | None = None
    manifest: object = None
    if args.change_manifest:
        manifest = load_control_json(args.change_manifest)
        control = validate_control_artifact("change-manifest", manifest, load_control_json(CONTROL_SCHEMAS["change-manifest"]))
        errors.extend({**entry, "source": "change_manifest"} for entry in control["errors"])
        warnings.extend({**entry, "source": "change_manifest"} for entry in control["warnings"])
    if args.before:
        before_root = parse_fragment(args.before)
        change_audit, change_errors, change_warnings, change_info = compare_documents(before_root, root, manifest)
        errors.extend(change_errors)
        warnings.extend(change_warnings)
        info.extend(change_info)
    elif args.change_manifest:
        errors.append({"code": "change_manifest_requires_before"})
    return {"errors": errors, "warnings": warnings, "info": info, "change_audit": change_audit}


SEMANTIC_REVIEW_REQUIRED = [
    "确认主题范围内没有缺失的核心概念",
    "逐概念确认讲解目标和自适应必讲要点已经真正落实",
    "确认正文没有悬空术语、悬空结论、未说明关系、断裂因果或未解读例子",
    "确认新增内容已归入正确父章节而非仅删除补充标题",
    "确认可视化具有认知价值、与正文术语一致并完成关系走读",
    "确认关键结论由适用版本的一手来源支持",
    "确认概念计划来自完整知识地图而不是现有文档的有限目录",
    "确认没有把所有概念机械套入同一模板，也没有重复或空话凑篇幅",
    "确认权重4–5及流程、状态或关系复杂概念具有专属图和完整走读",
    "确认高权重概念的解释深度没有被低权重细节倒挂",
    "确认source coverage中的适用章节没有被错误排除或遗漏",
    "确认自动定位到的facet证据真正支持对应讲解责任，而非仅文字相似",
    "确认重复文本警告不是必要术语复用，并处理真正的跨概念重复",
    "确认长句预警对应的句子确实承担多个独立判断；按语义拆分后仍保留因果、条件、转折和指代",
    "确认表格只用于重复字段的精确比较、映射或诊断路径；案例、机制和连续推理没有被压进长单元格或表格墙",
    "确认重要术语在首次出现附近完成定义；注释形式与复杂度匹配，且没有用Callout或文末术语表替代机制正文",
]


def audit(args: argparse.Namespace) -> dict[str, object]:
    root = parse_fragment(args.xml_file)
    top = direct_elements(root)
    shell = audit_document_shell(root, top, text_of(root), args)
    key_sections = audit_key_sections(top, args)
    concepts = audit_concept_plan(root, top, args)
    coverage = audit_source_coverage(concepts["plan"], bool(concepts["plan_is_v3"]), args)
    duplicate_matches = duplicate_text_matches(top, args.duplicate_threshold)
    changes = audit_changes(root, args)

    errors = [*shell["errors"], *key_sections["errors"], *concepts["errors"], *coverage["errors"], *changes["errors"]]
    warnings = [*shell["warnings"], *concepts["warnings"], *coverage["warnings"], *changes["warnings"]]
    if duplicate_matches:
        warnings.append({"code": "duplicate_text", "matches": duplicate_matches, "threshold": args.duplicate_threshold})
    info = [*concepts["info"], *changes["info"]]
    headings = shell["headings"]
    tag_counts = shell["tag_counts"]
    return {
        "file": str(args.xml_file.resolve()),
        "role": args.role,
        "passed": not errors,
        "errors": errors,
        "warnings": warnings,
        "info": info,
        "metrics": {
            "h1": len(shell["h1_titles"]),
            "h2": sum(1 for level, _ in headings if level == 2),
            "visuals": {tag: tag_counts[tag] for tag in sorted(VISUAL_TAGS)},
            "code_blocks": tag_counts["pre"],
            "links": shell["links_count"],
            "official_reference_units": len(shell["reference_urls"]),
            "key_sections": key_sections["records"],
            "concept_sections": concepts["records"],
            "source_coverage": coverage["summary"],
            "duplicate_text_matches": len(duplicate_matches),
            "readability": shell["readability_metrics"],
        },
        "change_audit": changes["change_audit"],
        "completeness_signals": shell["completeness_signals"],
        "internal_semantic_review_required": SEMANTIC_REVIEW_REQUIRED,
    }


def positive_int_argument(value: str) -> int:
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return parsed


def ratio_argument(value: str) -> float:
    parsed = float(value)
    if not 0.0 <= parsed <= 1.0:
        raise argparse.ArgumentTypeError("must be between 0 and 1")
    return parsed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xml_file", type=Path, help="UTF-8 DocxXML file or fragment")
    parser.add_argument("--role", choices=("core", "index", "root"), default="core")
    parser.add_argument("--require-visual", action="store_true")
    parser.add_argument("--require-engineering", action="store_true")
    parser.add_argument(
        "--key-section",
        action="append",
        default=[],
        metavar="REGEX",
        help="兼容性单章节检查；可重复。完整学习文档应优先使用--concept-plan。",
    )
    parser.add_argument("--min-key-section-chars", type=int, default=500)
    parser.add_argument(
        "--concept-plan",
        type=Path,
        help="UTF-8 JSON概念计划v2或concept.inventory/3.x；新版本增加来源、角色、证据定位和共享视觉控制。",
    )
    parser.add_argument(
        "--source-coverage",
        type=Path,
        help="UTF-8 source.coverage/1.x JSON；适用的unmapped来源会阻断完备性。",
    )
    parser.add_argument(
        "--before",
        type=Path,
        help="更新前带块ID的UTF-8 DocxXML，用于块、资源、链接和移动差异审计。",
    )
    parser.add_argument(
        "--change-manifest",
        type=Path,
        help="可选change.manifest/1.x JSON；声明计划删除、移动、替换、拆分、合并、重建或标题变更。",
    )
    parser.add_argument(
        "--duplicate-threshold",
        type=float,
        default=0.92,
        help="重复正文相似度阈值，默认0.92。",
    )
    parser.add_argument("--max-section-chars", type=int, default=4500)
    parser.add_argument("--max-section-blocks", type=int, default=35)
    parser.add_argument(
        "--max-sentence-chars",
        type=positive_int_argument,
        default=90,
        help="长句可读性预警阈值，默认90个非空白字符；只产生warning。",
    )
    parser.add_argument(
        "--max-table-cell-chars",
        type=positive_int_argument,
        default=80,
        help="表格单元格长度预警阈值，默认80个非空白字符；只产生warning。",
    )
    parser.add_argument(
        "--max-table-cell-sentences",
        type=positive_int_argument,
        default=2,
        help="单元格句子数量预警阈值，默认2句；只产生warning。",
    )
    parser.add_argument(
        "--max-table-text-ratio",
        type=ratio_argument,
        default=0.35,
        help="表格文本占正文与表格文本总量的复审阈值，默认0.35；只产生warning。",
    )
    parser.add_argument(
        "--min-tables-for-density",
        type=positive_int_argument,
        default=3,
        help="启用表格文本占比预警所需的最少表格数，默认3。",
    )
    parser.add_argument("--json", action="store_true", dest="json_output")
    return parser


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = build_parser().parse_args()
    try:
        result = audit(args)
    except (OSError, UnicodeError, ValueError, ET.ParseError, json.JSONDecodeError) as error:
        print(json.dumps({"passed": False, "fatal": str(error)}, ensure_ascii=False, indent=2))
        return 2

    if args.json_output:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print("PASS" if result["passed"] else "FAIL")
        for issue in result["errors"]:
            print(f"ERROR {issue['code']}: {issue}")
        for issue in result["warnings"]:
            print(f"WARN  {issue['code']}: {issue}")
        for issue in result["info"]:
            print(f"INFO  {issue['code']}: {issue}")
        print("语义完备性仍需由Skill执行内部复审；结构脚本通过不等于知识完备。")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
