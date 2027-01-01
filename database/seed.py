import uuid
from auth.security import hash_secret
from database.db import get_conn

EVENTS = ["Haldi", "Mehendi", "Sangeet", "Tilak", "Baraat", "Wedding Ceremony", "Reception"]

def seed_demo() -> None:
    wid = "wed_sharma_verma_2027"
    with get_conn() as conn:
        exists = conn.execute("SELECT id FROM weddings WHERE id = ?", (wid,)).fetchone()
        if exists:
            return
        conn.execute(
            "INSERT INTO weddings (id,title,bride_name,groom_name,wedding_date,city,total_budget,gallery_code,gallery_pin_hash) VALUES (?,?,?,?,?,?,?,?,?)",
            (wid, "Ananya & Rohan Wedding", "Ananya Sharma", "Rohan Verma", "2027-02-18", "Jaipur", 2500000, "SHAADI2027", hash_secret("1234")),
        )
        for email, name, role, pwd in [
            ("admin@shaadimitra.in", "Wedding Admin", "admin", "Admin@123"),
            ("photo@shaadimitra.in", "Studio Photographer", "photographer", "Photo@123"),
            ("guest@shaadimitra.in", "Family Guest", "guest", "Guest@123"),
        ]:
            conn.execute(
                "INSERT INTO users (wedding_id,email,name,role,password_hash) VALUES (?,?,?,?,?)",
                (wid, email, name, role, hash_secret(pwd)),
            )
        for ev in EVENTS:
            conn.execute("INSERT INTO albums (wedding_id,event_name,title,is_private) VALUES (?,?,?,1)", (wid, ev, f"{ev} Album"))
        schedule = [
            ("Haldi", "2027-02-17", "10:00 AM", "Courtyard Lawn", "Chacha Ji", "Marigold decor, turmeric bowls"),
            ("Mehendi", "2027-02-17", "04:00 PM", "Poolside Deck", "Didi", "Henna artists, seating"),
            ("Sangeet", "2027-02-17", "08:00 PM", "Grand Banquet", "Rohan", "Sound check, choreography"),
            ("Baraat", "2027-02-18", "05:00 PM", "Main Gate", "Papa", "Ghodi, band, safas"),
            ("Wedding Ceremony", "2027-02-18", "08:30 PM", "Mandap", "Pandit Ji", "Pheras, varmala"),
            ("Reception", "2027-02-19", "07:30 PM", "Royal Lawns", "Family Team", "Dinner buffet, photo booth"),
        ]
        for row in schedule:
            conn.execute("INSERT INTO events (wedding_id,event_name,event_date,start_time,venue,owner_name,checklist) VALUES (?,?,?,?,?,?,?)", (wid, *row))
        guests = [
            ("Rajesh Sharma", "Sharma Family", "9800000001", 4, 1, "Sent", "Confirmed"),
            ("Sunita Verma", "Verma Family", "9800000002", 3, 0, "Sent", "Confirmed"),
            ("Vikram Joshi", "Joshi Friends", "9800000003", 2, 0, "Sent", "Pending"),
        ]
        for g in guests:
            conn.execute(
                "INSERT INTO guests (wedding_id,full_name,family_group,phone,adults,children,invite_status,rsvp_status,checkin_token,checked_in) VALUES (?,?,?,?,?,?,?,?,?,0)",
                (wid, *g, uuid.uuid4().hex[:10]),
            )
        vendors = [
            ("Caterers", "Shahi Rasoi Caterers", "9811111111", 650000, 200000, "Booked", "Veg + Live Chaat"),
            ("Tent & Decor", "Rajwada Decor", "9822222222", 550000, 150000, "Booked", "Mandap & Floral"),
            ("Photographers", "FrameCraft Studio", "9833333333", 220000, 75000, "Booked", "Candid + Drone"),
            ("DJs", "Bassline Events", "9844444444", 90000, 30000, "Pending", "Sangeet night"),
        ]
        for v in vendors:
            conn.execute("INSERT INTO vendors (wedding_id,category,name,phone,quote_amount,advance_paid,status,notes) VALUES (?,?,?,?,?,?,?,?)", (wid, *v))
        for cat, title, amt, paid in [
            ("Catering & Food", "Caterer Advance", 650000, 200000),
            ("Venue & Decor", "Decor Advance", 550000, 150000),
            ("Photography & Video", "Photo Advance", 220000, 75000),
        ]:
            conn.execute("INSERT INTO expenses (wedding_id,category,title,amount,paid_amount) VALUES (?,?,?,?,?)", (wid, cat, title, amt, paid))
        for t, who, due, pr, st in [
            ("Finalize catering plate count", "Papa", "2027-02-05", "High", "Pending"),
            ("Print QR gallery standees", "Didi", "2027-02-10", "Urgent", "Pending"),
            ("Confirm Baraat ghodi & band", "Chacha Ji", "2027-02-12", "Normal", "Completed"),
        ]:
            conn.execute("INSERT INTO tasks (wedding_id,title,assigned_to,due_date,priority,status) VALUES (?,?,?,?,?,?)", (wid, t, who, due, pr, st))
