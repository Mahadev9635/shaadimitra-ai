
def ensure_shoot_date_column(conn):
    try:
        try:
            maybe_restore_supabase(conn, globals().get('DEFAULT_WEDDING_ID', 'default'))
        except Exception:
            pass
        cols = [r[1] for r in conn.execute("PRAGMA table_info(photographer_shoots)").fetchall()]
        if cols and "event_date" not in cols:
            conn.execute("ALTER TABLE photographer_shoots ADD COLUMN event_date TEXT DEFAULT ''")
        pcols = [r[1] for r in conn.execute("PRAGMA table_info(photos)").fetchall()]
        if pcols and "event_date" not in pcols:
            conn.execute("ALTER TABLE photos ADD COLUMN event_date TEXT DEFAULT ''")
    except Exception:
        pass

def render_guest_location_date_filter(wid):
    shoots = []
    try:
        with get_conn() as conn:
            ensure_photographer_shoots_table(conn)
            ensure_shoot_date_column(conn)
            rows = conn.execute(
                """
                SELECT DISTINCT shoot_slug, shoot_name, venue, COALESCE(event_date, '') AS event_date
                FROM photographer_shoots
                WHERE base_wedding_id=?
                ORDER BY id DESC
                """,
                (str(wid),),
            ).fetchall()
            shoots = [
                dict(r) if hasattr(r, "keys") else {
                    "shoot_slug": r[0], "shoot_name": r[1], "venue": r[2], "event_date": r[3]
                }
                for r in rows
            ]
    except Exception:
        pass

    if not shoots:
        return None, None

    st.subheader("Select Your Function Location & Date")
    loc_options = {}
    for s in shoots:
        label = f"{s['shoot_name']} ? {s['venue']}" if s.get("venue") else s["shoot_name"]
        loc_options[s["shoot_slug"]] = label

    sel_slug = st.selectbox(
        "Location / Function",
        list(loc_options.keys()),
        format_func=lambda k: loc_options[k],
        key="guest_selected_shoot_slug",
    )
    dates = sorted({s["event_date"] for s in shoots if s["shoot_slug"] == sel_slug and s.get("event_date")})
    sel_date = None
    if dates:
        sel_date = st.selectbox("Function Date", ["All Dates"] + dates, key="guest_selected_date")
        if sel_date == "All Dates":
            sel_date = None

    st.session_state["guest_active_shoot_slug"] = sel_slug
    st.session_state["guest_active_event_date"] = sel_date or ""
    return sel_slug, sel_date



def maybe_restore_supabase(conn, wedding_id="default"):
    try:
        import streamlit as st
        wid = str(wedding_id or globals().get("DEFAULT_WEDDING_ID") or "default")
        flag = f"_shaadimitra_restored_{wid}"
        if st.session_state.get(flag):
            return
        restore_supabase_state(conn, wid)
        conn.commit()
        st.session_state[flag] = True
    except Exception:
        pass

