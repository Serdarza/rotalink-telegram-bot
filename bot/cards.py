"""Rakip gönderisi kartı: tam açıklama + reklam/anahtar kelime etiketleri + üret butonu."""
import json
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
    kw = comment_keyword(p.get("caption"))  # varsa yorumlar kampanyayla şişmiştir
    if kw:
        tags.append(f"🔑 Yorum kelimesi: {kw}")
    head = (f"{'#' + str(rank) + ' · ' if rank else ''}@{p['sayfa']} · "
            f"{FORMAT.get(p.get('media_product_type') or p.get('media_type'), '📌')} · {t.day} {AYLAR[t.month - 1]}\n"
            f"❤️ {fmt_n(p.get('like_count')) if p.get('like_count') is not None else 'gizli'}   💬 {fmt_n(p.get('comments_count'))}"
            + (" (yorum kampanyası)" if kw else ""))
    stats = []
    if p.get("kat"):
        stats.append(f"🚀 normalinin {p['kat']:.1f}×")
    if p.get("oran"):
        stats.append(f"📈 %{p['oran']:.2f} etkileşim")
    if (p.get("ivme") or 0) >= 1:
        stats.append(f"⚡ saatte +{fmt_n(round(p['ivme']))} ❤️")
    if stats:
        head += "\n" + " · ".join(stats)
    if tags:
        head += "\n" + " · ".join(tags)
    return head


def register(st, p):
    """Kartı istek üretimi için durum dosyasına kaydeder (son 80 kart)."""
    if st is None:
        return
    cards = st.setdefault("cards", {})
    cards[p["id"]] = {k: p.get(k) for k in ("sayfa", "caption", "permalink", "like_count", "comments_count",
                                             "timestamp", "media_product_type", "media_type", "thumbnail_url",
                                             "media_url")}
    imgs = [c.get("media_url") for c in (p.get("children") or {}).get("data", [])
            if c.get("media_url") and c.get("media_type") != "VIDEO"]
    if imgs:  # kaydırmalı gönderinin görselleri (içerik üretilirken okunur)
        cards[p["id"]]["images"] = imgs[:6]
    for k in list(cards)[:-80]:
        cards.pop(k)


def send_card(p, rank=None, prefix="", st=None):
    """Kart: başlık + tam açıklama + link (kapak görseli yok, link önizlemesi kapalı)."""
    head = (prefix + "\n" if prefix else "") + _header(p, rank)
    link = f"\n🔗 {p['permalink']}"
    cap = (p.get("caption") or "").strip()
    room = 4000 - len(head) - len(link) - 4
    body = cap if len(cap) <= room else cap[:room - 1].rstrip() + "…"
    register(st, p)
    rows = []
    if p.get("permalink"):
        rows.append([{"text": "📲 Instagram'da aç", "url": p["permalink"]}])
    rows.append([{"text": "✍️ Rotalink için üret", "callback_data": f"gen:{p['id']}"}])
    kb = json.dumps({"inline_keyboard": rows})
    tg("sendMessage", {"chat_id": TG_CHAT_ID, "text": f"{head}\n\n{body}{link}" if body else head + link,
                       "reply_markup": kb, "disable_web_page_preview": "true"})
