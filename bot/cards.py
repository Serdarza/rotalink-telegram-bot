"""Rakip gönderisi kartı: kapak görseli + tam açıklama + reklam/anahtar kelime etiketleri."""
import re

from common import TR, fmt_n, parse_ts, send, tg, TG_CHAT_ID

AYLAR = ["Oca", "Şub", "Mar", "Nis", "May", "Haz", "Tem", "Ağu", "Eyl", "Eki", "Kas", "Ara"]
FORMAT = {"REELS": "🎬 Reels", "FEED": "🖼 Gönderi", "IMAGE": "🖼 Görsel", "CAROUSEL_ALBUM": "🗂 Kaydırmalı",
          "VIDEO": "🎬 Video", "STORY": "📱 Hikâye"}
REKLAM = re.compile(r"#reklam|\breklam\b|i[şs] ?birli[ğg]i|#ad\b|sponsor", re.I)
UPPER = "A-ZÇĞİÖŞÜ0-9"
KEY_PATTERNS = [
    re.compile(rf"yorum\w*\s+[\"“”'‘’]?([{UPPER}]{{3,}})[\"“”'‘’]?\s+yaz"),
    re.compile(rf"[\"“”'‘’]([{UPPER}]{{3,}})[\"“”'‘’]\s+(?:yaz|yorum)"),
    re.compile(rf"\b([{UPPER}]{{3,}})\s+yazan"),
]


def is_ad(caption):
    return bool(REKLAM.search(caption or ""))


def comment_keyword(caption):
    for p in KEY_PATTERNS:
        m = p.search(caption or "")
        if m:
            return m.group(1)
    return None


def _header(p, rank=None):
    t = parse_ts(p["timestamp"]).astimezone(TR)
    tags = []
    if is_ad(p.get("caption")):
        tags.append("🏷 REKLAM")
    kw = comment_keyword(p.get("caption"))
    if kw:
        tags.append(f"🔑 Yorum kelimesi: {kw}")
    head = (f"{'#' + str(rank) + ' · ' if rank else ''}@{p['sayfa']} · "
            f"{FORMAT.get(p.get('media_product_type') or p.get('media_type'), '📌')} · {t.day} {AYLAR[t.month - 1]}\n"
            f"❤️ {fmt_n(p.get('like_count'))}   💬 {fmt_n(p.get('comments_count'))}")
    if p.get("kat"):
        head += f"   🚀 normalinin {p['kat']:.1f} katı"
    if tags:
        head += "\n" + " · ".join(tags)
    return head


def send_card(p, rank=None, prefix=""):
    """Kapak görseli + başlık + tam açıklama (Telegram 1024 karakter sınırına sığdırır)."""
    head = (prefix + "\n" if prefix else "") + _header(p, rank)
    link = f"\n🔗 {p['permalink']}"
    cap = (p.get("caption") or "").strip()
    room = 1024 - len(head) - len(link) - 4
    body = cap if len(cap) <= room else cap[:max(room - 1, 0)].rstrip() + "…"
    text = f"{head}\n\n{body}{link}" if body else head + link
    img = p.get("thumbnail_url") or p.get("media_url")
    if img:
        r = tg("sendPhoto", {"chat_id": TG_CHAT_ID, "photo": img, "caption": text})
        if r:
            if len(cap) > room:  # açıklamanın tamamı ayrı mesajda
                send("📝 Açıklamanın tamamı:\n\n" + cap)
            return
    full = f"{head}\n\n{cap}{link}"
    send(full)