def ensure_photographer_shoots_table(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS photographer_shoots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            base_wedding_id TEXT NOT NULL,
            owner_id INTEGER NOT NULL,
            shoot_slug TEXT NOT NULL,
            shoot_name TEXT NOT NULL,
            venue TEXT DEFAULT '',
            event_name TEXT DEFAULT 'Wedding',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(base_wedding_id, owner_id, shoot_slug)
        )
    """)


def get_active_shoot_scope(wid, uid):
    slug = st.session_state.get("active_shoot_slug")
    try:
        with get_conn() as conn:
            ensure_photographer_shoots_table(conn)
            cols = [r[1] for r in conn.execute("PRAGMA table_info(photos)").fetchall()]
            if cols and "shoot_slug" not in cols:
                conn.execute("ALTER TABLE photos ADD COLUMN shoot_slug TEXT DEFAULT ''")
            if not slug:
                row = conn.execute(
                    "SELECT shoot_slug FROM photographer_shoots WHERE base_wedding_id=? AND owner_id=? ORDER BY id DESC LIMIT 1",
                    (str(wid), int(uid)),
                ).fetchone()
                if row:
                    slug = row[0] if not hasattr(row, "keys") else row["shoot_slug"]
                    st.session_state["active_shoot_slug"] = slug
    except Exception:
        pass
    slug = (slug or "default").strip()
    scoped_wid = f"{wid}__{uid}__{slug}"
    return slug, scoped_wid




def get_supabase_creds():
    import os
    url = os.getenv("SUPABASE_URL", "")
    secret_key = (
        os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
        or os.getenv("SUPABASE_SECRET_KEY", "")
    )
    anon_key = (
        os.getenv("SUPABASE_ANON_KEY", "")
        or os.getenv("SUPABASE_PUBLISHABLE_KEY", "")
    )
    try:
        if "st" in globals() and hasattr(st, "secrets"):
            url = url or st.secrets.get("SUPABASE_URL", "")
            secret_key = (
                secret_key
                or st.secrets.get("SUPABASE_SERVICE_ROLE_KEY", "")
                or st.secrets.get("SUPABASE_SECRET_KEY", "")
            )
            anon_key = (
                anon_key
                or st.secrets.get("SUPABASE_ANON_KEY", "")
                or st.secrets.get("SUPABASE_PUBLISHABLE_KEY", "")
            )
    except Exception:
        pass
    key = str(secret_key or "").strip()
    auth_mode = "service_role" if key else "anon_blocked"
    if not key and str(anon_key or "").strip():
        auth_mode = "anon_readonly"
    return str(url).rstrip("/"), key, auth_mode




def restore_supabase_state(conn, wedding_id):
    import json, urllib.request, urllib.parse
    url, key, auth_mode = get_supabase_creds()
    if not url or not key or auth_mode != "service_role":
        return
    headers = {"apikey": key, "Authorization": f"Bearer {key}"}
    try:
        q = urllib.parse.urlencode({"wedding_id": f"eq.{wedding_id}", "select": "*"})
        req = urllib.request.Request(f"{url}/rest/v1/users?{q}", headers=headers)
        with urllib.request.urlopen(req, timeout=8) as resp:
            users = json.loads(resp.read().decode("utf-8"))
        for u in users:
            conn.execute(
                """
                INSERT OR IGNORE INTO users (wedding_id,email,name,role,password_hash)
                VALUES (?,?,?,?,?)
                """,
                (
                    str(u.get("wedding_id", wedding_id)),
                    str(u.get("email", "")).strip().lower(),
                    str(u.get("name", "")).strip(),
                    str(u.get("role", "photographer")).strip(),
                    str(u.get("password_hash", "")),
                ),
            )
    except Exception:
        pass

    try:
        ensure_photographer_shoots_table(conn)
        q2 = urllib.parse.urlencode({"base_wedding_id": f"eq.{wedding_id}", "select": "*"})
        req2 = urllib.request.Request(f"{url}/rest/v1/photographer_shoots?{q2}", headers=headers)
        with urllib.request.urlopen(req2, timeout=8) as resp2:
            shoots = json.loads(resp2.read().decode("utf-8"))
        for s in shoots:
            conn.execute(
                """
                INSERT OR IGNORE INTO photographer_shoots
                (base_wedding_id, owner_id, shoot_slug, shoot_name, venue, event_name)
                VALUES (?,?,?,?,?,?)
                """,
                (
                    str(s.get("base_wedding_id", wedding_id)),
                    int(s.get("owner_id", 0) or 0),
                    str(s.get("shoot_slug", "default_shoot")),
                    str(s.get("shoot_name", "Default Shoot")),
                    str(s.get("venue", "")),
                    str(s.get("event_name", "Wedding")),
                ),
            )
    except Exception:
        pass

def fetch_users_from_supabase(wedding_id):
    import json, urllib.request, urllib.parse
    url, key, auth_mode = get_supabase_creds()
    if not url or not key or auth_mode != "service_role":
        return []
    q = urllib.parse.urlencode({"wedding_id": f"eq.{wedding_id}", "select": "*"})
    req = urllib.request.Request(
        f"{url}/rest/v1/users?{q}",
        headers={"apikey": key, "Authorization": f"Bearer {key}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return []

def sync_shoot_to_supabase(row: dict):
    ok, _ = save_state_to_gist(shoots=[dict(row)])
    return ok

def save_state_to_gist(users=None, shoots=None):
    import json, urllib.request, os
    gist_id = os.getenv("GITHUB_GIST_ID", "")
    token = os.getenv("GITHUB_GIST_TOKEN", "")
    try:
        if "st" in globals() and hasattr(st, "secrets"):
            gist_id = gist_id or st.secrets.get("GITHUB_GIST_ID", "")
            token = token or st.secrets.get("GITHUB_GIST_TOKEN", "")
    except Exception:
        pass
    if not gist_id or not token:
        return False, "Missing GITHUB_GIST_ID or GITHUB_GIST_TOKEN"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "shaadimitra-ai",
    }
    state = {"users": [], "shoots": []}
    try:
        get_req = urllib.request.Request(f"https://api.github.com/gists/{gist_id}", headers=headers)
        with urllib.request.urlopen(get_req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        files = data.get("files") or {}
        fobj = files.get("shaadimitra_state.json") or next(iter(files.values()), None)
        if fobj and fobj.get("content"):
            loaded = json.loads(fobj["content"])
            state["users"] = list(loaded.get("users", []))
            state["shoots"] = list(loaded.get("shoots", []))
    except Exception:
        pass

    if users:
        by_email = {str(u.get("email", "")).strip().lower(): u for u in state["users"]}
        for u in users:
            em = str(u.get("email", "")).strip().lower()
            if em:
                by_email[em] = u
        state["users"] = list(by_email.values())

    if shoots:
        by_slug = {
            (str(s.get("base_wedding_id", "")), str(s.get("shoot_slug", ""))): s
            for s in state["shoots"]
        }
        for s in shoots:
            key = (str(s.get("base_wedding_id", "")), str(s.get("shoot_slug", "")))
            by_slug[key] = s
        state["shoots"] = list(by_slug.values())

    payload = json.dumps({
        "files": {
            "shaadimitra_state.json": {
                "content": json.dumps(state, indent=2)
            }
        }
    }).encode("utf-8")
    patch_req = urllib.request.Request(
        f"https://api.github.com/gists/{gist_id}",
        data=payload,
        method="PATCH",
        headers=headers,
    )
    try:
        with urllib.request.urlopen(patch_req, timeout=8) as resp:
            return 200 <= resp.status < 300, f"Gist HTTP {resp.status}"
    except Exception as exc:
        return False, str(exc)

def sync_user_to_supabase(wedding_id, email, name, role, password_hash):
    row = {
        "wedding_id": str(wedding_id),
        "email": str(email).strip().lower(),
        "name": str(name).strip(),
        "role": str(role).strip(),
        "password_hash": str(password_hash),
    }
    return save_state_to_gist(users=[row])

def shaadimitra_persistence_status():
    import os
    has_supabase = bool(os.getenv("SUPABASE_URL") or os.getenv("DATABASE_URL"))
    try:
        if "st" in globals() and hasattr(st, "secrets"):
            has_supabase = has_supabase or bool(st.secrets.get("SUPABASE_URL") or st.secrets.get("DATABASE_URL"))
    except Exception:
        pass
    return has_supabase

def get_strict_shoot_context(conn, wid, uid, events):
    ensure_photographer_shoots_table(conn)
    try:
        cols = [r[1] for r in conn.execute("PRAGMA table_info(photos)").fetchall()]
        if cols:
            if "shoot_slug" not in cols:
                conn.execute("ALTER TABLE photos ADD COLUMN shoot_slug TEXT DEFAULT 'default'")
            if "shoot_name" not in cols:
                conn.execute("ALTER TABLE photos ADD COLUMN shoot_name TEXT DEFAULT 'Default Shoot'")
            if "venue" not in cols:
                conn.execute("ALTER TABLE photos ADD COLUMN venue TEXT DEFAULT ''")
    except Exception:
        pass

    rows = conn.execute(
        """
        SELECT shoot_slug, shoot_name, venue, event_name
        FROM photographer_shoots
        WHERE base_wedding_id=? AND owner_id=?
        ORDER BY id DESC
        """,
        (str(wid), int(uid)),
    ).fetchall()
    shoots = [
        dict(r) if hasattr(r, "keys") else {
            "shoot_slug": r[0], "shoot_name": r[1], "venue": r[2], "event_name": r[3]
        }
        for r in rows
    ]
    if not shoots:
        default_slug = "default_shoot"
        conn.execute(
            """
            INSERT OR IGNORE INTO photographer_shoots
            (base_wedding_id, owner_id, shoot_slug, shoot_name, venue, event_name)
            VALUES (?,?,?,?,?,?)
            """,
            (str(wid), int(uid), default_slug, "Default Shoot", "", events[0] if events else "Wedding"),
        )
        shoots = [{
            "shoot_slug": default_slug,
            "shoot_name": "Default Shoot",
            "venue": "",
            "event_name": events[0] if events else "Wedding",
        }]

    key = f"active_shoot_slug_{wid}_{uid}"
    slug = st.session_state.get(key)
    valid_slugs = [s["shoot_slug"] for s in shoots]
    if slug not in valid_slugs:
        slug = valid_slugs[0]
        st.session_state[key] = slug
    active = next(s for s in shoots if s["shoot_slug"] == slug)
    scoped_wid = f"{wid}__p{uid}__{active['shoot_slug']}"
    return active, shoots, scoped_wid

def fetch_shoot_photos(conn, wid, uid, shoot_slug):
    try:
        cols = [r[1] for r in conn.execute("PRAGMA table_info(photos)").fetchall()]
    except Exception:
        return []
    if not cols:
        return []
    if "shoot_slug" not in cols:
        try:
            conn.execute("ALTER TABLE photos ADD COLUMN shoot_slug TEXT DEFAULT 'default_shoot'")
            cols.append("shoot_slug")
        except Exception:
            pass

    clauses = []
    params = []
    if "owner_id" in cols and uid:
        clauses.append("owner_id=?")
        params.append(int(uid))
    if "shoot_slug" in cols and shoot_slug:
        clauses.append("COALESCE(shoot_slug, 'default_shoot')=?")
        params.append(str(shoot_slug))
    if not clauses and "wedding_id" in cols:
        clauses.append("wedding_id=?")
        params.append(str(wid))

    sql = "SELECT * FROM photos"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    if "id" in cols:
        sql += " ORDER BY id DESC"

    try:
        return conn.execute(sql, tuple(params)).fetchall()
    except Exception:
        try:
            return conn.execute("SELECT * FROM photos").fetchall()
        except Exception:
            return []

def render_photographer_shoot_manager(wid, uid, user_name, base_url, events):
    # PERSISTENCE_BANNER_SHOWN
    if not shaadimitra_persistence_status():
        st.warning("Ephemeral storage active: Streamlit Cloud reboot resets local SQLite/files. Configure Supabase/Postgres secrets for permanent data.")
    st.subheader("My Shoots & Locations")
    shoot_rows = []
    try:
        with get_conn() as conn:
            ensure_photographer_shoots_table(conn)
            rows = conn.execute(
                """
                SELECT id, shoot_slug, shoot_name, venue, event_name, created_at
                FROM photographer_shoots
                WHERE base_wedding_id=? AND owner_id=?
                ORDER BY id DESC
                """,
                (str(wid), int(uid)),
            ).fetchall()
            shoot_rows = [dict(r) if hasattr(r, "keys") else {
                "id": r[0], "shoot_slug": r[1], "shoot_name": r[2],
                "venue": r[3], "event_name": r[4], "created_at": r[5],
            } for r in rows]
    except Exception as err:
        st.warning(f"Shoot list unavailable: {err}")

    with st.form("add_photographer_shoot_form", clear_on_submit=True):
        c1, c2, c3 = st.columns([2, 2, 1])
        with c1:
            new_shoot_name = st.text_input("New Shoot / Identity Name (e.g. Verma-Wedding-2027)")
        with c2:
            new_venue = st.text_input("Location / Venue (e.g. Lawn A, Lucknow)")
        with c3:
            new_event = st.selectbox("Default Event", events if events else ["Wedding"])
        add_btn = st.form_submit_button("Add Shoot / Location")
        if add_btn:
            sname = new_shoot_name.strip()
            svenue = new_venue.strip()
            slug = "".join(c.lower() if c.isalnum() else "_" for c in sname).strip("_")
            if not sname or not slug:
                st.error("Shoot / Identity Name required.")
            else:
                try:
                    with get_conn() as conn:
                        ensure_photographer_shoots_table(conn)
                        conn.execute(
                            """
                            INSERT OR REPLACE INTO photographer_shoots
                            (base_wedding_id, owner_id, shoot_slug, shoot_name, venue, event_name)
                            VALUES (?,?,?,?,?,?)
                            """,
                            (str(wid), int(uid), slug, sname, svenue, new_event),
                        )
                    st.session_state["active_shoot_slug"] = slug
                    st.session_state["photo_shoot_label"] = sname
                    st.session_state["photo_shoot_venue"] = svenue
                    st.success(f"Added & selected: {sname} ({svenue or 'No venue'})")
                    st.rerun()
                except Exception as err:
                    st.error(f"Could not save shoot: {err}")

    options = {r["shoot_slug"]: f"{r['shoot_name']} ? {r['venue'] or 'No venue'} ({r['event_name']})" for r in shoot_rows}
    selected_slug = st.session_state.get("active_shoot_slug")
    if options:
        keys = list(options.keys())
        idx = keys.index(selected_slug) if selected_slug in keys else 0
        chosen_slug = st.selectbox("Active Shoot / Location", keys, index=idx, format_func=lambda k: options[k])
        st.session_state["active_shoot_slug"] = chosen_slug
        chosen_row = next((r for r in shoot_rows if r["shoot_slug"] == chosen_slug), shoot_rows[0])
        active_wid = f"{wid}__{uid}__{chosen_row['shoot_slug']}"
        st.session_state["active_shoot_wid"] = active_wid
        active_ev = chosen_row["event_name"] or (events[0] if events else "Wedding")
        shoot_qr = f"{base_url}/?{urllib.parse.urlencode({'w': active_wid, 'p': uid, 'ev': active_ev})}"
        st.caption(f"Isolated Scope: `{active_wid}` | Venue: `{chosen_row['venue'] or 'N/A'}`")
        st.code(shoot_qr, language=None)
        st.dataframe(
            [
                {
                    "Shoot Identity": r["shoot_name"],
                    "Location": r["venue"],
                    "Event": r["event_name"],
                    "Bucket Key": f"{wid}__{uid}__{r['shoot_slug']}",
                }
                for r in shoot_rows
            ],
            use_container_width=True,
        )
        return active_wid, chosen_row["shoot_name"], chosen_row["venue"]
    return str(wid), "", ""

import os
import json, os, socket, urllib.parse
from pathlib import Path
import streamlit as st
from auth.security import hash_secret, validate_upload, verify_secret
from database.db import get_conn, init_db
from services.face_match_onnx import engine_available, extract_embeddings_from_path, score_photo_rows
from services.qr_invites import qr_png
from storage.media_store import build_zip, save_photo

st.set_page_config(page_title="ShaadiMitra AI Face Gallery", page_icon="📸", layout="wide")
def get_secret_or_env(key: str, default: str = "") -> str:
    try:
        import streamlit as st
        if key in st.secrets:
            val = str(st.secrets[key]).strip()
            if val:
                return val
    except Exception:
        pass
    return os.getenv(key, default).strip()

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
        CREATE TABLE IF NOT EXISTS photo_owners (
            photo_id INTEGER PRIMARY KEY,
            wedding_id TEXT NOT NULL,
            owner_user_id INTEGER NOT NULL,
            event_name TEXT NOT NULL
        );
    """)
    w = conn.execute("SELECT id, title, gallery_code FROM weddings LIMIT 1").fetchone()
    if not w:
        wid = "wed_main_2027"
        conn.execute(
            "INSERT INTO weddings (id,title,bride_name,groom_name,wedding_date,city,total_budget,gallery_code,gallery_pin_hash) VALUES (?,?,?,?,?,?,?,?,?)",
            (wid, "Wedding Face Gallery", "Bride", "Groom", "2027-02-18", "India", 0, "FACE2027", hash_secret("1234")),
        )
        w = conn.execute("SELECT id, title, gallery_code FROM weddings WHERE id=?", (wid,)).fetchone()
    wid = w["id"]

    # Bootstrap admin ONLY if zero admin accounts exist yet (no hardcoded password in UI)
    admin_cnt = conn.execute("SELECT COUNT(*) AS c FROM users WHERE wedding_id=? AND role='admin'", (wid,)).fetchone()["c"]
    if admin_cnt == 0:
        boot_email = get_secret_or_env("BOOT_ADMIN_EMAIL", "superadmin@shaadimitra.in")
        boot_pass = get_secret_or_env("BOOT_ADMIN_PASS", "ChangeMe@123")
        conn.execute(
            "INSERT INTO users (wedding_id,email,name,role,password_hash) VALUES (?,?,?,?,?)",
            (wid, boot_email, "Super Admin", "admin", hash_secret(boot_pass)),
        )
    elif get_secret_or_env("FORCE_RESET_ADMIN", "") == "1":
        boot_email = get_secret_or_env("BOOT_ADMIN_EMAIL", "")
        boot_pass = get_secret_or_env("BOOT_ADMIN_PASS", "")
        if boot_email and boot_pass:
            cur = conn.execute(
                "UPDATE users SET email=?, password_hash=? WHERE wedding_id=? AND role='admin'",
                (boot_email, hash_secret(boot_pass), wid),
            )
            if cur.rowcount == 0:
                conn.execute(
                    "INSERT INTO users (wedding_id,email,name,role,password_hash) VALUES (?,?,?,?,?)",
                    (wid, boot_email, "Super Admin", "admin", hash_secret(boot_pass)),
                )

