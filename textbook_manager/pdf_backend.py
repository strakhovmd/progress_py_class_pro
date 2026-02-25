from .constants import DEPENDENCY_ERROR_MESSAGE

try:
    import fitz  # PyMuPDF
except ImportError as exc:
    raise SystemExit(DEPENDENCY_ERROR_MESSAGE) from exc

__all__ = ["fitz"]
