"""Turn an uploaded file into text pages or tables.

PDFs are read page by page. A page with a real text layer is used as is; a page
without one (a scan) is rendered and sent to OCR. Images go straight to OCR.
Spreadsheets and CSV files are parsed into tables, one per sheet.
"""

import io
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
from PIL import Image, UnidentifiedImageError

from ..config import settings
from .ocr import ocr_image

EXTENSIONS = {
    ".pdf": "pdf",
    ".jpg": "image",
    ".jpeg": "image",
    ".png": "image",
    ".tif": "image",
    ".tiff": "image",
    ".xlsx": "xlsx",
    ".xls": "xls",
    ".csv": "csv",
}


class UnsupportedFile(Exception):
    pass


class CorruptFile(Exception):
    pass


@dataclass
class Page:
    number: int
    text: str
    ocr: bool = False
    ocr_confidence: float | None = None


@dataclass
class Loaded:
    pages: list[Page] = field(default_factory=list)
    tables: list[tuple[str, pd.DataFrame]] = field(default_factory=list)

    @property
    def text(self) -> str:
        if self.pages:
            return "\n\n".join(p.text for p in self.pages)
        return "\n\n".join(f"[{name}]\n{df.to_csv(index=False)}" for name, df in self.tables)


def detect_type(filename: str, head: bytes) -> str:
    """Decide the file type from its extension, then check the content agrees."""
    ext = Path(filename).suffix.lower()
    kind = EXTENSIONS.get(ext)
    if not kind:
        raise UnsupportedFile(f"Unsupported file type: {ext or 'no extension'}")

    signatures = {
        "pdf": [b"%PDF"],
        "xlsx": [b"PK\x03\x04"],
        "xls": [b"\xd0\xcf\x11\xe0"],
        "image": [b"\x89PNG", b"\xff\xd8\xff", b"II*\x00", b"MM\x00*"],
    }
    if kind in signatures and not any(head.startswith(s) for s in signatures[kind]):
        raise CorruptFile(f"The file content does not look like a valid {ext} file")
    if kind == "csv" and b"\x00" in head[:2048]:
        raise CorruptFile("The file content does not look like text, so it is not a valid CSV")
    return kind


ProgressFn = Callable[[int, int], None]


def load(path: Path, kind: str, progress: ProgressFn | None = None) -> Loaded:
    try:
        if kind == "pdf":
            return _load_pdf(path, progress)
        if kind == "image":
            return _load_image(path, progress)
        if kind in ("xlsx", "xls"):
            return _load_excel(path, kind)
        if kind == "csv":
            return _load_csv(path)
    except (CorruptFile, UnsupportedFile):
        raise
    except Exception as exc:  # parsers raise many different errors for broken files
        raise CorruptFile("Could not read the file. It may be damaged") from exc
    raise UnsupportedFile(kind)


def _load_pdf(path: Path, progress: ProgressFn | None) -> Loaded:
    import pymupdf

    try:
        doc = pymupdf.open(path)
    except Exception as exc:
        raise CorruptFile("Could not open the PDF. It is damaged or not a real PDF") from exc
    if doc.needs_pass:
        raise CorruptFile("The PDF is password protected")

    result = Loaded()
    total = doc.page_count
    if total == 0:
        raise CorruptFile("The PDF has no pages")

    for i, page in enumerate(doc):
        text = page.get_text("text", sort=True).strip()
        if len(text) >= settings.min_text_chars_per_page:
            result.pages.append(Page(i + 1, text))
        else:
            pix = page.get_pixmap(dpi=settings.ocr_dpi)
            img = Image.open(io.BytesIO(pix.tobytes("png")))
            ocr_text, conf = ocr_image(img)
            result.pages.append(Page(i + 1, ocr_text, ocr=True, ocr_confidence=conf))
        if progress:
            progress(i + 1, total)
    doc.close()
    return result


def _load_image(path: Path, progress: ProgressFn | None) -> Loaded:
    try:
        img = Image.open(path)
        img.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise CorruptFile("Could not open the image. It is damaged or not a real image") from exc

    # TIFF files can hold several pages.
    frames = getattr(img, "n_frames", 1)
    result = Loaded()
    for i in range(frames):
        img.seek(i)
        text, conf = ocr_image(img.copy())
        result.pages.append(Page(i + 1, text, ocr=True, ocr_confidence=conf))
        if progress:
            progress(i + 1, frames)
    return result


def _load_excel(path: Path, kind: str) -> Loaded:
    engine = "openpyxl" if kind == "xlsx" else "xlrd"
    sheets = pd.read_excel(path, sheet_name=None, engine=engine, dtype=object)
    result = Loaded()
    for name, df in sheets.items():
        df = _clean_table(df)
        if not df.empty:
            result.tables.append((str(name), df))
    if not result.tables:
        raise CorruptFile("The workbook has no data")
    return result


def _load_csv(path: Path) -> Loaded:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    # sep=None lets pandas sniff comma, semicolon or tab separated files.
    df = pd.read_csv(io.StringIO(text), sep=None, engine="python", dtype=object)
    df = _clean_table(df)
    if df.empty:
        raise CorruptFile("The CSV file has no data")
    return Loaded(tables=[(path.stem, df)])


def _clean_table(df: pd.DataFrame) -> pd.DataFrame:
    df = df.dropna(how="all").dropna(axis=1, how="all")
    df.columns = [str(c).strip() for c in df.columns]
    return df.reset_index(drop=True)
