#!/usr/bin/env python3
"""Warning-only readability heuristics for Lark DocxXML fragments."""

from __future__ import annotations

import argparse
import re
import xml.etree.ElementTree as ET


HEADING_RE = re.compile(r"h([1-6])$")
SENTENCE_BOUNDARY_RE = re.compile(r"(?<=[。！？!?])")
RESOURCE_TAGS = {"whiteboard", "table", "img", "image", "diagram", "pre"}


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def text_of(element: ET.Element) -> str:
    return "".join(element.itertext()).strip()


def compact_length(value: str) -> int:
    return len(re.sub(r"\s+", "", value))


def sentence_units(value: str) -> list[str]:
    normalized = re.sub(r"\s+", " ", value).strip()
    if not normalized:
        return []
    return [part.strip() for part in SENTENCE_BOUNDARY_RE.split(normalized) if part.strip()]


def excerpt(value: str, limit: int = 120) -> str:
    normalized = re.sub(r"\s+", " ", value).strip()
    return normalized if len(normalized) <= limit else normalized[: limit - 1] + "…"


def heading_contexts(top: list[ET.Element]) -> list[str]:
    current = "<root>"
    contexts: list[str] = []
    for element in top:
        if HEADING_RE.match(local_name(element.tag)):
            current = text_of(element) or current
        contexts.append(current)
    return contexts


def audit_sentence_readability(
    top: list[ET.Element],
    args: argparse.Namespace,
) -> tuple[dict[str, int], list[dict[str, object]]]:
    max_sentence_chars = getattr(args, "max_sentence_chars", 90)
    contexts = heading_contexts(top)
    paragraph_count = 0
    sentence_count = 0
    prose_characters = 0
    long_sentences: list[dict[str, object]] = []

    for block_index, block in enumerate(top):
        tag = local_name(block.tag)
        if tag in RESOURCE_TAGS or HEADING_RE.match(tag):
            continue
        paragraphs = [block] if tag == "p" else [node for node in block.iter() if local_name(node.tag) == "p"]
        for paragraph in paragraphs:
            value = text_of(paragraph)
            if not value:
                continue
            paragraph_count += 1
            prose_characters += compact_length(value)
            for sentence in sentence_units(value):
                sentence_count += 1
                characters = compact_length(sentence)
                if characters > max_sentence_chars:
                    long_sentences.append(
                        {
                            "block_index": block_index,
                            "heading": contexts[block_index],
                            "characters": characters,
                            "excerpt": excerpt(sentence),
                        }
                    )

    warnings: list[dict[str, object]] = []
    if long_sentences:
        warnings.append(
            {
                "code": "long_sentence_readability",
                "threshold_characters": max_sentence_chars,
                "count": len(long_sentences),
                "samples": long_sentences[:20],
                "note": "按语义关系复审，不要为消除预警机械插入句号或删除细节。",
            }
        )
    return {
        "paragraphs": paragraph_count,
        "sentences": sentence_count,
        "long_sentences": len(long_sentences),
        "prose_characters": prose_characters,
    }, warnings


def audit_table_density(
    top: list[ET.Element],
    args: argparse.Namespace,
    prose_characters: int,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    max_table_cell_chars = getattr(args, "max_table_cell_chars", 80)
    max_table_cell_sentences = getattr(args, "max_table_cell_sentences", 2)
    max_table_text_ratio = getattr(args, "max_table_text_ratio", 0.35)
    min_tables_for_density = getattr(args, "min_tables_for_density", 3)
    contexts = heading_contexts(top)
    tables = [(index, block) for index, block in enumerate(top) if local_name(block.tag) == "table"]
    table_characters = sum(compact_length(text_of(table)) for _, table in tables)
    dense_cells: list[dict[str, object]] = []
    table_cell_count = 0

    for block_index, table in tables:
        rows = [node for node in table.iter() if local_name(node.tag) == "tr"]
        for row_index, row in enumerate(rows):
            cells = [node for node in list(row) if local_name(node.tag) in {"th", "td"}]
            for cell_index, cell in enumerate(cells):
                value = text_of(cell)
                if not value:
                    continue
                table_cell_count += 1
                characters = compact_length(value)
                sentences = len(sentence_units(value))
                if characters > max_table_cell_chars or sentences > max_table_cell_sentences:
                    dense_cells.append(
                        {
                            "block_index": block_index,
                            "heading": contexts[block_index],
                            "row": row_index + 1,
                            "cell": cell_index + 1,
                            "characters": characters,
                            "sentences": sentences,
                            "excerpt": excerpt(value),
                        }
                    )

    consecutive_tables: list[dict[str, object]] = []
    run_indexes: list[int] = []
    for index, block in enumerate(top):
        if local_name(block.tag) == "table":
            run_indexes.append(index)
            continue
        if len(run_indexes) >= 2:
            consecutive_tables.append(
                {
                    "heading": contexts[run_indexes[0]],
                    "block_indexes": run_indexes.copy(),
                    "count": len(run_indexes),
                }
            )
        run_indexes = []
    if len(run_indexes) >= 2:
        consecutive_tables.append(
            {
                "heading": contexts[run_indexes[0]],
                "block_indexes": run_indexes.copy(),
                "count": len(run_indexes),
            }
        )

    total_readable_characters = prose_characters + table_characters
    table_text_ratio = table_characters / total_readable_characters if total_readable_characters else 0.0
    warnings: list[dict[str, object]] = []
    if dense_cells:
        warnings.append(
            {
                "code": "dense_table_cells",
                "max_cell_characters": max_table_cell_chars,
                "max_cell_sentences": max_table_cell_sentences,
                "count": len(dense_cells),
                "samples": dense_cells[:20],
                "note": "连续推理、完整案例或多段说明应改为正文；精确比较可保留表格。",
            }
        )
    if len(tables) >= min_tables_for_density and table_text_ratio > max_table_text_ratio:
        warnings.append(
            {
                "code": "table_heavy_document",
                "tables": len(tables),
                "table_text_ratio": round(table_text_ratio, 4),
                "threshold": max_table_text_ratio,
                "note": "该比例只触发复审；比较型主题可以保留高表格占比，但案例和机制推理不应被压进表格。",
            }
        )
    if consecutive_tables:
        warnings.append(
            {
                "code": "consecutive_tables",
                "runs": consecutive_tables,
                "note": "检查是否应合并、穿插解释或展开为章节，避免形成表格墙。",
            }
        )

    return {
        "tables": len(tables),
        "table_cells": table_cell_count,
        "dense_table_cells": len(dense_cells),
        "table_characters": table_characters,
        "table_text_ratio": round(table_text_ratio, 4),
        "consecutive_table_runs": len(consecutive_tables),
    }, warnings


def readability_audit(
    top: list[ET.Element],
    args: argparse.Namespace,
) -> tuple[dict[str, object], list[dict[str, object]]]:
    sentence_metrics, sentence_warnings = audit_sentence_readability(top, args)
    table_metrics, table_warnings = audit_table_density(top, args, sentence_metrics["prose_characters"])
    return {**sentence_metrics, **table_metrics}, [*sentence_warnings, *table_warnings]
