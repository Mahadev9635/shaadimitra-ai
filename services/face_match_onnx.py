import io, json
from pathlib import Path
from typing import List, Optional
import numpy as np
from PIL import Image

try:
    from insightface.app import FaceAnalysis
    _INSIGHT_OK = True
except Exception:
    FaceAnalysis = None
    _INSIGHT_OK = False

_APP: Optional["FaceAnalysis"] = None

def engine_available() -> bool:
    return _INSIGHT_OK

def _get_app() -> Optional["FaceAnalysis"]:
    global _APP
    if not _INSIGHT_OK:
        return None
    if _APP is None:
        app = FaceAnalysis(name="buffalo_l", providers=["CPUExecutionProvider"])
        app.prepare(ctx_id=0, det_size=(640, 640))
        _APP = app
    return _APP

def _bytes_to_bgr(img_bytes: bytes) -> Optional[np.ndarray]:
    try:
        with Image.open(io.BytesIO(img_bytes)) as im:
            rgb = np.array(im.convert("RGB"))
        return rgb[:, :, ::-1].copy()
    except Exception:
        return None

def extract_embeddings_from_path(photo_path: str) -> List[List[float]]:
    app = _get_app()
    if app is None or not Path(photo_path).exists():
        return []
    data = Path(photo_path).read_bytes()
    bgr = _bytes_to_bgr(data)
    if bgr is None:
        return []
    faces = app.get(bgr)
    out = []
    for f in faces:
        emb = getattr(f, "normed_embedding", None)
        if emb is not None:
            out.append([float(x) for x in emb.tolist()])
    return out

def extract_embeddings_from_bytes(img_bytes: bytes) -> List[List[float]]:
    app = _get_app()
    if app is None or not img_bytes:
        return []
    bgr = _bytes_to_bgr(img_bytes)
    if bgr is None:
        return []
    faces = app.get(bgr)
    out = []
    for f in faces:
        emb = getattr(f, "normed_embedding", None)
        if emb is not None:
            out.append([float(x) for x in emb.tolist()])
    return out

def match_photo_ids(
    selfie_bytes: bytes,
    photo_face_rows: List[dict],
    threshold: float = 0.42,
) -> List[int]:
    """
    photo_face_rows: [{"photo_id": int, "embeddings_json": str}, ...]
    Returns photo_ids where at least one detected face matches the selfie.
    """
    selfie_embs = extract_embeddings_from_bytes(selfie_bytes)
    if not selfie_embs:
        return []
    s_vecs = [np.array(e, dtype=np.float32) for e in selfie_embs]
    matched: List[int] = []
    for row in photo_face_rows:
        raw = row.get("embeddings_json") or "[]"
        try:
            p_embs = json.loads(raw)
        except Exception:
            continue
        hit = False
        for pe in p_embs:
            pv = np.array(pe, dtype=np.float32)
            for sv in s_vecs:
                denom = (np.linalg.norm(pv) * np.linalg.norm(sv)) or 1e-8
                sim = float(np.dot(pv, sv) / denom)
                if sim >= threshold:
                    hit = True
                    break
            if hit:
                break
        if hit:
            matched.append(int(row["photo_id"]))
    return matched
