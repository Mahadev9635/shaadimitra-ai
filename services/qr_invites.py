import io, urllib.parse
import qrcode

def qr_png(url: str) -> bytes:
    img = qrcode.make(url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()

def whatsapp_url(msg: str) -> str:
    return f"https://wa.me/?text={urllib.parse.quote(msg)}"
