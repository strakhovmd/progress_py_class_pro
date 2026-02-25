from __future__ import annotations

from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any, Optional
import tkinter as tk

from .constants import SECTION_TASK_KINDS
from .homework import HomeworkMatcher
from .models import SectionNode
from .parser import PDFStructureParser
from .pdf_backend import fitz
from .storage import ProgressStore
from .utils import normalize_space


class TextbookManagerApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Менеджер учебников")
        self.geometry("1500x920")
        self.minsize(1200, 760)

        self.root_dir = Path.cwd()
        self.progress_store = ProgressStore(self.root_dir / ".study_progress.json")

        self.current_doc: Optional[fitz.Document] = None
        self.current_pdf_path: Optional[Path] = None
        self.current_page = 0
        self.zoom = 1.25

        self.sections: list[SectionNode] = []
        self.sections_by_id: dict[str, SectionNode] = {}
        self.file_items: dict[str, Path] = {}
        self.page_photo: Optional[tk.PhotoImage] = None
        self.canvas_image_id: Optional[int] = None

        self.directory_var = tk.StringVar(value=str(self.root_dir))
        self.page_var = tk.StringVar(value="Стр. 0/0")
        self.progress_var = tk.StringVar(value="Прогресс: выберите учебник")

        self._build_ui()
        self._load_directory(self.root_dir)

    def _build_ui(self) -> None:
        header = ttk.Frame(self, padding=(10, 10, 10, 6))
        header.pack(fill="x")

        ttk.Label(header, text="Рабочая директория:").pack(side="left")
        directory_entry = ttk.Entry(header, textvariable=self.directory_var)
        directory_entry.pack(side="left", fill="x", expand=True, padx=(8, 8))
        ttk.Button(header, text="Выбрать", command=self._choose_directory).pack(side="left")
        ttk.Button(header, text="Обновить", command=self._refresh_directory).pack(side="left", padx=(6, 0))

        paned = ttk.Panedwindow(self, orient=tk.HORIZONTAL)
        paned.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        left = ttk.Frame(paned, padding=8)
        center = ttk.Frame(paned, padding=8)
        right = ttk.Frame(paned, padding=8)

        paned.add(left, weight=1)
        paned.add(center, weight=3)
        paned.add(right, weight=2)

        self._build_files_panel(left)
        self._build_viewer_panel(center)
        self._build_structure_panel(right)

    def _build_files_panel(self, parent: ttk.Frame) -> None:
        ttk.Label(parent, text="Учебники PDF").pack(anchor="w")
        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True, pady=(6, 0))
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)

        self.file_tree = ttk.Treeview(frame, show="tree")
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=self.file_tree.yview)
        self.file_tree.configure(yscrollcommand=scrollbar.set)

        self.file_tree.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.file_tree.bind("<<TreeviewSelect>>", self._on_file_selected)

    def _build_viewer_panel(self, parent: ttk.Frame) -> None:
        controls = ttk.Frame(parent)
        controls.pack(fill="x")

        ttk.Button(controls, text="◀", command=self._prev_page).pack(side="left")
        ttk.Button(controls, text="▶", command=self._next_page).pack(side="left", padx=(6, 10))
        ttk.Button(controls, text="−", command=self._zoom_out).pack(side="left")
        ttk.Button(controls, text="+", command=self._zoom_in).pack(side="left", padx=(6, 10))
        ttk.Label(controls, textvariable=self.page_var).pack(side="left")

        canvas_wrap = ttk.Frame(parent)
        canvas_wrap.pack(fill="both", expand=True, pady=(8, 0))
        canvas_wrap.columnconfigure(0, weight=1)
        canvas_wrap.rowconfigure(0, weight=1)

        self.pdf_canvas = tk.Canvas(canvas_wrap, background="#d8d8d8", highlightthickness=0)
        hscroll = ttk.Scrollbar(canvas_wrap, orient="horizontal", command=self.pdf_canvas.xview)
        vscroll = ttk.Scrollbar(canvas_wrap, orient="vertical", command=self.pdf_canvas.yview)
        self.pdf_canvas.configure(xscrollcommand=hscroll.set, yscrollcommand=vscroll.set)

        self.pdf_canvas.grid(row=0, column=0, sticky="nsew")
        vscroll.grid(row=0, column=1, sticky="ns")
        hscroll.grid(row=1, column=0, sticky="ew")
        self.canvas_image_id = self.pdf_canvas.create_image(0, 0, anchor="nw")

    def _build_structure_panel(self, parent: ttk.Frame) -> None:
        ttk.Label(parent, text="Структура учебника").pack(anchor="w")

        tree_wrap = ttk.Frame(parent)
        tree_wrap.pack(fill="both", expand=True, pady=(6, 8))
        tree_wrap.columnconfigure(0, weight=1)
        tree_wrap.rowconfigure(0, weight=1)

        self.section_tree = ttk.Treeview(tree_wrap, show="tree", selectmode="extended")
        s_scroll = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.section_tree.yview)
        self.section_tree.configure(yscrollcommand=s_scroll.set)
        self.section_tree.grid(row=0, column=0, sticky="nsew")
        s_scroll.grid(row=0, column=1, sticky="ns")
        self.section_tree.bind("<<TreeviewSelect>>", self._on_section_selected)
        self.section_tree.tag_configure("homework", background="#ffe7a8")
        self.section_tree.tag_configure("read", background="#d8f3dc")
        self.section_tree.tag_configure("done", background="#cde9ff")

        homework_frame = ttk.LabelFrame(parent, text="Домашнее задание", padding=8)
        homework_frame.pack(fill="x", pady=(0, 8))
        self.homework_text = tk.Text(homework_frame, height=5, wrap="word")
        self.homework_text.pack(fill="x")

        hw_controls = ttk.Frame(homework_frame)
        hw_controls.pack(fill="x", pady=(6, 0))
        ttk.Button(hw_controls, text="Определить разделы", command=self._apply_homework).pack(side="left")
        ttk.Button(hw_controls, text="Очистить ДЗ", command=self._clear_homework).pack(side="left", padx=(6, 0))

        progress_actions = ttk.Frame(parent)
        progress_actions.pack(fill="x")
        ttk.Button(progress_actions, text="Отметить как прочитано", command=self._mark_read).pack(fill="x")
        ttk.Button(
            progress_actions,
            text="Отметить задания выполненными",
            command=self._mark_done,
        ).pack(fill="x", pady=(6, 0))
        ttk.Button(progress_actions, text="Снять отметки", command=self._clear_marks).pack(fill="x", pady=(6, 0))

        ttk.Label(
            parent,
            textvariable=self.progress_var,
            justify="left",
            wraplength=360,
        ).pack(fill="x", pady=(10, 0))

    def _choose_directory(self) -> None:
        selected = filedialog.askdirectory(initialdir=self.directory_var.get() or str(Path.cwd()))
        if selected:
            self._load_directory(Path(selected))

    def _refresh_directory(self) -> None:
        directory = Path(self.directory_var.get()).expanduser()
        if not directory.exists() or not directory.is_dir():
            messagebox.showerror("Ошибка", "Указанная директория не существует.")
            return
        self._load_directory(directory)

    def _load_directory(self, directory: Path) -> None:
        self.root_dir = directory.resolve()
        self.directory_var.set(str(self.root_dir))
        self.progress_store = ProgressStore(self.root_dir / ".study_progress.json")

        self.file_tree.delete(*self.file_tree.get_children())
        self.file_items.clear()

        root_node = self.file_tree.insert("", "end", text=str(self.root_dir), open=True)
        has_pdf = self._populate_pdf_tree(root_node, self.root_dir)
        if not has_pdf:
            self.progress_var.set("Прогресс: в директории не найдено PDF-файлов")
        self._close_document()
        self._clear_view()

    def _populate_pdf_tree(self, parent: str, directory: Path) -> bool:
        has_pdf = False
        try:
            entries = sorted(directory.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        except OSError:
            return False

        for entry in entries:
            if entry.is_dir():
                node = self.file_tree.insert(parent, "end", text=entry.name, open=False)
                child_has_pdf = self._populate_pdf_tree(node, entry)
                if not child_has_pdf:
                    self.file_tree.delete(node)
                else:
                    has_pdf = True
            elif entry.suffix.lower() == ".pdf":
                item = self.file_tree.insert(parent, "end", text=entry.name)
                self.file_items[item] = entry
                has_pdf = True
        return has_pdf

    def _on_file_selected(self, _event: tk.Event) -> None:
        selected = self.file_tree.selection()
        if not selected:
            return
        path = self.file_items.get(selected[0])
        if path is None:
            return
        if self.current_pdf_path and path.resolve() == self.current_pdf_path.resolve():
            return
        self._open_pdf(path)

    def _open_pdf(self, path: Path) -> None:
        self._close_document()
        try:
            self.current_doc = fitz.open(str(path))
        except Exception as exc:  # pragma: no cover - GUI branch
            messagebox.showerror("Ошибка открытия PDF", str(exc))
            return

        self.current_pdf_path = path.resolve()
        self.sections = PDFStructureParser.parse(self.current_doc)
        self.sections_by_id = {node.id: node for node in self.sections}
        self._render_sections_tree()

        book = self._book_state()
        if not book:
            return
        self.homework_text.delete("1.0", "end")
        self.homework_text.insert("1.0", book.get("homework_text", ""))

        max_page = max(0, self.current_doc.page_count - 1)
        self.current_page = max(0, min(int(book.get("last_page", 0)), max_page))
        self._render_current_page()
        self._apply_tree_tags()
        self._update_progress_label()

    def _close_document(self) -> None:
        if self.current_doc is not None:
            self.current_doc.close()
        self.current_doc = None
        self.current_pdf_path = None
        self.sections = []
        self.sections_by_id = {}
        self.current_page = 0

    def _clear_view(self) -> None:
        self.page_var.set("Стр. 0/0")
        self.section_tree.delete(*self.section_tree.get_children())
        self.homework_text.delete("1.0", "end")
        self.progress_var.set("Прогресс: выберите учебник")
        if self.canvas_image_id is not None:
            self.pdf_canvas.itemconfigure(self.canvas_image_id, image="")
        self.pdf_canvas.configure(scrollregion=(0, 0, 0, 0))

    def _render_sections_tree(self) -> None:
        self.section_tree.delete(*self.section_tree.get_children())
        inserted: set[str] = set()
        for section in self.sections:
            parent = section.parent_id if section.parent_id in inserted else ""
            label = f"[стр. {section.page + 1}] {section.title}"
            self.section_tree.insert(parent, "end", iid=section.id, text=label)
            inserted.add(section.id)

    def _on_section_selected(self, _event: tk.Event) -> None:
        selected = self.section_tree.selection()
        if not selected:
            return
        section = self.sections_by_id.get(selected[0])
        if section is None or self.current_doc is None:
            return
        if section.page != self.current_page:
            self.current_page = section.page
            self._persist_page()
            self._render_current_page()

    def _prev_page(self) -> None:
        if self.current_doc is None:
            return
        if self.current_page > 0:
            self.current_page -= 1
            self._persist_page()
            self._render_current_page()

    def _next_page(self) -> None:
        if self.current_doc is None:
            return
        if self.current_page < self.current_doc.page_count - 1:
            self.current_page += 1
            self._persist_page()
            self._render_current_page()

    def _zoom_in(self) -> None:
        if self.current_doc is None:
            return
        self.zoom = min(3.0, round(self.zoom + 0.1, 2))
        self._render_current_page()

    def _zoom_out(self) -> None:
        if self.current_doc is None:
            return
        self.zoom = max(0.6, round(self.zoom - 0.1, 2))
        self._render_current_page()

    def _render_current_page(self) -> None:
        if self.current_doc is None:
            self._clear_view()
            return

        page = self.current_doc.load_page(self.current_page)
        temporary_annots = []
        for section in self._homework_sections_for_page(self.current_page):
            for rect in self._search_rects_for_title(page, section.title):
                try:
                    annot = page.add_highlight_annot(rect)
                    annot.update()
                    temporary_annots.append(annot)
                except Exception:
                    continue

        matrix = fitz.Matrix(self.zoom, self.zoom)
        pix = page.get_pixmap(matrix=matrix, alpha=False)
        image_data = pix.tobytes("ppm")
        self.page_photo = tk.PhotoImage(data=image_data)

        if self.canvas_image_id is not None:
            self.pdf_canvas.itemconfigure(self.canvas_image_id, image=self.page_photo)
            self.pdf_canvas.coords(self.canvas_image_id, 0, 0)
        self.pdf_canvas.configure(scrollregion=(0, 0, pix.width, pix.height))

        for annot in temporary_annots:
            try:
                page.delete_annot(annot)
            except Exception:
                continue

        self.page_var.set(f"Стр. {self.current_page + 1}/{self.current_doc.page_count} | zoom {self.zoom:.1f}x")
        self._update_progress_label()

    def _search_rects_for_title(self, page: fitz.Page, title: str) -> list[fitz.Rect]:
        snippets = [normalize_space(title)]
        words = title.split()
        if len(words) > 5:
            snippets.append(" ".join(words[:5]))
        if len(words) > 8:
            snippets.append(" ".join(words[-5:]))

        unique: dict[tuple[float, float, float, float], fitz.Rect] = {}
        for snippet in snippets:
            if len(snippet) < 4:
                continue
            try:
                found = page.search_for(snippet)
            except Exception:
                found = []
            for rect in found:
                key = (
                    round(rect.x0, 1),
                    round(rect.y0, 1),
                    round(rect.x1, 1),
                    round(rect.y1, 1),
                )
                unique[key] = rect
            if unique:
                break
        return list(unique.values())[:8]

    def _book_state(self) -> Optional[dict[str, Any]]:
        if self.current_pdf_path is None:
            return None
        return self.progress_store.get_book(self.current_pdf_path)

    def _persist_page(self) -> None:
        book = self._book_state()
        if book is None:
            return
        book["last_page"] = self.current_page
        self.progress_store.touch(book)
        self.progress_store.save()

    def _homework_sections_for_page(self, page: int) -> list[SectionNode]:
        book = self._book_state()
        if not book:
            return []
        homework_ids = set(book.get("homework_sections", []))
        return [
            section
            for section in self.sections
            if section.id in homework_ids and section.page == page
        ]

    def _selected_section_ids(self) -> list[str]:
        selection = self.section_tree.selection()
        return [section_id for section_id in selection if section_id in self.sections_by_id]

    def _apply_homework(self) -> None:
        if self.current_doc is None:
            messagebox.showinfo("Информация", "Сначала выберите PDF-учебник.")
            return
        text = self.homework_text.get("1.0", "end")
        matched_ids = HomeworkMatcher.match(text, self.sections)
        book = self._book_state()
        if not book:
            return

        book["homework_text"] = normalize_space(text)
        book["homework_sections"] = sorted(matched_ids)
        self.progress_store.touch(book)
        self.progress_store.save()

        self._apply_tree_tags()
        self._render_current_page()
        self._update_progress_label()

        if matched_ids:
            target = min(
                (self.sections_by_id[section_id] for section_id in matched_ids if section_id in self.sections_by_id),
                key=lambda node: (node.page, node.level),
                default=None,
            )
            if target:
                self.current_page = target.page
                self._persist_page()
                self._render_current_page()
        else:
            messagebox.showwarning(
                "ДЗ не распознано",
                "Не удалось уверенно сопоставить разделы. Уточните формулировку задания.",
            )

    def _clear_homework(self) -> None:
        book = self._book_state()
        if not book:
            return
        book["homework_sections"] = []
        book["homework_text"] = ""
        self.progress_store.touch(book)
        self.progress_store.save()
        self.homework_text.delete("1.0", "end")
        self._apply_tree_tags()
        self._render_current_page()
        self._update_progress_label()

    def _mark_read(self) -> None:
        selected_ids = self._selected_section_ids()
        if not selected_ids:
            messagebox.showinfo("Информация", "Выберите раздел в дереве структуры.")
            return
        book = self._book_state()
        if not book:
            return
        read_set = set(book.get("read_sections", []))
        read_set.update(selected_ids)
        book["read_sections"] = sorted(read_set)
        self.progress_store.touch(book)
        self.progress_store.save()
        self._apply_tree_tags()
        self._update_progress_label()

    def _mark_done(self) -> None:
        selected_ids = self._selected_section_ids()
        if not selected_ids:
            messagebox.showinfo("Информация", "Выберите разделы с заданиями/тестами.")
            return
        book = self._book_state()
        if not book:
            return
        done_set = set(book.get("done_sections", []))
        done_set.update(selected_ids)
        book["done_sections"] = sorted(done_set)
        self.progress_store.touch(book)
        self.progress_store.save()
        self._apply_tree_tags()
        self._update_progress_label()

    def _clear_marks(self) -> None:
        selected_ids = self._selected_section_ids()
        if not selected_ids:
            messagebox.showinfo("Информация", "Выберите разделы, где нужно снять отметки.")
            return
        book = self._book_state()
        if not book:
            return

        selected_set = set(selected_ids)
        book["read_sections"] = sorted(set(book.get("read_sections", [])) - selected_set)
        book["done_sections"] = sorted(set(book.get("done_sections", [])) - selected_set)
        book["homework_sections"] = sorted(set(book.get("homework_sections", [])) - selected_set)
        self.progress_store.touch(book)
        self.progress_store.save()
        self._apply_tree_tags()
        self._render_current_page()
        self._update_progress_label()

    def _apply_tree_tags(self) -> None:
        book = self._book_state()
        if not book:
            return

        read = set(book.get("read_sections", []))
        done = set(book.get("done_sections", []))
        homework = set(book.get("homework_sections", []))

        for section in self.sections:
            tag = ""
            if section.id in done:
                tag = "done"
            elif section.id in read:
                tag = "read"
            elif section.id in homework:
                tag = "homework"
            self.section_tree.item(section.id, tags=(tag,) if tag else ())

    def _update_progress_label(self) -> None:
        if self.current_pdf_path is None:
            self.progress_var.set("Прогресс: выберите учебник")
            return
        book = self._book_state()
        if not book:
            self.progress_var.set("Прогресс: нет данных")
            return

        section_ids = {section.id for section in self.sections}
        read_ids = set(book.get("read_sections", [])) & section_ids
        done_ids = set(book.get("done_sections", [])) & section_ids
        homework_ids = set(book.get("homework_sections", [])) & section_ids

        main_sections = [section for section in self.sections if section.kind not in SECTION_TASK_KINDS]
        tasks = [section for section in self.sections if section.kind in SECTION_TASK_KINDS]

        main_total = len(main_sections) if main_sections else len(self.sections)
        read_percent = (len(read_ids) / main_total * 100.0) if main_total else 0.0
        task_done_count = len(done_ids & {section.id for section in tasks})

        self.progress_var.set(
            (
                f"Файл: {self.current_pdf_path.name}\n"
                f"Прочитано: {len(read_ids)}/{main_total} ({read_percent:.1f}%)\n"
                f"Выполнено вопросов/тестов: {task_done_count}\n"
                f"Разделов в текущем ДЗ: {len(homework_ids)}"
            )
        )
