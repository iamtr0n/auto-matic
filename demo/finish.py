"""Gives the drawn rooms the round dark edge of a robot photo and saves them for the demo. Usage: python demo/finish.py DRAWN_DIR (needs Pillow and numpy)"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).parent / "config/custom_components/matic_robot/photos"
for file in sorted(Path(sys.argv[1]).glob("*.png")):
    photo = np.asarray(Image.open(file).convert("RGB"), float)
    h, w, _ = photo.shape
    if h == w:
        cut = round(w * 120 / 1360)
        photo, h = photo[cut:h - cut], h - 2 * cut
    y, x = np.mgrid[0:h, 0:w]
    edge = np.hypot((x - w / 2) / (w * 0.60), (y - h / 2) / (h * 0.64))
    light = 1 - 0.97 * np.clip((edge - 0.86) / 0.24, 0, 1) ** 1.6
    grain = np.random.default_rng(1).normal(0, 2, (h, w, 1))
    Image.fromarray(np.clip(photo * light[..., None] + grain, 0, 255).astype("uint8")).save(HERE / f"{file.stem}.jpg", quality=86)
