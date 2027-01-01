import os, shutil, uuid
from pathlib import Path
import streamlit as st
from auth.security import hash_secret, validate_upload, verify_secret
from database.db import DB_PATH, get_conn, init_db
from database.seed import EVENTS, seed_demo
from services.ai_assistant import ask_assistant
from services.catering_calc import budget_split, calc_catering
from services.exporters import expenses_to_xlsx
from services.qr_invites import qr_png, whatsapp_url
from storage.media_store import build_zip, save_photo

st.set_page_config(page_title="ShaadiMitra AI", page_icon="💍", layout="wide")
init_db()
seed_demo()

if "user" not in st.session_state:
    st.session_state.user = None
if "gallery_unlocked" not in st.session_state:
    st.session_state.gallery_unlocked = False
if "selfie_nonce" not in st.session_state:
    st.session_state.selfie_nonce = 0
if "album_filter_active" not in st.session_state:
    st.session_state.album_filter_active = False

st.markdown("""
<style>
.hero-card {background:linear-gradient(135deg,#4a0e17 0%,#8b1e2b 55%,#c59b27 100%);color:#fff;padding:18px 22px;border-radius:14px;margin-bottom:14px;}
.stButton>button {border-radius:8px;}
</style>
""", unsafe_allow_html=True)

with get_conn() as conn:
    weddings = conn.execute("SELECT * FROM weddings ORDER BY created_at DESC").fetchall()

if not weddings:
    st.error("No weddings found.")
    st.stop()

st.sidebar.title("💍 ShaadiMitra AI")
w_map = {f"{w['title']} ({w['id']})": w for w in weddings}
qp = st.query_params
qp_wedding = qp.get("wedding", "")
qp_code = qp.get("code", "")
w_keys = list(w_map.keys())
default_idx = 0
if qp_wedding:
    for i, k in enumerate(w_keys):
        if f"({qp_wedding})" in k:
            default_idx = i
            break
selected_label = st.sidebar.selectbox("Wedding Workspace", w_keys, index=default_idx)
wedding = w_map[selected_label]
wid = wedding["id"]

if st.session_state.user is None:
    st.markdown('<div class="hero-card"><h2>ShaadiMitra AI</h2><p>Indian Wedding Management, QR Photo Gallery & Standalone AI</p></div>', unsafe_allow_html=True)
    with st.form("login_form"):
        email = st.text_input("Email", value="admin@shaadimitra.in")
        pwd = st.text_input("Password", type="password", value="Admin@123")
        if st.form_submit_button("Sign In"):
            with get_conn() as conn:
                u = conn.execute("SELECT * FROM users WHERE wedding_id=? AND email=? AND is_active=1", (wid, email.strip())).fetchone()
            if u and verify_secret(pwd, u["password_hash"]):
                st.session_state.user = dict(u)
                st.rerun()
            else:
                st.error("Invalid credentials.")
    st.stop()

role = st.session_state.user["role"]
st.sidebar.caption(f"Logged in: {st.session_state.user['name']} ({role})")
if st.sidebar.button("Logout"):
    st.session_state.user = None
    st.session_state.gallery_unlocked = False
    st.session_state.album_filter_active = False
    st.rerun()

nav_options = ["Photo Gallery (QR)", "Dashboard", "AI Assistant", "Guests & Check-in", "Budget & Vendors", "Catering Calc", "Events & Invites", "Tasks & Backup"]
page = st.sidebar.radio("Navigation", nav_options)

