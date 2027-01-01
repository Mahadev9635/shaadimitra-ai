import io, openpyxl

def expenses_to_xlsx(rows) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Expenses"
    ws.append(["Category", "Title", "Amount", "Paid"])
    for r in rows:
        ws.append([r["category"], r["title"], r["amount"], r["paid_amount"]])
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.read()
