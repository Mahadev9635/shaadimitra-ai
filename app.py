import json, os, socket
from pathlib import Path
import streamlit as st
from auth.security import hash_secret, validate_upload, verify_secret
from database.db import get_conn, init_db
from services.face_match_onnx import engine_available, extract_embeddings_from_path, match_photo_ids, score_photo_rows
from services.qr_invites import qr_png
from storage.media_store import build_zip, save_photo

st.set_page_config(page_title="ShaadiMitra AI Face Gallery", page_icon="📸", layout="wide")
init_db()

def get_base_url() -> str:
    env_url = os.getenv("APP_BASE_URL", "").strip().rstrip("/")
    if env_url:
        return env_url
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return f"http://{ip}:8501"
    except Exception:
        return "http://localhost:8501"

def delete_photo_record(photo_id: int, storage_key: str, thumb_key: str) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM photo_faces WHERE photo_id=?", (photo_id,))
        conn.execute("DELETE FROM photos WHERE id=?", (photo_id,))
    for p in (storage_key, thumb_key):
        if p and Path(p).exists():
            try:
                Path(p).unlink()
            except Exception:
                pass

with get_conn() as conn:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS photo_faces (
            photo_id INTEGER PRIMARY KEY,
            wedding_id TEXT NOT NULL,
            embeddings_json TEXT NOT NULL DEFAULT '[]',
            is_couple_photo INTEGER NOT NULL DEFAULT 0
        );
    """)
    w = conn.execute("SELECT id, title, gallery_code FROM weddings LIMIT 1").fetchone()
    if not w:
        wid = "wed_main_2027"
        conn.execute(
            "INSERT INTO weddings (id,title,bride_name,groom_name,wedding_date,city,total_budget,gallery_code,gallery_pin_hash) VALUES (?,?,?,?,?,?,?,?,?)",
            (wid, "Wedding Face Gallery", "Bride", "Groom", "2027-02-18", "India", 0, "FACE2027", hash_secret("1234")),
        )
        conn.execute(
            "INSERT INTO users (wedding_id,email,name,role,password_hash) VALUES (?,?,?,?,?)",
            (wid, "admin@shaadimitra.in", "Photographer Admin", "admin", hash_secret("Admin@123")),
        )
        w = conn.execute("SELECT id, title, gallery_code FROM weddings WHERE id=?", (wid,)).fetchone()
    wid = w["id"]

EVENTS = ["Haldi", "Mehendi", "Sangeet", "Baraat", "Wedding", "Reception"]
base_url = get_base_url()
qr_url = f"{base_url}/?w={wid}"

st.markdown("""
<style>
.hero {background:linear-gradient(135deg,#3b0a14 0%,#8b1e2b 55%,#c59b27 100%);color:#fff;padding:16px 20px;border-radius:12px;margin-bottom:14px;}
</style>
<div class="hero"><h2>📸 AI Face Identity Wedding Gallery</h2><p>QR scan karein, apni selfie upload karein — sirf wahi photos dikhengi jinme aap hain.</p></div>
""", unsafe_allow_html=True)

if "admin_ok" not in st.session_state:
    st.session_state.admin_ok = False
if "matched_ids" not in st.session_state:
    st.session_state.matched_ids = None
if "selfie_nonce" not in st.session_state:
    st.session_state.selfie_nonce = 0
if "debug_scores" not in st.session_state:
    st.session_state.debug_scores = []

mode = st.sidebar.radio("Mode", ["Guest (QR Selfie Match)", "Photographer / Admin Upload"])
st.sidebar.markdown("---")
st.sidebar.image(qr_png(qr_url), caption="Scan QR for Gallery", width=160)
st.sidebar.caption(qr_url)

if mode == "Photographer / Admin Upload":
    if not st.session_state.admin_ok:
        with st.form("admin_login"):
            email = st.text_input("Email", value="admin@shaadimitra.in")
            pwd = st.text_input("Password", type="password", value="Admin@123")
            if st.form_submit_button("Login"):
                with get_conn() as conn:
                    u = conn.execute(
                        "SELECT * FROM users WHERE wedding_id=? AND email=? AND role IN ('admin','photographer')",
                        (wid, email.strip()),
                    ).fetchone()
                if u and verify_secret(pwd, u["password_hash"]):
                    st.session_state.admin_ok = True
                    st.rerun()
                else:
                    st.error("Invalid credentials.")
        st.stop()

    if st.button("Logout"):
        st.session_state.admin_ok = False
        st.rerun()

    st.write(f"**QR Link:** `{qr_url}`")
    if not engine_available():
        st.warning("Face identity engine (`insightface` + `onnxruntime`) is not installed in this environment.")

    st.subheader("1. Upload New Photos")
    ev = st.selectbox("Event", EVENTS)
    is_couple = st.checkbox("Mark uploaded photo as Official Couple (Bride & Groom) Photo")
    files = st.file_uploader("Upload wedding photos", type=["jpg", "jpeg", "png", "webp"], accept_multiple_files=True)
    if st.button("Upload & Index Faces") and files:
        with get_conn() as conn:
            alb = conn.execute("SELECT id FROM albums WHERE wedding_id=? AND event_name=?", (wid, ev)).fetchone()
            if not alb:
                conn.execute("INSERT INTO albums (wedding_id,event_name,title,is_private) VALUES (?,?,?,1)", (wid, ev, ev))
                alb = conn.execute("SELECT id FROM albums WHERE wedding_id=? AND event_name=?", (wid, ev)).fetchone()
            if is_couple:
                conn.execute("UPDATE photo_faces SET is_couple_photo=0 WHERE wedding_id=?", (wid,))
            for f in files:
                raw = f.getvalue()
                ok, msg = validate_upload(f.name, f.type or "image/jpeg", len(raw))
                if not ok:
                    st.warning(f"{f.name}: {msg}")
                    continue
                full_p, thumb_p, sz = save_photo(wid, ev, raw)
                cur = conn.execute(
                    "INSERT INTO photos (wedding_id,album_id,event_name,filename,storage_key,thumb_key,mime_type,size_bytes,uploaded_by) VALUES (?,?,?,?,?,?,?,?,?)",
                    (wid, alb["id"], ev, f.name, full_p, thumb_p, f.type or "image/jpeg", sz, "photographer"),
                )
                embs = extract_embeddings_from_path(full_p)
                conn.execute(
                    "INSERT OR REPLACE INTO photo_faces (photo_id,wedding_id,embeddings_json,is_couple_photo) VALUES (?,?,?,?)",
                    (cur.lastrowid, wid, json.dumps(embs), 1 if is_couple else 0),
                )
        st.success("Uploaded and indexed!")
        st.rerun()

    st.markdown("---")
    st.subheader("2. Uploaded Photos Manager (Dekhein / Couple Set / Delete)")
    if st.button("Re-Index Existing Photos"):
        if not engine_available():
            st.warning("Face engine is not installed; embeddings remain empty until installed.")
        else:
            with get_conn() as conn:
                rows = conn.execute("SELECT id, storage_key FROM photos WHERE wedding_id=?", (wid,)).fetchall()
                done = 0
                with st.spinner(f"Re-indexing {len(rows)} photos..."):
                    for r in rows:
                        embs = extract_embeddings_from_path(r["storage_key"])
                        conn.execute(
                            "INSERT INTO photo_faces (photo_id, wedding_id, embeddings_json, is_couple_photo) "
                            "VALUES (?, ?, ?, 0) "
                            "ON CONFLICT(photo_id) DO UPDATE SET embeddings_json = excluded.embeddings_json",
                            (r["id"], wid, json.dumps(embs)),
                        )
                        done += 1
            st.success(f"Re-indexed {done} photo(s).")
            st.rerun()

    with get_conn() as conn:
        all_rows = conn.execute(
            """
            SELECT p.*, COALESCE(pf.embeddings_json, '[]') AS embeddings_json,
                   COALESCE(pf.is_couple_photo, 0) AS is_couple_photo
            FROM photos p
            LEFT JOIN photo_faces pf ON pf.photo_id = p.id
            WHERE p.wedding_id=?
            ORDER BY p.id DESC
            """,
            (wid,),
        ).fetchall()

    st.caption(f"Total Uploaded Photos: **{len(all_rows)}**")
    if all_rows:
        confirm_clear = st.checkbox("Confirm deleting all photos and face indexes for this wedding", key="confirm_clear_all_photos")
        if st.button("Clear All Photos", type="secondary"):
            if not confirm_clear:
                st.warning("Tick the confirmation checkbox first.")
            else:
                with get_conn() as conn:
                    targets = conn.execute("SELECT id, storage_key, thumb_key FROM photos WHERE wedding_id=?", (wid,)).fetchall()
                    photo_ids = [int(r["id"]) for r in targets]
                    if photo_ids:
                        placeholders = ",".join("?" for _ in photo_ids)
                        conn.execute(f"DELETE FROM photo_faces WHERE photo_id IN ({placeholders})", photo_ids)
                    conn.execute("DELETE FROM photos WHERE wedding_id=?", (wid,))
                for r in targets:
                    delete_photo_record(int(r["id"]), r["storage_key"], r["thumb_key"])
                st.session_state.matched_ids = None
                st.session_state.debug_scores = []
                st.success(f"Cleared {len(targets)} photo(s) for {wid}.")
                st.rerun()

    if all_rows:
        cols = st.columns(3)
        for i, p in enumerate(all_rows):
            with cols[i % 3]:
                img_p = p["thumb_key"] if p["thumb_key"] and Path(p["thumb_key"]).exists() else p["storage_key"]
                if Path(img_p).exists():
                    st.image(img_p, use_container_width=True)
                try:
                    face_cnt = len(json.loads(p["embeddings_json"] or "[]"))
                except Exception:
                    face_cnt = 0
                badge = " | 💑 Couple Photo" if p["is_couple_photo"] else ""
                st.caption(f"**{p['event_name']}** — {p['filename']} ({face_cnt} faces){badge}")
                b1, b2 = st.columns(2)
                with b1:
                    if st.button("Set Couple", key=f"cp_{p['id']}"):
                        with get_conn() as conn:
                            conn.execute("UPDATE photo_faces SET is_couple_photo=0 WHERE wedding_id=?", (wid,))
                            conn.execute(
                                "INSERT INTO photo_faces (photo_id, wedding_id, embeddings_json, is_couple_photo) "
                                "VALUES (?, ?, ?, 1) "
                                "ON CONFLICT(photo_id) DO UPDATE SET is_couple_photo=1",
                                (p["id"], wid, p["embeddings_json"] or "[]"),
                            )
                        st.rerun()
                with b2:
                    if st.button("🗑️ Delete", key=f"del_{p['id']}"):
                        delete_photo_record(p["id"], p["storage_key"], p["thumb_key"])
                        st.rerun()
    else:
        st.info("Abhi koi photo upload nahi hui hai.")

else:
    top_l, top_r = st.columns([2, 1])
    with top_l:
        st.subheader("Step 1: Consent & Selfie Upload")
        consent = st.checkbox("I give explicit consent to match my selfie in this session only.")
        selfie = st.file_uploader("Apni selfie / photo upload karein", type=["jpg", "jpeg", "png", "webp"], key=f"selfie_{st.session_state.selfie_nonce}")
        threshold = st.slider("Match Strictness (zyada = sirf exact match)", min_value=0.45, max_value=0.75, value=0.55, step=0.05)
    with top_r:
        st.image(qr_png(qr_url), caption="Gallery QR Code", width=165)
        st.caption(qr_url)

    c1, c2 = st.columns(2)
    with c1:
        if st.button("Find My Photos"):
            if not consent:
                st.warning("Please check consent first.")
            elif not selfie:
                st.warning("Please upload your selfie first.")
            elif not engine_available():
                st.session_state.matched_ids = []
                st.error("Face identity engine is not installed in this environment.")
            else:
                with get_conn() as conn:
                    rows = [
                        dict(r)
                        for r in conn.execute(
                            "SELECT pf.photo_id, pf.embeddings_json, p.filename, p.event_name "
                            "FROM photo_faces pf JOIN photos p ON p.id = pf.photo_id "
                            "WHERE pf.wedding_id=?",
                            (wid,),
                        ).fetchall()
                    ]
                with st.spinner("Matching your face..."):
                    scored_rows = score_photo_rows(selfie.getvalue(), rows, threshold=threshold)
                    ids = [int(r["photo_id"]) for r in scored_rows if r["matched"]]
                st.session_state.matched_ids = ids
                st.session_state.debug_scores = scored_rows
                st.rerun()
    with c2:
        if st.button("Clear Selfie & Reset"):
            st.session_state.matched_ids = None
            st.session_state.debug_scores = []
            st.session_state.selfie_nonce += 1
            st.rerun()

    with get_conn() as conn:
        couple = conn.execute(
            """
            SELECT p.* FROM photos p
            JOIN photo_faces pf ON pf.photo_id = p.id
            WHERE p.wedding_id=? AND pf.is_couple_photo=1
            ORDER BY p.id DESC LIMIT 1
            """,
            (wid,),
        ).fetchone()

    if couple and Path(couple["storage_key"]).exists():
        st.subheader("💑 Official Couple Photo")
        st.image(couple["storage_key"], width=320)
        with open(couple["storage_key"], "rb") as fh:
            st.download_button("Download Couple Photo", fh.read(), file_name=couple["filename"], key="dl_couple")

    if st.session_state.get("admin_ok") and st.session_state.get("debug_scores"):
        with st.expander("Admin Debug: Selfie Cosine Scores per Photo", expanded=True):
            st.dataframe(st.session_state["debug_scores"], use_container_width=True)

    st.subheader("🪪 Sirf Aapke Matching Photos")
    matched_ids = st.session_state.matched_ids
    if matched_ids is None:
        st.info("QR scan karke apni selfie upload karein aur **Find My Photos** dabayein.")
    elif not matched_ids:
        st.info("Aapke face se match karne wali koi photo nahi mili. Strictness thoda kam (0.50) karke try karein.")
    else:
        placeholders = ",".join("?" for _ in matched_ids)
        with get_conn() as conn:
            photos = conn.execute(
                f"SELECT * FROM photos WHERE wedding_id=? AND id IN ({placeholders}) ORDER BY id DESC",
                (wid, *matched_ids),
            ).fetchall()
        valid_keys = [p["storage_key"] for p in photos if Path(p["storage_key"]).exists()]
        if valid_keys:
            st.download_button("⬇️ Download All My Photos (ZIP)", data=build_zip(valid_keys), file_name="my_wedding_photos.zip", mime="application/zip")
        cols = st.columns(3)
        for i, p in enumerate(photos):
            with cols[i % 3]:
                img_p = p["thumb_key"] if p["thumb_key"] and Path(p["thumb_key"]).exists() else p["storage_key"]
                if Path(img_p).exists():
                    st.image(img_p, caption=p["event_name"], use_container_width=True)
                if Path(p["storage_key"]).exists():
                    with open(p["storage_key"], "rb") as fh:
                        st.download_button("Download", fh.read(), file_name=p["filename"], key=f"dl_{p['id']}")
