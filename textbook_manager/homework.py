from __future__ import annotations

import re

from .models import SectionNode
from .utils import normalize_space


class HomeworkMatcher:
    CHAPTER_RE = re.compile(r"(?:глава|chapter)\s*(\d+)", re.IGNORECASE)
    PARAGRAPH_RE = re.compile(r"(?:§|параграф|paragraph)\s*(\d+)", re.IGNORECASE)
    POINT_RE = re.compile(r"(?:пункт|раздел|section)\s*(\d+(?:\.\d+)*)", re.IGNORECASE)
    PAGE_RE = re.compile(r"(?:стр\.?|page)\s*(\d+)", re.IGNORECASE)

    @classmethod
    def match(cls, homework_text: str, sections: list[SectionNode]) -> set[str]:
        text = normalize_space(homework_text).lower()
        if not text:
            return set()

        chapter_refs = set(cls.CHAPTER_RE.findall(text))
        paragraph_refs = set(cls.PARAGRAPH_RE.findall(text))
        point_refs = set(cls.POINT_RE.findall(text))
        page_refs = set(cls.PAGE_RE.findall(text))
        wants_tasks = any(key in text for key in ("задач", "упражнен", "exercise", "problem"))
        wants_questions = any(key in text for key in ("вопрос", "question"))
        wants_tests = any(key in text for key in ("тест", "quiz", "test"))

        matched: set[str] = set()
        for section in sections:
            title = section.title.lower()
            numbers = set(re.findall(r"\d+(?:\.\d+)?", title))
            if len(title) >= 6 and title in text:
                matched.add(section.id)
                continue
            if chapter_refs and "глава" in title and chapter_refs.intersection(numbers):
                matched.add(section.id)
                continue
            if paragraph_refs and ("§" in section.title or "параграф" in title):
                if paragraph_refs.intersection(numbers):
                    matched.add(section.id)
                    continue
            if point_refs and point_refs.intersection(numbers):
                matched.add(section.id)
                continue
            if page_refs and str(section.page + 1) in page_refs:
                matched.add(section.id)
                continue
            if wants_tasks and section.kind == "tasks":
                matched.add(section.id)
            if wants_questions and section.kind == "questions":
                matched.add(section.id)
            if wants_tests and section.kind == "test":
                matched.add(section.id)
        return matched
