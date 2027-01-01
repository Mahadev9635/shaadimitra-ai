import os, sqlite3, uuid
from pathlib import Path
import streamlit as st
from auth.security import hash_secret, validate_upload, verify_secret
from database.db import DB_PATH, get_conn, init_db
from services.qr_invites import qr_png
from storage.media_store import build_zip, save_photo

st.set_page_config(page_title="ShaadiMitra Photos", page_icon="📸", layout="wide")
init_db()

# Lightweight extra table for guest-group private codes + couple photo flag
with get_conn() as conn:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS photo_groups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            wedding_id TEXT NOT NULL,
            group_name TEXT NOT NULL,
            access_code_hash TEXT NOT NULL,
            UNIQUE(wedding_id, group_name)
        );
        CREATE TABLE IF NOT EXISTS photo_visibility (
            photo_id INTEGER PRIMARY KEY,
            group_name TEXT NOT NULL,
            is_couple_highlight INTEGER NOT NULL DEFAULT 0
        );
    """)
    w = conn.execute("SELECT id FROM weddings LIMIT 1").fetchone()
    if not w:
        wid = "wed_main_2027"
        conn.execute(
            "INSERT INTO weddings (id,title,bride_name,groom_name,wedding_date,city,total_budget,gallery_code,gallery_pin_hash) VALUES (?,?,?,?,?,?,?,?,?)",
            (wid, "Ananya & Rohan Wedding", "Ananya", "Rohan", "2027-02-18", "India", 0, "SHAADI2027", hash_secret("1234")),
        )
        conn.execute(
            "INSERT INTO users (wedding_id,email,name,role,password_hash) VALUES (?,?,?,?,?)",
            (wid, "admin@shaadimitra.in", "Admin", "admin", hash_secret("Admin@123")),
        )
    else:
        wid = w["id"]

    # Default family/guest groups if empty
    cnt = conn.execute("SELECT COUNT(*) AS c FROM photo_groups WHERE wedding_id=?", (wid,)).fetchone()["c"]
    if cnt == 0:
        for gname, code in [("Sharma Family", "SHARMA1"), ("Verma Family", "VERMA1"), ("Friends Group", "FRIENDS1")]:
            conn.execute(
                "INSERT OR IGNORE INTO photo_groups (wedding_id,group_name,access_code_hash) VALUES (?,?,?)",
                (wid, gname, hash_secret(code)),
            )

EVENTS = ["Haldi", "Mehendi", "Sangeet", "Baraat", "Wedding", "Reception"]

st.markdown("""
<style>
.hero {background:linear-gradient(135deg,#4a0e17 0%,#8b1e2b 55%,#c59b27 100%);color:#fff;padding:16px 20px;border-radius:12px;margin-bottom:16px;}
</style>
<div class="hero"><h2>📸 ShaadiMitra Private Wedding Photos</h2><p>Har ristedaar sirf apni family ke photos aur 1 official Couple photo hi dekh/download kar sakta hai.</p></div>
""", unsafe_allow_html=True)

mode = st.sidebar.radio("Mode", ["Ristedaar (Guest Gallery)", "Admin / Photographer Upload"])

if "guest_group" not in st.session_state:
    st.session_state.guest_group = None
if "admin_ok" not in st.session_state:
    st.session_state.admin_ok = False

if mode == "Admin / Photographer Upload":
    if not st.session_state.admin_ok:
        with st.form("admin_login"):
            email = st.text_input("Admin Email", value="admin@shaadimitra.in")
            pwd = st.text_input("Password", type="password", value="Admin@123")
            if st.form_submit_button("Login"):
                with get_conn() as conn:
                    u = conn.execute("SELECT * FROM users WHERE wedding_id=? AND email=? AND role IN ('admin','photographer')", (wid, email.strip())).fetchone()
                if u and verify_secret(pwd, u["password_hash"]):
                    st.session_state.admin_ok = True
                    st.rerun()
                else:
                    st.error("Galat email ya password.")
        st.stop()

    st.success("Admin logged in.")
    if st.button("Logout Admin"):
        st.session_state.admin_ok = False
        st.rerun()

    base_url = os.getenv("APP_BASE_URL", "http://localhost:8501")
    st.write(f"**Guest QR Link:** `{base_url}/`")
    st.image(qr_png(f"{base_url}/"), caption="Ristedaaron ko yeh QR scan karwayein", width=180)

    st.subheader("1. Naya Family / Guest Group Banayein (Private Code)")
    with st.form("new_group"):
        g_name = st.text_input("Group / Family Name (e.g. Chacha Ji Family)")
        g_code = st.text_input("Private Access Code (e.g. CHACHA123)")
        if st.form_submit_button("Add Group") and g_name.strip() and g_code.strip():
            with get_conn() as conn:
                conn.execute(
                    "INSERT OR REPLACE INTO photo_groups (wedding_id,group_name,access_code_hash) VALUES (?,?,?)",
                    (wid, g_name.strip(), hash_secret(g_code.strip())),
                )
            st.success(f"Group '{g_name.strip()}' saved!")
            st.rerun()

    with get_conn() as conn:
        groups = [r["group_name"] for r in conn.execute("SELECT group_name FROM photo_groups WHERE wedding_id=? ORDER BY group_name", (wid,)).fetchall()]

    st.subheader("2. Photos Upload & Privacy Tagging")
    ev = st.selectbox("Event Album", EVENTS)
    target_group = st.selectbox("Yeh photos kaun dekh sakta hai?", ["__COUPLE_HIGHLIGHT__ (1 Official Couple Photo)"] + groups)
    files = st.file_uploader("Select JPG/PNG/WEBP", type=["jpg", "jpeg", "png", "webp"], accept_multiple_files=True)
    if st.button("Upload Photos") and files:
        is_couple = 1 if target_group.startswith("__COUPLE_HIGHLIGHT__") else 0
        g_label = "COUPLE" if is_couple else target_group
        with get_conn() as conn:
            alb = conn.execute("SELECT id FROM albums WHERE wedding_id=? AND event_name=?", (wid, ev)).fetchone()
            if not alb:
                conn.execute("INSERT INTO albums (wedding_id,event_name,title,is_private) VALUES (?,?,?,1)", (wid, ev, ev))
                alb = conn.execute("SELECT id FROM albums WHERE wedding_id=? AND event_name=?", (wid, ev)).fetchone()
            for f in files:
                raw = f.getvalue()
                ok, msg = validate_upload(f.name, f.type or "image/jpeg", len(raw))
                if not ok:
                    st.warning(f"{f.name}: {msg}")
                    continue
                full_p, thumb_p, sz = save_photo(wid, ev, raw)
                cur = conn.execute(
                    "INSERT INTO photos (wedding_id,album_id,event_name,filename,storage_key,thumb_key,mime_type,size_bytes,uploaded_by) VALUES (?,?,?,?,?,?,?,?,?)",
                    (wid, alb["id"], ev, f.name, full_p, thumb_p, f.type or "image/jpeg", sz, "admin"),
                )
                if is_couple:
                    # Keep only 1 official couple photo active
                    conn.execute("UPDATE photo_visibility SET is_couple_highlight=0")
                conn.execute(
                    "INSERT OR REPLACE INTO photo_visibility (photo_id,group_name,is_couple_highlight) VALUES (?,?,?)",
                    (cur.lastrowid, g_label, is_couple),
                )
        st.success("Upload complete!")
        st.rerun()

else:
    if not st.session_state.guest_group:
        st.subheader("Apni Family ka Private Access Code Daalein")
        with get_conn() as conn:
            groups = conn.execute("SELECT group_name, access_code_hash FROM photo_groups WHERE wedding_id=? ORDER BY group_name", (wid,)).fetchall()
        g_names = [g["group_name"] for g in groups]
        with st.form("guest_unlock"):
            sel_group = st.selectbox("Apna Group / Family chunein", g_names)
            code_in = st.text_input("Private Access Code", type="password", placeholder="Demo: SHARMA1 / VERMA1")
            if st.form_submit_button("Apne Photos Dekhein"):
                row = next((g for g in groups if g["group_name"] == sel_group), None)
                if row and verify_secret(code_in.strip(), row["access_code_hash"]):
                    st.session_state.guest_group = sel_group
                    st.rerun()
                else:
                    st.error("Galat access code.")
        st.stop()

    my_group = st.session_state.guest_group
    st.success(f"Welcome: **{my_group}** — Yahan sirf aapke apne photos aur 1 Official Couple photo dikh rahe hain.")
    if st.button("Exit Gallery"):
        st.session_state.guest_group = None
        st.rerun()

    with get_conn() as conn:
        couple_photo = conn.execute(
            """
            SELECT p.* FROM photos p
            JOIN photo_visibility v ON v.photo_id = p.id
            WHERE p.wedding_id = ? AND v.is_couple_highlight = 1
            ORDER BY p.id DESC LIMIT 1
            """,
            (wid,),
        ).fetchone()

        my_photos = conn.execute(
            """
            SELECT p.* FROM photos p
            JOIN photo_visibility v ON v.photo_id = p.id
            WHERE p.wedding_id = ? AND v.group_name = ? AND v.is_couple_highlight = 0
            ORDER BY p.id DESC
            """,
            (wid, my_group),
        ).fetchall()

    st.subheader("💑 Official Couple Photo (Dulha-Dulhan)")
    if couple_photo and Path(couple_photo["storage_key"]).exists():
        st.image(couple_photo["storage_key"], width=360)
        with open(couple_photo["storage_key"], "rb") as fh:
            st.download_button("Download Couple Photo", fh.read(), file_name=f"Couple_{couple_photo['filename']}", key="dl_couple")
    else:
        st.info("Admin ne abhi official couple photo upload nahi kiya hai.")

    st.subheader(f"👨‍👩‍👧‍👦 Sirf {my_group} ke Photos")
    if my_photos:
        zip_bytes = build_zip([p["storage_key"] for p in my_photos])
        st.download_button("⬇️ Apne Sab Photos Download Karein (ZIP)", data=zip_bytes, file_name=f"{my_group}_photos.zip", mime="application/zip")
        cols = st.columns(3)
        for i, p in enumerate(my_photos):
            with cols[i % 3]:
                img_p = p["thumb_key"] if p["thumb_key"] and Path(p["thumb_key"]).exists() else p["storage_key"]
                if Path(img_p).exists():
                    st.image(img_p, caption=f"{p['event_name']} — {p['filename']}", use_container_width=True)
                if Path(p["storage_key"]).exists():
                    with open(p["storage_key"], "rb") as fh:
                        st.download_button("Download", fh.read(), file_name=p["filename"], key=f"dl_{p['id']}")
    else:
        st.info("Aapke group ke liye abhi koi photo upload nahi hua hai.")
