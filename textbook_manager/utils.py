from __future__ import annotations

import hashlib
import re


def normalize_space(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def infer_kind(title: str, level: int) -> str:
    lower = title.lower()
    if "вопрос" in lower:
        return "questions"
    if "задач" in lower or "упражнен" in lower:
        return "tasks"
    if "тест" in lower or "quiz" in lower:
        return "test"
    if lower.startswith("глава") or lower.startswith("chapter") or level == 1:
        return "chapter"
    if lower.startswith("§") or "параграф" in lower:
        return "paragraph"
    return "section"


def build_section_id(
    title: str,
    page: int,
    level: int,
    used: set[str],
    prefix: str = "sec",
) -> str:
    digest = hashlib.sha1(f"{title}|{page}|{level}".encode("utf-8")).hexdigest()[:10]
    section_id = f"{prefix}-{page + 1}-{level}-{digest}"
    counter = 1
    while section_id in used:
        section_id = f"{prefix}-{page + 1}-{level}-{digest}-{counter}"
        counter += 1
    used.add(section_id)
    return section_id
