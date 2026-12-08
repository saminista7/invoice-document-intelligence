"""OCR with RapidOCR (PaddleOCR models on ONNX runtime).

It installs with pip and needs no system packages, which keeps setup to one command.
Images are cleaned up before OCR: grayscale, upscale small scans, even out lighting,
and straighten slight rotation. The recognised boxes are put back into reading order
so that a label and its value ("Total ... 1,250.00") stay on the same line.
"""

from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageOps


@lru_cache(maxsize=1)
def _engine():
    from rapidocr_onnxruntime import RapidOCR

    return RapidOCR()


def preprocess(img: Image.Image) -> np.ndarray:
    img = ImageOps.exif_transpose(img).convert("L")
    arr = np.array(img)

    # Small or low-resolution scans read much better when scaled up.
    h, w = arr.shape
    if max(h, w) < 1600:
        scale = 1600 / max(h, w)
        arr = cv2.resize(arr, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

    # Even out uneven lighting and remove speckle noise.
    arr = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(arr)
    arr = cv2.medianBlur(arr, 3)
    return _deskew(arr)


def _deskew(arr: np.ndarray) -> np.ndarray:
    """Straighten small rotations (a few degrees), common in phone photos and scans."""
    inverted = cv2.bitwise_not(arr)
    _, thresh = cv2.threshold(inverted, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    coords = np.column_stack(np.where(thresh > 0))
    if len(coords) < 100:
        return arr
    angle = cv2.minAreaRect(coords.astype(np.float32))[-1]
    if angle > 45:
        angle -= 90
    if abs(angle) < 0.3 or abs(angle) > 10:
        return arr
    h, w = arr.shape
    matrix = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(arr, matrix, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def ocr_image(img: Image.Image) -> tuple[str, float]:
    """Return (text, mean confidence). Text is empty if nothing could be read."""
    arr = preprocess(img)
    result, _ = _engine()(arr)
    if not result:
        return "", 0.0
    boxes = [(box, text, float(score)) for box, text, score in result]
    return _to_lines(boxes), float(np.mean([b[2] for b in boxes]))


def _page_angle(boxes) -> float:
    """Median slope of the wider text boxes, in radians. Tells us how tilted the page is."""
    angles = []
    for box, _, _ in boxes:
        (x0, y0), (x1, y1) = box[0], box[1]
        if x1 - x0 > 40:
            angles.append(np.arctan2(y1 - y0, x1 - x0))
    return float(np.median(angles)) if angles else 0.0


def _to_lines(boxes) -> str:
    """Group OCR boxes into lines by their vertical centre, then read left to right.

    On a tilted page the same line drifts up or down across the page, so box centres are
    first rotated back by the page angle. Without this, columns of a slightly rotated
    scan get mixed into the wrong lines.
    """
    angle = _page_angle(boxes)
    cos, sin = np.cos(-angle), np.sin(-angle)
    items = []
    for box, text, _ in boxes:
        cx = sum(p[0] for p in box) / 4
        cy = sum(p[1] for p in box) / 4
        ys = [p[1] for p in box]
        items.append(
            {
                "y": cx * sin + cy * cos,
                "h": max(ys) - min(ys),
                "x": cx * cos - cy * sin - (box[1][0] - box[0][0]) / 2,
                "text": text,
            }
        )
    items.sort(key=lambda i: i["y"])

    lines: list[list[dict]] = []
    for item in items:
        if lines:
            last = lines[-1]
            ref_y = sum(i["y"] for i in last) / len(last)
            ref_h = max(i["h"] for i in last)
            if abs(item["y"] - ref_y) < max(ref_h, item["h"]) * 0.6:
                last.append(item)
                continue
        lines.append([item])

    return "\n".join("   ".join(i["text"] for i in sorted(line, key=lambda i: i["x"])) for line in lines)