if page == "Photo Gallery (QR)":
    st.header("📸 Wedding Photo Gallery & QR Sharing")
    base_url = os.getenv("APP_BASE_URL", "http://localhost:8501")
    gallery_url = f"{base_url}/?wedding={wid}&code={wedding['gallery_code']}"
    c1, c2 = st.columns([2, 1])
    with c1:
        if qp_code and qp_code == wedding["gallery_code"]:
            st.session_state.gallery_unlocked = True
        st.write(f"**Shareable Link:** `{gallery_url}`")
        pin_input = st.text_input("Gallery Access PIN (Demo: 1234)", type="password")
        if st.button("Unlock Private Gallery") or role in ("admin", "photographer"):
            if role in ("admin", "photographer") or verify_secret(pin_input, wedding["gallery_pin_hash"] or ""):
                st.session_state.gallery_unlocked = True
                st.success("Gallery unlocked.")
            else:
                st.error("Incorrect PIN.")
    with c2:
        st.image(qr_png(gallery_url), caption="Scan for Mobile Gallery", width=170)

    if role in ("admin", "photographer"):
        with st.expander("Upload Event Photos", expanded=True):
            ev_choice = st.selectbox("Album Event", EVENTS)
            files = st.file_uploader("Select JPG/PNG/WEBP files", type=["jpg", "jpeg", "png", "webp"], accept_multiple_files=True)
            if st.button("Upload Photos") and files:
                with get_conn() as conn:
                    alb = conn.execute("SELECT id FROM albums WHERE wedding_id=? AND event_name=?", (wid, ev_choice)).fetchone()
                    if not alb:
                        conn.execute("INSERT INTO albums (wedding_id,event_name,title,is_private) VALUES (?,?,?,1)", (wid, ev_choice, ev_choice))
                        alb = conn.execute("SELECT id FROM albums WHERE wedding_id=? AND event_name=?", (wid, ev_choice)).fetchone()
                    for f in files:
                        raw = f.getvalue()
                        ok, msg = validate_upload(f.name, f.type or "image/jpeg", len(raw))
                        if not ok:
                            st.warning(f"{f.name}: {msg}")
                            continue
                        full_p, thumb_p, sz = save_photo(wid, ev_choice, raw)
                        conn.execute(
                            "INSERT INTO photos (wedding_id,album_id,event_name,filename,storage_key,thumb_key,mime_type,size_bytes,uploaded_by) VALUES (?,?,?,?,?,?,?,?,?)",
                            (wid, alb["id"], ev_choice, f.name, full_p, thumb_p, f.type or "image/jpeg", sz, st.session_state.user["email"]),
                        )
                st.success("Photos uploaded & optimized.")
                st.rerun()

    if st.session_state.gallery_unlocked:
        filter_ev = st.selectbox("Filter by Event Album", ["All"] + EVENTS)
        with get_conn() as conn:
            if filter_ev == "All":
                photos = conn.execute("SELECT * FROM photos WHERE wedding_id=? ORDER BY id DESC", (wid,)).fetchall()
            else:
                photos = conn.execute("SELECT * FROM photos WHERE wedding_id=? AND event_name=? ORDER BY id DESC", (wid, filter_ev)).fetchall()

        with st.expander("Privacy Consent & Session Controls"):
            st.caption("Guest names are never attached to photos. Consent is logged per session and can be revoked anytime.")
            consent = st.checkbox("I give explicit consent to log my gallery session for event browsing.", key="gallery_consent")
            uploader_key = f"consent_ref_{st.session_state.selfie_nonce}"
            _ = st.file_uploader("Optional reference photo (kept in browser session only; not saved to disk)", type=["jpg", "jpeg", "png"], key=uploader_key)
            sess_key = st.session_state.get("face_session", uuid.uuid4().hex[:12])
            st.session_state["face_session"] = sess_key

            c_log, c_del = st.columns(2)
            with c_log:
                if st.button("Save Session Consent"):
                    if not consent:
                        st.warning("Please check the consent box first.")
                    else:
                        with get_conn() as conn:
                            conn.execute(
                                "INSERT INTO consent_logs (wedding_id,session_token,consent_given,deleted) VALUES (?,?,1,0)",
                                (wid, sess_key),
                            )
                        st.session_state.album_filter_active = True
                        st.success("Consent recorded for this session. Use the event album filter below.")
                        st.rerun()

            with c_del:
                if st.button("Revoke Consent & Clear Session"):
                    with get_conn() as conn:
                        conn.execute(
                            "UPDATE consent_logs SET deleted=1 WHERE wedding_id=? AND session_token=?",
                            (wid, sess_key),
                        )
                    st.session_state.album_filter_active = False
                    st.session_state.selfie_nonce += 1
                    st.session_state["face_session"] = uuid.uuid4().hex[:12]
                    st.success("Session consent marked deleted and local uploader cleared.")
                    st.rerun()

        if photos:
            zip_bytes = build_zip([p["storage_key"] for p in photos])
            st.download_button("⬇️ Bulk Download (ZIP)", data=zip_bytes, file_name=f"{wid}_gallery.zip", mime="application/zip")
            cols = st.columns(3)
            for idx, p in enumerate(photos):
                with cols[idx % 3]:
                    img_path = p["thumb_key"] if p["thumb_key"] and Path(p["thumb_key"]).exists() else p["storage_key"]
                    if Path(img_path).exists():
                        st.image(img_path, caption=f"{p['event_name']} — {p['filename']}", use_container_width=True)
                    if Path(p["storage_key"]).exists():
                        with open(p["storage_key"], "rb") as fh:
                            st.download_button("Download", fh.read(), file_name=p["filename"], key=f"dl_{p['id']}")
        else:
            st.info("No photos in this album yet.")

