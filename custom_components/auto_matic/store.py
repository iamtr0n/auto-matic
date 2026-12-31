"""Runs on disk: untouched originals, two small copies, one run.json. Blocking, so call it in an executor."""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageOps

RUN = re.compile(r"^\d{8}-\d{6}$")
NAME = re.compile(r"^(\d{2,3}\.(webp|jpg)|areas\.jpg)$")
SIZES = {"mid": 960, "thumb": 320}
CHANGED = 0.012  # share of the picture. Measured on 108 pairs of real photos: empty room 0, a TV 0.006, a dog across the room 0.019


def _replace(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_bytes(data)
    os.replace(temp, path)


def _jpeg(image: Image.Image, quality: int = 80) -> bytes:
    out = io.BytesIO()
    image.save(out, "JPEG", quality=quality)
    return out.getvalue()


def keep(folder: Path, number: int, photo: bytes) -> str:
    """JPEG copies as well: iPhone notifications do not show WebP."""
    image = Image.open(io.BytesIO(photo))
    suffix = "jpg" if image.format == "JPEG" else "webp"
    image = image.convert("RGB")
    _replace(folder / "full" / f"{number:02}.{suffix}", photo)
    for size, width in SIZES.items():
        image.thumbnail((width, width))
        _replace(folder / size / f"{number:02}.jpg", _jpeg(image))
    return f"{number:02}.{suffix}"


def zoom(folder: Path, name: str) -> None:
    """The upper middle of a photo, twice as large: seen from the floor, a pet on a couch is only a small shape up there."""
    with Image.open(folder / "full" / name) as photo:
        wide, high = photo.size
        part = photo.convert("RGB").crop((wide // 4, 0, wide * 3 // 4, high // 2))
    _replace(folder / "zoom" / small(name), _jpeg(part.resize((960, 960 * part.height // part.width), Image.Resampling.LANCZOS), 88))


def small(name: str) -> str:
    """The name of the copies of a photo."""
    return f"{Path(name).stem}.jpg"


def path(root: Path, run: str, size: str, name: str) -> Path | None:
    """A photo by the names in a request, or None. Nothing outside the folder can be named."""
    if not RUN.match(run) or not NAME.match(name) or size not in ("full", "zoom", *SIZES):
        return None
    if name == "areas.jpg":
        found = root / run / name
    elif size == "full":
        found = root / run / size / name
    else:
        found = root / run / size / small(name)
    return found if found.is_file() else None


def changed(before: Path, after: Path) -> float:
    """How much of the picture is different, with brightness and contrast evened out. The robot's own rim is left out."""

    def cells(source: Path) -> list[float]:
        image = Image.open(source).convert("L")
        image = image.crop((0, 0, image.width, int(image.height * 0.8))).resize((68, 45), Image.Resampling.BOX).filter(ImageFilter.GaussianBlur(1))
        values = image.tobytes()
        middle = sum(values) / len(values)
        spread = (sum((v - middle) ** 2 for v in values) / len(values)) ** 0.5 or 1
        return [(v - middle) / spread for v in values]

    one, two = cells(before), cells(after)
    return sum(abs(a - b) > 0.45 for a, b in zip(one, two, strict=True)) / len(one)


def sheet(folder: Path, photos: list[dict]) -> bool:
    """One picture with every area, for the notification."""
    if not photos:
        return False
    across = min(3, len(photos))
    wide, high = 480, 396
    board = Image.new("RGB", (across * wide, -(-len(photos) // across) * high), (12, 12, 14))
    for number, photo in enumerate(photos):
        image = ImageOps.fit(Image.open(folder / "mid" / small(photo['file'])).convert("RGB"), (wide - 6, high - 6))
        draw = ImageDraw.Draw(image)
        width = draw.textlength(photo["stop"], font_size=26)
        draw.rectangle((0, high - 50, width + 28, high), fill=(0, 0, 0))
        draw.text((14, high - 44), photo["stop"], font_size=26, fill=(255, 255, 255))
        board.paste(image, (number % across * wide + 3, number // across * high + 3))
    _replace(folder / "areas.jpg", _jpeg(board, 85))
    return True


def write(folder: Path, run: dict) -> None:
    _replace(folder / "run.json", json.dumps(run, indent=1).encode())


def runs(root: Path, limit: int = 20) -> list[dict]:
    """The newest runs that have photos."""
    out: list[dict] = []
    for file in sorted(root.glob("*/run.json"), reverse=True):
        try:
            run = json.loads(file.read_text())
        except (OSError, ValueError):  # one damaged file must not hide the others
            continue
        if run.get("photos"):
            out.append(run)
        if len(out) == limit:
            break
    return out


def prune(root: Path, days: int, most_mb: int, now: float | None = None) -> int:
    """Remove old runs, then the oldest until the rest fits. Only folders this integration named."""
    folders = sorted(f for f in root.glob("*") if f.is_dir() and RUN.match(f.name))
    sizes = {f: sum(p.stat().st_size for p in f.rglob("*") if p.is_file()) for f in folders}
    total, limit, gone = sum(sizes.values()), (now or time.time()) - days * 86400, 0
    for folder in folders:
        if folder.stat().st_mtime < limit or total > most_mb * 1_000_000:
            shutil.rmtree(folder, ignore_errors=True)
            total -= sizes[folder]
            gone += 1
    return gone
