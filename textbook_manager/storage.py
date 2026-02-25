from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any
import json

from .constants import DATE_FORMAT


class ProgressStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.data: dict[str, Any] = {"books": {}}
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            self.data = {"books": {}}
            return
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                self.data = loaded
            else:
                self.data = {"books": {}}
        except (json.JSONDecodeError, OSError):
            self.data = {"books": {}}
        self.data.setdefault("books", {})

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def get_book(self, pdf_path: Path) -> dict[str, Any]:
        key = str(pdf_path.resolve())
        books = self.data.setdefault("books", {})
        book = books.setdefault(
            key,
            {
                "read_sections": [],
                "done_sections": [],
                "homework_sections": [],
                "homework_text": "",
                "last_page": 0,
                "updated_at": None,
            },
        )
        book.setdefault("read_sections", [])
        book.setdefault("done_sections", [])
        book.setdefault("homework_sections", [])
        book.setdefault("homework_text", "")
        book.setdefault("last_page", 0)
        book.setdefault("updated_at", None)
        return book

    def touch(self, book: dict[str, Any]) -> None:
        book["updated_at"] = datetime.now().strftime(DATE_FORMAT)
