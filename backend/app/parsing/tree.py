"""Blocks -> hierarchical semantic tree.

A node's text holds only its own content (never its children's), so a value always belongs to exactly
one heading chain. Summaries are produced here, at index time, and reused by every later retrieval.
"""
import re

from app.core.db import new_id

from .parser import Parsed
from .text import QUANTITY, entities, sentences

NODE_TYPES = [
    ("limits", r"limit|effluent|outfall|emission"),
    ("enforcement", r"violation|penalt|order|enforcement|suspension|revocation|exceedance|findings|corrective|inspection"),
    ("modification", r"modif|amend|proposed|expansion|capacity|product change|clinker"),
    ("compliance", r"compliance|schedule|certification|reinstatement"),
    ("conditions", r"condition|monitoring|reporting|requirement|recordkeeping|general provision"),
    ("operations", r"operations|process unit|production|kiln|reactor"),
    ("authorization", r"authoriz|approval"),
    ("facility", r"facility|overview|applicant|site|parties|background|project|summary|introduction"),
    ("attachment", r"attachment|appendix|annex|exhibit"),
]


def classify(heading: str, parent_type: str | None) -> str:
    for t, rx in NODE_TYPES:
        if re.search(rx, heading, re.I):
            return t
    return parent_type if parent_type and parent_type != "document" else "section"


def summarize(heading: str, text: str) -> str:
    """Extractive: lead sentence plus the sentence densest in quantities. No generated claims."""
    ss = sentences(text.replace("\n", " "))
    if not ss:
        return heading
    best = max(ss, key=lambda s: len(QUANTITY.findall(s)))
    picked = [ss[0]] + ([best] if best != ss[0] and QUANTITY.search(best) else [])
    return " ".join(picked)[:480]


def build_tree(parsed: Parsed, title: str) -> list[dict]:
    """Return nodes in preorder."""
    nodes: list[dict] = []

    def add(heading, level, parent, page):
        n = {"id": new_id(), "parent_id": parent["id"] if parent else None, "heading": heading[:500], "level": level,
             "section_path": (parent["section_path"] if parent else []) + [heading[:500]], "child_ids": [],
             "node_type": classify(heading, parent["node_type"]) if parent else "document",
             "page_start": page, "page_end": page, "segments": []}
        if parent:
            parent["child_ids"].append(n["id"])
        nodes.append(n)
        return n

    first = parsed.pages[0].number if parsed.pages else 1
    root = add(title, 0, None, first)
    stack = [root]
    for page in parsed.pages:
        for b in page.blocks:
            if b.kind == "heading":
                if b.text == title and len(nodes) == 1:
                    continue
                lvl = max(1, b.level)
                while len(stack) > 1 and stack[-1]["level"] >= lvl:
                    stack.pop()
                stack.append(add(b.text, lvl, stack[-1], page.number))
            else:
                seg = {"page": page.number, "text": b.text, "kind": b.kind, "ocr": page.ocr}
                if b.kind == "table_row":
                    seg |= {"header": b.header, "cells": b.cells}
                stack[-1]["segments"].append(seg)
            for n in stack:
                n["page_end"] = page.number
    for i, n in enumerate(nodes):
        n["position"] = i
        n["text"] = "\n".join(s["text"] for s in n["segments"])
        prose = "\n".join(s["text"] for s in n["segments"] if s["kind"] == "text")
        n["summary"] = summarize(n["heading"], prose or n["text"])
        n["entities"] = entities(n["heading"] + "\n" + n["text"])
    return nodes