EVENTS = ["Haldi", "Mehendi", "Sangeet", "Baraat", "Wedding", "Reception"]
qp = st.query_params
qr_wid = qp.get("w") or wid
qr_pid_raw = qp.get("p")
qr_ev = qp.get("ev")
qr_pid = int(qr_pid_raw) if (qr_pid_raw and str(qr_pid_raw).isdigit()) else None

base_url = get_base_url()
params = {"w": qr_wid}
if qr_pid is not None:
    params["p"] = str(qr_pid)
if qr_ev:
    params["ev"] = qr_ev
qr_url = f"{base_url}/?{urllib.parse.urlencode(params)}"

st.markdown("""
<style>
.hero {background:linear-gradient(135deg,#3b0a14 0%,#8b1e2b 55%,#c59b27 100%);color:#fff;padding:16px 20px;border-radius:12px;margin-bottom:14px;}
</style>
<div class="hero"><h2>📸 AI Face Identity Wedding Gallery</h2><p>Har photographer ka data alag, har event/photographer ka alag QR — guest sirf us QR ke apne photos download karega.</p></div>
""", unsafe_allow_html=True)

for k, v in [("auth_user", None), ("matched_ids", None), ("debug_scores", []), ("selfie_nonce", 0)]:
    if k not in st.session_state:
        st.session_state[k] = v

