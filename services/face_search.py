from pathlib import Path
from typing import Dict, Iterable, List, Optional
import tempfile
from deepface import DeepFace

def match_selfie_photos(
    selfie_bytes: bytes,
    photo_rows: Iterable[Dict],
    consent_given: bool,
    model_name: str = "Facenet512",
    threshold: float = 0.38,
) -> List[int]:
    if not consent_given or not selfie_bytes:
        return []
    matched_ids: List[int] = []
    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=True) as tmp:
        tmp.write(selfie_bytes)
        tmp.flush()
        for row in photo_rows:
            img_path = row.get("storage_key")
            if not img_path or not Path(img_path).exists():
                continue
            try:
                res = DeepFace.verify(
                    img1_path=tmp.name,
                    img2_path=img_path,
                    model_name=model_name,
                    enforce_detection=False,
                    silent=True,
                )
                if res.get("verified") or float(res.get("distance", 9.9)) <= threshold:
                    matched_ids.append(int(row["id"]))
            except Exception:
                continue
    return matched_ids
