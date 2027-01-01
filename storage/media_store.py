import io, os, uuid, zipfile
from pathlib import Path
from typing import Iterable, Tuple
from PIL import Image

BASE_DIR = Path(os.getenv("LOCAL_STORAGE_DIR", "data/uploads"))

def save_photo(wedding_id: str, event_name: str, raw: bytes) -> Tuple[str, str, int]:
    ev = event_name.lower().replace(" ", "_")
    folder = BASE_DIR / wedding_id / ev
    thumbs = folder / "thumbs"
    folder.mkdir(parents=True, exist_ok=True)
    thumbs.mkdir(parents=True, exist_ok=True)
    fid = uuid.uuid4().hex
    full_p = folder / f"{fid}.jpg"
    thumb_p = thumbs / f"{fid}_thumb.jpg"
    with Image.open(io.BytesIO(raw)) as img:
        rgb = img.convert("RGB")
        rgb.thumbnail((1920, 1920))
        rgb.save(full_p, format="JPEG", quality=85, optimize=True)
        th = rgb.copy()
        th.thumbnail((480, 480))
        th.save(thumb_p, format="JPEG", quality=75, optimize=True)
    return str(full_p), str(thumb_p), full_p.stat().st_size

def build_zip(keys: Iterable[str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for i, k in enumerate(keys, 1):
            p = Path(k)
            if p.exists():
                zf.write(p, arcname=f"{i:03d}_{p.name}")
    buf.seek(0)
    return buf.read()