mode = st.sidebar.radio("Mode", ["Guest (QR Selfie Match)", "Admin / Photographer Login"])
st.sidebar.markdown("---")
st.sidebar.image(qr_png(qr_url), caption="Active Gallery QR", width=160)
st.sidebar.caption(qr_url)

if mode == "Admin / Photographer Login":
    user = st.session_state.auth_user
    if not user:
        st.subheader("Sign In (Super Admin ya Photographer)")
        with st.form("login_form"):
            email = st.text_input("Email", value="")
            pwd = st.text_input("Password", type="password", value="")
            if st.form_submit_button("Login"):
                with get_conn() as conn:
                    u = conn.execute(
                        "SELECT id, wedding_id, email, name, role, password_hash FROM users WHERE wedding_id=? AND LOWER(email)=LOWER(?)",
                        (wid, email.strip()),
                    ).fetchone()
                if u and verify_secret(pwd, u["password_hash"]):
                    st.session_state.auth_user = dict(u)
                    st.rerun()
                else:
                    st.error("Invalid email or password.")

        with get_conn() as conn:
            photogs = conn.execute(
                "SELECT id, name, email FROM users WHERE wedding_id=? AND role='photographer' ORDER BY id DESC",
                (wid,),
            ).fetchall()
        for pg in photogs:
            pg_qr = f"{base_url}/?{urllib.parse.urlencode({'w': wid, 'p': pg['id']})}"
            st.write(f"- **{pg['name']}** (`{pg['email']}`, ID `{pg['id']}`) → QR: `{pg_qr}`")

        st.markdown("---")
        st.subheader("All Wedding Photos (Audit / Delete)")
        with get_conn() as conn:
            rows = conn.execute(
                """
                SELECT p.*, COALESCE(po.owner_user_id, 0) AS owner_user_id,
                       COALESCE(u.name, 'Unassigned') AS owner_name
                FROM photos p
                LEFT JOIN photo_owners po ON po.photo_id = p.id
                LEFT JOIN users u ON u.id = po.owner_user_id
                WHERE p.wedding_id=? ORDER BY p.id DESC
                """,
                (wid,),
            ).fetchall()
        for p in rows:
            c1, c2 = st.columns([4, 1])
            with c1:
                st.write(f"#{p['id']} | **{p['event_name']}** | Photographer: `{p['owner_name']}` | `{p['filename']}`")
            with c2:
                if st.button("Delete", key=f"adm_del_{p['id']}"):
                    delete_photo_record(p["id"], p["storage_key"], p["thumb_key"])
                    st.rerun()

    else:
        # Strict Photographer Isolation
        ev = st.selectbox("Event Album", EVENTS)
        _u = st.session_state.get('auth_user') or st.session_state.get('user') or {}
        uid = locals().get('uid') or st.session_state.get('uid') or (_u.get('id') if isinstance(_u, dict) else '') or ''
        my_ev_qr = f"{base_url}/?{urllib.parse.urlencode({'w': wid, 'p': uid, 'ev': ev})}"
        st.write(f"**Aapka Event QR Link ({ev}):** `{my_ev_qr}`")
        st.image(qr_png(my_ev_qr), caption=f"{user['name']} - {ev} QR", width=160)

        if not engine_available():
            st.warning("Face identity engine (`insightface` + `onnxruntime`) is not installed.")

        with st.expander("Super Admin: Add Photographer & Manage Shoots", expanded=True):
            _role = (user.get("role") if isinstance(user, dict) else getattr(user, "role", "")) or ""
            _uid = (user.get("id") if isinstance(user, dict) else getattr(user, "id", 0)) or 0
            if str(_role).lower() in ("admin", "super_admin", "superadmin"):
                with st.form("admin_add_photographer_form", clear_on_submit=True):
                    p_name = st.text_input("Photographer Name")
                    p_email = st.text_input("Photographer Email")
                    p_pass = st.text_input("Temporary Password (min 6 chars)", type="password")
                    if st.form_submit_button("Add Photographer"):
                        if p_name.strip() and "@" in p_email and len(p_pass.strip()) >= 6:
                            with get_conn() as conn:
                                conn.execute(
                                    "INSERT OR IGNORE INTO users (wedding_id,email,name,role,password_hash) VALUES (?,?,?,?,?)",
                                    (wid, p_email.strip().lower(), p_name.strip(), "photographer", hash_secret(p_pass.strip())),
                                )
                            st.success(f"Photographer added: {p_email.strip().lower()}")
                            st.rerun()
                        else:
                            st.warning("Name, valid email, aur min 6-char password zaroori hai.")
                with get_conn() as conn:
                    p_rows = conn.execute("SELECT id, name, email, role FROM users WHERE wedding_id=? ORDER BY id DESC", (wid,)).fetchall()
                if p_rows:
                    st.dataframe([dict(r) if hasattr(r, "keys") else {"id": r[0], "name": r[1], "email": r[2], "role": r[3]} for r in p_rows], use_container_width=True)
            if "render_photographer_shoot_manager" in globals():
                _m_wid, _m_name, _m_venue = render_photographer_shoot_manager(wid, _uid, user.get("name", "User") if isinstance(user, dict) else "User", base_url, EVENTS if "EVENTS" in globals() else ["Wedding"])
        is_couple = st.checkbox("Mark as Official Couple Photo (sirf aapke event/QR ke liye)")
        # STRICT_SHOOT_QR_PANEL
        _uid = int(user.get("id", 0) if isinstance(user, dict) else getattr(user, "id", 0) or 0)
        _evs = EVENTS if "EVENTS" in globals() else ["Haldi", "Mehndi", "Sangeet", "Wedding", "Reception"]
        with get_conn() as _conn:
            _active_shoot, _all_shoots, _scoped_wid = get_strict_shoot_context(_conn, wid, _uid, _evs)
            _shoot_photos = fetch_shoot_photos(_conn, wid, _uid, _active_shoot["shoot_slug"])
        _shoot_qr = f"{base_url}/?{urllib.parse.urlencode({'w': _scoped_wid, 'p': _uid, 'ev': _active_shoot['event_name'] or _evs[0]})}"
        st.info(f"Active Shoot: **{_active_shoot['shoot_name']}** | Location: **{_active_shoot['venue'] or 'N/A'}** | Photos in this shoot: **{len(_shoot_photos)}**")
        st.image(qr_png(_shoot_qr), caption=f"{_active_shoot['shoot_name']} QR", width=160)
        st.code(_shoot_qr, language=None)
        files = st.file_uploader("Upload photos (sirf aapke account me save honge)", type=["jpg", "jpeg", "png", "webp"], accept_multiple_files=True)
        if st.button("Upload & Index") and files:
            with get_conn() as conn:
                alb = conn.execute("SELECT id FROM albums WHERE wedding_id=? AND event_name=?", (wid, ev)).fetchone()
                if not alb:
                    conn.execute("INSERT INTO albums (wedding_id,event_name,title,is_private) VALUES (?,?,?,1)", (wid, ev, ev))
                    alb = conn.execute("SELECT id FROM albums WHERE wedding_id=? AND event_name=?", (wid, ev)).fetchone()
                if is_couple:
                    conn.execute(
                        """
                        UPDATE photo_faces SET is_couple_photo=0
                        WHERE photo_id IN (
                            SELECT po.photo_id FROM photo_owners po
                            WHERE po.wedding_id=? AND po.owner_user_id=? AND po.event_name=?
                        )
                        """,
                        (wid, uid, ev),
                    )
                for f in files:
                    raw = f.getvalue()
                    ok, msg = validate_upload(f.name, f.type or "image/jpeg", len(raw))
                    if not ok:
                        st.warning(f"{f.name}: {msg}")
                        continue
                    full_p, thumb_p, sz = save_photo(wid, ev, raw)
                    cur = conn.execute(
                        "INSERT INTO photos (wedding_id,album_id,event_name,filename,storage_key,thumb_key,mime_type,size_bytes,uploaded_by) VALUES (?,?,?,?,?,?,?,?,?)",
                        (wid, alb["id"], ev, f.name, full_p, thumb_p, f.type or "image/jpeg", sz, user["email"]),
                    )
                    pid = cur.lastrowid
                    conn.execute(
                        "INSERT OR REPLACE INTO photo_owners (photo_id,wedding_id,owner_user_id,event_name) VALUES (?,?,?,?)",
                        (pid, wid, uid, ev),
                    )
                    embs = extract_embeddings_from_path(full_p)
                    conn.execute(
                        "INSERT OR REPLACE INTO photo_faces (photo_id,wedding_id,embeddings_json,is_couple_photo) VALUES (?,?,?,?)",
                        (pid, wid, json.dumps(embs), 1 if is_couple else 0),
                    )
            st.success("Uploaded to your private photographer bucket.")
            st.rerun()

        st.markdown("---")
        st.subheader("Meri Uploaded Photos (Sirf Aapko Dikhengi)")
        with get_conn() as conn:
            my_rows = conn.execute(
                """
                SELECT p.*, COALESCE(pf.embeddings_json, '[]') AS embeddings_json,
                       COALESCE(pf.is_couple_photo, 0) AS is_couple_photo
                FROM photos p
                JOIN photo_owners po ON po.photo_id = p.id
                LEFT JOIN photo_faces pf ON pf.photo_id = p.id
                WHERE p.wedding_id=? AND po.owner_user_id=?
                ORDER BY p.id DESC
                """,
                (wid, uid),
            ).fetchall()
        if my_rows:
            cols = st.columns(3)
            for i, p in enumerate(my_rows):
                with cols[i % 3]:
                    img_p = p["thumb_key"] if p["thumb_key"] and Path(p["thumb_key"]).exists() else p["storage_key"]
                    if Path(img_p).exists():
                        st.image(img_p, use_container_width=True)
                    face_cnt = len(json.loads(p["embeddings_json"] or "[]"))
                    st.caption(f"**{p['event_name']}** — {p['filename']} ({face_cnt} faces)" + (" | 💑 Couple" if p["is_couple_photo"] else ""))
                    b1, b2 = st.columns(2)
                    with b1:
                        if st.button("Set Couple", key=f"my_cp_{p['id']}"):
                            with get_conn() as conn:
                                conn.execute(
                                    """
                                    UPDATE photo_faces SET is_couple_photo=0
                                    WHERE photo_id IN (
                                        SELECT photo_id FROM photo_owners
                                        WHERE wedding_id=? AND owner_user_id=? AND event_name=?
                                    )
                                    """,
                                    (wid, uid, p["event_name"]),
                                )
                                conn.execute(
                                    "INSERT INTO photo_faces (photo_id,wedding_id,embeddings_json,is_couple_photo) VALUES (?,?,?,1) "
                                    "ON CONFLICT(photo_id) DO UPDATE SET is_couple_photo=1",
                                    (p["id"], wid, p["embeddings_json"] or "[]"),
                                )
                            st.rerun()
                    with b2:
                        if st.button("Delete", key=f"my_del_{p['id']}"):
                            delete_photo_record(p["id"], p["storage_key"], p["thumb_key"])
                            st.rerun()
        else:
            st.info("Aapne abhi koi photo upload nahi ki hai.")

