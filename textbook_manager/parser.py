from __future__ import annotations

from typing import Optional
import re

from .constants import SECTION_TASK_KINDS
from .models import SectionNode
from .pdf_backend import fitz
from .utils import build_section_id, infer_kind, normalize_space


class PDFStructureParser:
    TASK_PATTERNS = (
        (re.compile(r"\b(вопросы|questions?)\b", re.IGNORECASE), "questions"),
        (re.compile(r"\b(задачи|упражнения|exercise|problem)\b", re.IGNORECASE), "tasks"),
        (re.compile(r"\b(тесты|тест|quiz|test)\b", re.IGNORECASE), "test"),
    )

    @classmethod
    def parse(cls, doc: fitz.Document) -> list[SectionNode]:
        sections = cls._from_toc(doc)
        if not sections:
            sections = cls._from_headings(doc)
        sections = cls._append_task_nodes(doc, sections)
        if not sections:
            sections = cls._pages_as_sections(doc)
        return sections

    @classmethod
    def _from_toc(cls, doc: fitz.Document) -> list[SectionNode]:
        toc = doc.get_toc(simple=True)
        if not toc:
            return []
        sections: list[SectionNode] = []
        stack: dict[int, str] = {}
        used_ids: set[str] = set()
        for level, title, page_num in toc:
            clean_title = normalize_space(str(title))
            if not clean_title:
                continue
            normalized_level = max(1, int(level))
            page = max(1, int(page_num)) - 1
            section_id = build_section_id(clean_title, page, normalized_level, used_ids)
            parent_id = stack.get(normalized_level - 1)
            sections.append(
                SectionNode(
                    id=section_id,
                    title=clean_title,
                    page=page,
                    level=normalized_level,
                    parent_id=parent_id,
                    kind=infer_kind(clean_title, normalized_level),
                )
            )
            stack[normalized_level] = section_id
            for key in list(stack):
                if key > normalized_level:
                    stack.pop(key, None)
        return sections

    @classmethod
    def _from_headings(cls, doc: fitz.Document) -> list[SectionNode]:
        sections: list[SectionNode] = []
        stack: dict[int, str] = {}
        seen: set[tuple[int, str]] = set()
        used_ids: set[str] = set()

        for page_index in range(doc.page_count):
            page = doc.load_page(page_index)
            raw_lines = page.get_text("text").splitlines()
            page_headings = 0
            for raw in raw_lines:
                line = normalize_space(raw)
                if not cls._looks_like_heading(line):
                    continue
                key = (page_index, line.lower())
                if key in seen:
                    continue
                seen.add(key)
                level = cls._guess_heading_level(line)
                section_id = build_section_id(line, page_index, level, used_ids)
                parent_id = stack.get(level - 1)
                sections.append(
                    SectionNode(
                        id=section_id,
                        title=line,
                        page=page_index,
                        level=level,
                        parent_id=parent_id,
                        kind=infer_kind(line, level),
                    )
                )
                stack[level] = section_id
                for key_level in list(stack):
                    if key_level > level:
                        stack.pop(key_level, None)
                page_headings += 1
                if page_headings >= 12:
                    break
        return sections

    @classmethod
    def _looks_like_heading(cls, line: str) -> bool:
        if len(line) < 4 or len(line) > 120:
            return False
        lower = line.lower()
        if re.match(r"^(глава|chapter)\s+\d+", lower):
            return True
        if re.match(r"^§\s*\d+", line):
            return True
        if re.match(r"^\d+(\.\d+){0,3}\s+\S+", line):
            return True
        if lower.startswith("раздел ") or lower.startswith("параграф "):
            return True
        if line.endswith("?"):
            return False
        words = line.split()
        if not words:
            return False
        short_caps = sum(1 for w in words[:5] if w[:1].isupper())
        return short_caps >= min(3, len(words))

    @classmethod
    def _guess_heading_level(cls, line: str) -> int:
        lower = line.lower()
        if re.match(r"^(глава|chapter)\s+\d+", lower):
            return 1
        if re.match(r"^§\s*\d+", line) or lower.startswith("параграф "):
            return 2
        numeric = re.match(r"^(\d+(?:\.\d+){0,3})\s+", line)
        if numeric:
            depth = numeric.group(1).count(".")
            return min(4, 2 + depth)
        if lower.startswith("раздел "):
            return 2
        return 3

    @classmethod
    def _append_task_nodes(
        cls,
        doc: fitz.Document,
        sections: list[SectionNode],
    ) -> list[SectionNode]:
        result = list(sections)
        existing_keys = {(node.page, node.title.lower()) for node in result}
        used_ids = {node.id for node in result}

        for page_index in range(doc.page_count):
            page = doc.load_page(page_index)
            lines = [normalize_space(line) for line in page.get_text("text").splitlines()]
            for line in lines:
                if len(line) < 4 or len(line) > 140:
                    continue
                kind = cls._detect_task_kind(line)
                if not kind:
                    continue
                key = (page_index, line.lower())
                if key in existing_keys:
                    continue
                existing_keys.add(key)
                parent = cls._closest_parent(result, page_index)
                level = 1 if parent is None else parent.level + 1
                section_id = build_section_id(line, page_index, level, used_ids, prefix="task")
                result.append(
                    SectionNode(
                        id=section_id,
                        title=line,
                        page=page_index,
                        level=level,
                        parent_id=parent.id if parent else None,
                        kind=kind,
                    )
                )
        return result

    @classmethod
    def _detect_task_kind(cls, line: str) -> Optional[str]:
        for pattern, kind in cls.TASK_PATTERNS:
            if pattern.search(line):
                return kind
        return None

    @classmethod
    def _closest_parent(
        cls,
        sections: list[SectionNode],
        page: int,
    ) -> Optional[SectionNode]:
        candidates = [
            node
            for node in sections
            if node.page <= page and node.kind not in SECTION_TASK_KINDS
        ]
        if not candidates:
            return None
        return max(candidates, key=lambda node: (node.page, node.level))

    @classmethod
    def _pages_as_sections(cls, doc: fitz.Document) -> list[SectionNode]:
        used_ids: set[str] = set()
        nodes: list[SectionNode] = []
        for page in range(doc.page_count):
            title = f"Страница {page + 1}"
            nodes.append(
                SectionNode(
                    id=build_section_id(title, page, 1, used_ids, prefix="page"),
                    title=title,
                    page=page,
                    level=1,
                    parent_id=None,
                    kind="section",
                )
            )
        return nodes