elif page == "Dashboard":
    st.header("📊 Wedding Command Dashboard")
    with get_conn() as conn:
        exp = conn.execute("SELECT COALESCE(SUM(amount),0) AS amt, COALESCE(SUM(paid_amount),0) AS paid FROM expenses WHERE wedding_id=?", (wid,)).fetchone()
        gs = conn.execute("SELECT COALESCE(SUM(adults+children),0) AS tot, COALESCE(SUM(CASE WHEN rsvp_status='Confirmed' THEN adults+children ELSE 0 END),0) AS conf FROM guests WHERE wedding_id=?", (wid,)).fetchone()
        pending_t = conn.execute("SELECT COUNT(*) AS c FROM tasks WHERE wedding_id=? AND status!='Completed'", (wid,)).fetchone()["c"]
        photo_c = conn.execute("SELECT COUNT(*) AS c FROM photos WHERE wedding_id=?", (wid,)).fetchone()["c"]
        events = conn.execute("SELECT event_name, event_date, venue FROM events WHERE wedding_id=? ORDER BY event_date ASC", (wid,)).fetchall()
        vendors = conn.execute("SELECT name, category, quote_amount, advance_paid, (quote_amount-advance_paid) AS due FROM vendors WHERE wedding_id=?", (wid,)).fetchall()
    rem = float(wedding["total_budget"]) - float(exp["amt"])
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total Budget", f"₹{wedding['total_budget']:,.0f}")
    m2.metric("Expenses", f"₹{exp['amt']:,.0f}")
    m3.metric("Remaining", f"₹{rem:,.0f}")
    m4.metric("Pending Tasks", pending_t)
    m5, m6, m7 = st.columns(3)
    m5.metric("Invited Guests", gs["tot"])
    m6.metric("Confirmed RSVP", gs["conf"])
    m7.metric("Photos Uploaded", photo_c)
    st.subheader("Upcoming Events")
    st.dataframe([dict(r) for r in events], use_container_width=True)
    st.subheader("Vendor Payment Status")
    st.dataframe([dict(r) for r in vendors], use_container_width=True)

elif page == "AI Assistant":
    st.header("🤖 ShaadiMitra AI Assistant (Hindi / English)")
    q = st.text_input("Ask anything", placeholder="500 guests ke liye kitna khana chahiye? / How should we split budget?")
    if st.button("Ask AI") and q.strip():
        st.markdown(ask_assistant(wid, q))

