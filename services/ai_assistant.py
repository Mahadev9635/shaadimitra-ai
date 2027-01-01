import re
from database.db import get_conn
from services.catering_calc import budget_split, calc_catering

def _is_hi(text: str) -> bool:
    return any("\u0900" <= c <= "\u097f" for c in text) or any(
        w in text.lower() for w in ["kitna", "kitne", "khana", "chawal", "budget", "kharcha", "baaki", "agla", "kaam"]
    )

def ask_assistant(wedding_id: str, prompt: str) -> str:
    q = prompt.lower().strip()
    hi = _is_hi(prompt)
    with get_conn() as conn:
        w = conn.execute("SELECT * FROM weddings WHERE id = ?", (wedding_id,)).fetchone()
        if not w:
            return "Wedding nahi mila." if hi else "Wedding not found."
        gs = conn.execute(
            "SELECT COALESCE(SUM(adults+children),0) AS tot, COALESCE(SUM(CASE WHEN rsvp_status='Confirmed' THEN adults+children ELSE 0 END),0) AS conf FROM guests WHERE wedding_id=?",
            (wedding_id,),
        ).fetchone()
        ex = conn.execute("SELECT COALESCE(SUM(amount),0) AS amt, COALESCE(SUM(paid_amount),0) AS paid FROM expenses WHERE wedding_id=?", (wedding_id,)).fetchone()
        tasks = conn.execute("SELECT title, priority, due_date FROM tasks WHERE wedding_id=? AND status!='Completed' LIMIT 5", (wedding_id,)).fetchall()
        ev = conn.execute("SELECT event_name, event_date, venue FROM events WHERE wedding_id=? ORDER BY event_date ASC LIMIT 1", (wedding_id,)).fetchone()
        vd = conn.execute("SELECT name, (quote_amount-advance_paid) AS due FROM vendors WHERE wedding_id=? AND (quote_amount-advance_paid)>0", (wedding_id,)).fetchall()

    if any(k in q for k in ["food", "catering", "khana", "rice", "chawal", "atta", "sabji", "500"]):
        m = re.search(r"\b(\d{2,5})\b", q.replace(",", ""))
        cnt = int(m.group(1)) if m else (gs["conf"] or gs["tot"] or 200)
        menu = "non-veg" if "non" in q else "veg"
        est = calc_catering(cnt, menu=menu)
        if hi:
            return f"**{cnt} mehmano ke liye ({menu.upper()}, {est.effective_guests} plates):** Chawal {est.rice_kg} kg, Atta {est.flour_kg} kg, Sabzi {est.veg_kg} kg, Paneer/Protein {est.protein_kg} kg, Oil {est.oil_l} L, Approx Cost ₹{est.cost_inr:,.0f}."
        return f"**For {cnt} guests ({menu.upper()}, {est.effective_guests} plates):** Rice {est.rice_kg} kg, Flour {est.flour_kg} kg, Veg {est.veg_kg} kg, Protein {est.protein_kg} kg, Oil {est.oil_l} L, Approx Cost ₹{est.cost_inr:,.0f}."

    if any(k in q for k in ["budget", "distribute", "kharcha", "baaki", "remaining"]):
        rem = float(w["total_budget"]) - float(ex["amt"])
        lines = "\n".join(f"- {k}: ₹{v:,.0f}" for k, v in budget_split(float(w["total_budget"])).items())
        return (f"**Budget:** ₹{w['total_budget']:,.0f} | **Spent:** ₹{ex['amt']:,.0f} | **Remaining:** ₹{rem:,.0f}\n{lines}")

    if any(k in q for k in ["pending", "task", "kaam", "baaki"]):
        if not tasks:
            return "Sab tasks complete hain." if hi else "All tasks complete."
        return "\n".join(f"- {t['title']} ({t['priority']}, Due: {t['due_date'] or 'TBD'})" for t in tasks)

    if any(k in q for k in ["next", "agla", "event"]):
        return f"**Next Event:** {ev['event_name']} on {ev['event_date']} at {ev['venue']}" if ev else "No events."

    if any(k in q for k in ["vendor", "payment", "due"]):
        return "\n".join(f"- {v['name']}: ₹{v['due']:,.0f} due" for v in vd) if vd else "No pending dues."

    return f"**{w['title']}** | Guests: {gs['tot']} (Confirmed: {gs['conf']}) | Remaining: ₹{float(w['total_budget'])-float(ex['amt']):,.0f} | Pending tasks: {len(tasks)}"
