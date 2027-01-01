import io, json
from pathlib import Path
from typing import Dict, List, Optional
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
        app.prepare(ctx_id=0, det_size=(1024, 1024))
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
    bgr = _bytes_to_bgr(Path(photo_path).read_bytes())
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

def score_photo_rows(
    selfie_bytes: bytes,
    photo_face_rows: List[dict],
    threshold: float = 0.35,
) -> List[Dict[str, object]]:
    selfie_embs = extract_embeddings_from_bytes(selfie_bytes)
    s_vecs = [np.array(e, dtype=np.float32) for e in selfie_embs]
    results: List[Dict[str, object]] = []

    for row in photo_face_rows:
        try:
            p_embs = json.loads(row.get("embeddings_json") or "[]")
        except Exception:
            p_embs = []

        best_sim = -1.0
        if s_vecs and p_embs:
            for pe in p_embs:
                pv = np.array(pe, dtype=np.float32)
                p_norm = float(np.linalg.norm(pv)) or 1e-8
                for sv in s_vecs:
                    s_norm = float(np.linalg.norm(sv)) or 1e-8
                    sim = float(np.dot(pv, sv) / (p_norm * s_norm))
                    if sim > best_sim:
                        best_sim = sim

        score_val = round(best_sim, 4) if best_sim >= 0 else None
        matched = bool(s_vecs and best_sim >= threshold)
        results.append(
            {
                "photo_id": int(row["photo_id"]),
                "filename": row.get("filename", ""),
                "event_name": row.get("event_name", ""),
                "faces_detected": len(p_embs),
                "best_cosine_score": score_val,
                "matched": matched,
            }
        )

    results.sort(
        key=lambda r: (r["best_cosine_score"] is not None, r["best_cosine_score"] or -999.0),
        reverse=True,
    )
    return results

def match_photo_ids(
    selfie_bytes: bytes,
    photo_face_rows: List[dict],
    threshold: float = 0.35,
) -> List[int]:
    scored = score_photo_rows(selfie_bytes, photo_face_rows, threshold=threshold)
    return [int(r["photo_id"]) for r in scored if r["matched"]]