elif page == "Guests & Check-in":
    st.header("👥 Guests & QR Check-In")
    if role == "admin":
        with st.form("add_guest"):
            name = st.text_input("Guest Name")
            fam = st.text_input("Family Group")
            phone = st.text_input("Phone")
            adults = st.number_input("Adults", min_value=1, value=2)
            kids = st.number_input("Children", min_value=0, value=0)
            rsvp = st.selectbox("RSVP", ["Pending", "Confirmed", "Declined"])
            if st.form_submit_button("Add Guest") and name.strip():
                with get_conn() as conn:
                    conn.execute(
                        "INSERT INTO guests (wedding_id,full_name,family_group,phone,adults,children,invite_status,rsvp_status,checkin_token) VALUES (?,?,?,?,?,?,'Sent',?,?)",
                        (wid, name.strip(), fam.strip(), phone.strip(), adults, kids, rsvp, uuid.uuid4().hex[:10]),
                    )
                st.rerun()
    with get_conn() as conn:
        guests = conn.execute("SELECT * FROM guests WHERE wedding_id=? ORDER BY id DESC", (wid,)).fetchall()
    st.dataframe([dict(g) for g in guests], use_container_width=True)
    token = st.text_input("Check-In Token")
    if st.button("Check In Guest") and token.strip():
        with get_conn() as conn:
            cur = conn.execute("UPDATE guests SET checked_in=1 WHERE wedding_id=? AND checkin_token=?", (wid, token.strip()))
        st.success("Checked in!" if cur.rowcount else "Token not found.")

elif page == "Budget & Vendors":
    st.header("💰 Budget & Vendors")
    with get_conn() as conn:
        vendors = conn.execute("SELECT * FROM vendors WHERE wedding_id=?", (wid,)).fetchall()
        expenses = conn.execute("SELECT * FROM expenses WHERE wedding_id=?", (wid,)).fetchall()
    st.subheader("Suggested Budget Split")
    st.json(budget_split(float(wedding["total_budget"])))
    st.subheader("Vendors")
    st.dataframe([dict(v) for v in vendors], use_container_width=True)
    st.subheader("Expenses")
    st.dataframe([dict(e) for e in expenses], use_container_width=True)
    if expenses:
        st.download_button("Export Expenses (Excel)", data=expenses_to_xlsx(expenses), file_name=f"{wid}_expenses.xlsx")

elif page == "Catering Calc":
    st.header("🍽️ Food & Catering Calculator")
    guests = st.number_input("Guest Count", min_value=10, max_value=5000, value=500, step=10)
    menu = st.selectbox("Menu", ["veg", "non-veg"])
    margin = st.slider("Safety Margin (%)", 0, 30, 10)
    plate = st.number_input("Cost per Plate (INR)", min_value=200, max_value=10000, value=850, step=50)
    est = calc_catering(guests, menu, margin, plate)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Effective Plates", est.effective_guests)
    c2.metric("Rice (kg)", est.rice_kg)
    c3.metric("Flour (kg)", est.flour_kg)
    c4.metric("Est. Cost", f"₹{est.cost_inr:,.0f}")

elif page == "Events & Invites":
    st.header("📅 Event Scheduler & Digital Invites")
    with get_conn() as conn:
        events = conn.execute("SELECT * FROM events WHERE wedding_id=? ORDER BY event_date ASC", (wid,)).fetchall()
    st.dataframe([dict(e) for e in events], use_container_width=True)
    msg = f"Namaste! You are invited to {wedding['title']} on {wedding['wedding_date']} in {wedding['city']}."
    st.link_button("Share Invite on WhatsApp", whatsapp_url(msg))

elif page == "Tasks & Backup":
    st.header("✅ Tasks & Database Backup")
    if role == "admin":
        with st.form("add_task"):
            t = st.text_input("Task Title")
            who = st.text_input("Assigned To")
            due = st.text_input("Due Date (YYYY-MM-DD)", value="2027-02-10")
            pr = st.selectbox("Priority", ["Normal", "High", "Urgent"])
            if st.form_submit_button("Add Task") and t.strip():
                with get_conn() as conn:
                    conn.execute("INSERT INTO tasks (wedding_id,title,assigned_to,due_date,priority,status) VALUES (?,?,?,?,?,'Pending')", (wid, t, who, due, pr))
                st.rerun()
    with get_conn() as conn:
        tasks = conn.execute("SELECT * FROM tasks WHERE wedding_id=? ORDER BY id DESC", (wid,)).fetchall()
    st.dataframe([dict(t) for t in tasks], use_container_width=True)
    if role == "admin" and st.button("Create SQLite Backup"):
        dest = Path("backups") / f"shaadimitra_backup_{uuid.uuid4().hex[:8]}.db"
        shutil.copy2(DB_PATH, dest)
        st.success(f"Backup saved: {dest}")