else:
    scope_txt = []
    if qr_pid is not None:
        scope_txt.append(f"Photographer #{qr_pid}")
    if qr_ev:
        scope_txt.append(f"Event: {qr_ev}")
    if scope_txt:
        st.info("Scoped QR Active — sirf is QR ke photos match honge: **" + " | ".join(scope_txt) + "**")

    top_l, top_r = st.columns([2, 1])
    with top_l:
        consent = st.checkbox("I give explicit consent to match my selfie in this session only.")
        selfie = st.file_uploader("Apni selfie upload karein", type=["jpg", "jpeg", "png", "webp"], key=f"selfie_{st.session_state.selfie_nonce}")
        threshold = st.slider("Match Strictness", min_value=0.30, max_value=0.75, value=0.45, step=0.05)
    with top_r:
        st.image(qr_png(qr_url), caption="Scan QR", width=165)
        st.caption(qr_url)

    where_sql = ["pf.wedding_id=?"]
    where_args = [qr_wid]
    if qr_pid is not None:
        where_sql.append("po.owner_user_id=?")
        where_args.append(qr_pid)
    if qr_ev:
        where_sql.append("p.event_name=?")
        where_args.append(qr_ev)
    where_clause = " AND ".join(where_sql)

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
                            f"""
                            SELECT pf.photo_id, pf.embeddings_json, p.filename, p.event_name
                            FROM photo_faces pf
                            JOIN photos p ON p.id = pf.photo_id
                            LEFT JOIN photo_owners po ON po.photo_id = p.id
                            WHERE {where_clause}
                            """,
                            tuple(where_args),
                        ).fetchall()
                    ]
                with st.spinner("Matching your face..."):
                    scored = score_photo_rows(selfie.getvalue(), rows, threshold=threshold)
                    st.session_state.debug_scores = scored
                    st.session_state.matched_ids = [int(r["photo_id"]) for r in scored if r["matched"]]
                st.rerun()
    with c2:
        if st.button("Clear Selfie & Reset"):
            st.session_state.matched_ids = None
            st.session_state.debug_scores = []
            st.session_state.selfie_nonce += 1
            st.rerun()

    with get_conn() as conn:
        couple = conn.execute(
            f"""
            SELECT p.* FROM photos p
            JOIN photo_faces pf ON pf.photo_id = p.id
            LEFT JOIN photo_owners po ON po.photo_id = p.id
            WHERE {where_clause} AND pf.is_couple_photo=1
            ORDER BY p.id DESC LIMIT 1
            """,
            tuple(where_args),
        ).fetchone()

    if couple and Path(couple["storage_key"]).exists():
        st.subheader("💑 Official Couple Photo (Is QR / Event Ke Liye)")
        st.image(couple["storage_key"], width=320)
        with open(couple["storage_key"], "rb") as fh:
            st.download_button("Download Couple Photo", fh.read(), file_name=couple["filename"], key="dl_couple")

    auth_u = st.session_state.get("auth_user")
    if auth_u and auth_u.get("role") == "admin" and st.session_state.get("debug_scores"):
        with st.expander("Admin Debug: Cosine Scores", expanded=False):
            st.dataframe(st.session_state["debug_scores"], use_container_width=True)

    st.subheader("🪪 Sirf Aapke Matching Photos")
    matched_ids = st.session_state.matched_ids
    if matched_ids is None:
        st.info("Selfie upload karke **Find My Photos** dabayein.")
    elif not matched_ids:
        st.info("Is QR/event ke andar aapke face se match karne wali koi photo nahi mili.")
    else:
        placeholders = ",".join("?" for _ in matched_ids)
        with get_conn() as conn:
            photos = conn.execute(
                f"SELECT * FROM photos WHERE wedding_id=? AND id IN ({placeholders}) ORDER BY id DESC",
                (qr_wid, *matched_ids),
            ).fetchall()
        valid_keys = [p["storage_key"] for p in photos if Path(p["storage_key"]).exists()]
        if valid_keys:
            st.download_button("⬇️ Download All My Photos (ZIP)", data=build_zip(valid_keys), file_name="my_event_photos.zip", mime="application/zip")
        cols = st.columns(3)
        for i, p in enumerate(photos):
            with cols[i % 3]:
                img_p = p["thumb_key"] if p["thumb_key"] and Path(p["thumb_key"]).exists() else p["storage_key"]
                if Path(img_p).exists():
                    st.image(img_p, caption=p["event_name"], use_container_width=True)
                if Path(p["storage_key"]).exists():
                    with open(p["storage_key"], "rb") as fh:
                        st.download_button("Download", fh.read(), file_name=p["filename"], key=f"dl_{p['id']}")
