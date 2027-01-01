import hashlib, hmac, os, secrets
from typing import Tuple

ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_BYTES = int(os.getenv("MAX_UPLOAD_MB", "15")) * 1024 * 1024

def hash_secret(secret: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", secret.encode(), salt.encode(), 120_000)
    return f"{salt}${digest.hex()}"

def verify_secret(secret: str, stored: str) -> bool:
    if not stored or "$" not in stored:
        return False
    salt, h = stored.split("$", 1)
    cand = hashlib.pbkdf2_hmac("sha256", secret.encode(), salt.encode(), 120_000)
    return hmac.compare_digest(cand.hex(), h)

def validate_upload(filename: str, mime: str, size: int) -> Tuple[bool, str]:
    if mime not in ALLOWED_TYPES:
        return False, "Only JPG, PNG, and WEBP files are allowed."
    if size <= 0 or size > MAX_BYTES:
        return False, f"File must be between 1 byte and {MAX_BYTES // (1024*1024)} MB."
    base = os.path.basename(filename or "")
    if ".." in base or "/" in base or "\\" in base:
        return False, "Invalid filename."
    return True, "OK"
