"""WhatsApp İş Birliği Link Üreticisi — Telegram'dan tek tıkla hazır wa.me bağlantısı üretir.

Kullanım:
- Telegram'dan «📲 WhatsApp» butonuna bas.
- Tesis adı ve telefon numarasını yaz (tek satır veya çok satırlı liste):
    Umut Termal 0532 123 45 67
    Kızılcahamam Termal | +90 533 987 65 43
- Bot her tesis için adı otomatik yerleştirilmiş tek tıkla açılan WhatsApp butonu gönderir.
"""
import re
from urllib.parse import quote

from common import now_tr, send

DEFAULT_TEMPLATE = """Merhaba *{tesis}* yetkilisi,

Türkiye genelinde tatil, gezi, yeme-içme ve tesis rehberi sunan *Rotalink* mobil uygulaması ile *aylık 8 milyon+ izlenmeye* ulaşan Instagram ve Facebook sayfalarımız adına yazıyorum.

Bölgenize seyahat ve ziyaret planlayan aileler ile gezginler için uygulamamızın *Kampanya & Fırsatlar* bölümünde seçkin işletmelere ve tesislere yer veriyoruz.

*Aylık sadece 1.000 TL* karşılığında işletmenizi:
✅ *Rotalink Kampanya & Fırsatlar* bölümünde yayınlıyoruz
✅ *Doğrudan WhatsApp, telefon, web/rezervasyon linki ve yol tarifi* butonlarıyla ekliyoruz
✅ *Instagram ve Facebook sayfalarımızdan paylaşım yaparak* aylık 8 milyon+ izlenen kitlemizle buluşturuyoruz

Uygulamamız ve hesaplarımız:
🌐 *Web:* https://rotalink.tr/
📸 *Instagram:* https://www.instagram.com/rotalink_tr/
📱 *Android:* https://play.google.com/store/apps/details?id=com.serdarza.rotalink&hl=tr
🍎 *iOS:* https://apps.apple.com/us/app/rotalink-kamu-misafirhaneleri/id6764678799

İş birliği düşünürseniz buradan dönüş yapabilirsiniz. İyi çalışmalar dilerim.

*Rotalink Ekibi*"""

PHONE_RE = re.compile(r"(\+?\s*(?:00)?\s*(?:90)?\s*0?\s*[1-9]\d[\d\s().-]{7,16}\d)")


def _cfg(st):
    c = st.setdefault("wa", {})
    c.setdefault("history", {})  # "905xxxxxxxxx" -> {"name": ..., "date": ...}
    return c


def normalize_tr_phone(raw):
    """Türkiye telefon numarasını wa.me formatına (905XXXXXXXXX) çevirir."""
    digits = re.sub(r"\D", "", str(raw or ""))
    if digits.startswith("00"):
        digits = digits[2:]
    if len(digits) == 10 and digits[0] in ("5", "2", "3", "4", "8"):
        digits = "90" + digits
    elif len(digits) == 11 and digits.startswith("0"):
        digits = "90" + digits[1:]
    if len(digits) < 11 or len(digits) > 15:
        return None
    return digits


def parse_entries(text):
    """Metindeki her satırdan (tesis_adi, phone_90) çiftlerini çıkarır."""
    entries = []
    errors = []
    for raw_line in str(text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        m = PHONE_RE.search(line)
        if not m:
            errors.append(line)
            continue
        phone = normalize_tr_phone(m.group(1))
        if not phone:
            errors.append(line)
            continue
        name = (line[: m.start()] + " " + line[m.end() :]).strip()
        name = re.sub(r"^[\s\-|:;,•*]+|[\s\-|:;,•*]+$", "", name).strip()
        if not name:
            name = "Değerli Tesis"
        entries.append((name, phone))
    return entries, errors


def build_message(template, tesis_name):
    if "{tesis}" in template:
        return template.replace("{tesis}", tesis_name)
    return f"Merhaba {tesis_name} yetkilisi,\n\n{template}"


def build_wa_url(phone, message):
    return f"https://wa.me/{phone}?text={quote(message, safe='')}"


def show_panel(st):
    c = _cfg(st)
    hist = c.get("history") or {}
    st["await"] = "wa_send"
    text = (
        "📲 WHATSAPP İŞ BİRLİĞİ LİNK ÜRETİCİ\n\n"
        f"• Kayıtlı tesis sayısı: {len(hist)}\n\n"
        "Şimdi tesis adı ve numarasını yaz (tek satır ya da alt alta liste):\n"
        "Örnek:\n"
        "Umut Termal 0532 123 45 67\n"
        "Kızılcahamam Termal - 0533 987 65 43\n\n"
        "Bot her tesis için tek dokunuşla WhatsApp'ı mesaj yazılı açan buton gönderecek."
    )
    buttons = [
        [
            {"text": "👁 Şablonu gör", "callback_data": "wa:tpl"},
            {"text": "✏️ Şablonu değiştir", "callback_data": "wa:edit"},
        ],
        [
            {"text": "📋 Son kayıtlar", "callback_data": "wa:hist"},
            {"text": "🔄 Varsayılan şablon", "callback_data": "wa:reset"},
        ],
    ]
    return send(text, buttons=buttons)


def on_entries_text(st, text):
    c = _cfg(st)
    entries, errors = parse_entries(text)
    if not entries:
        st["await"] = "wa_send"
        return send(
            "⚠️ Geçerli bir telefon numarası bulamadım.\n"
            "Örnek format: «Umut Termal 0532 123 45 67»"
        )

    hist = c.setdefault("history", {})
    tpl = c.get("template") or DEFAULT_TEMPLATE
    today = now_tr().strftime("%d.%m.%Y")

    # Telegram tek mesajda çok buton sınırına takılmamak için 8'erli gruplara böl
    chunk_size = 8
    for i in range(0, len(entries), chunk_size):
        chunk = entries[i : i + chunk_size]
        lines = ["📲 WhatsApp linkleri hazır (dokun → Gönder'e bas):"]
        buttons = []
        for name, phone in chunk:
            prev = hist.get(phone)
            msg = build_message(tpl, name)
            url = build_wa_url(phone, msg)
            warn = f" (⚠️ daha önce: {prev.get('date')})" if prev else ""
            lines.append(f"• {name} (+{phone}){warn}")
            buttons.append([{"text": f"📲 {name[:32]} — WhatsApp'ta Aç", "url": url}])
            hist[phone] = {"name": name, "date": today}
        send("\n".join(lines), buttons=buttons)

    if errors:
        send("⚠️ Numara okunamayan satırlar:\n" + "\n".join("• " + e[:80] for e in errors[:10]))


def on_template_text(st, text):
    c = _cfg(st)
    t = text.strip()
    if len(t) < 10:
        return send("⚠️ Şablon çok kısa, değiştirilmedi.")
    c["template"] = t
    return send(
        "✅ WhatsApp mesaj şablonu güncellendi.\n"
        "Tesis adının gelmesini istediğin yerde {tesis} yazabilirsin.\n"
        "Şimdi 📲 WhatsApp butonuna basıp link üretebilirsin."
    )


def handle(st, action):
    c = _cfg(st)
    if action == "tpl":
        tpl = c.get("template") or DEFAULT_TEMPLATE
        return send("👁 Mevcut WhatsApp şablonu:\n\n" + tpl)
    if action == "edit":
        st["await"] = "wa_tpl"
        return send(
            "✏️ Yeni mesaj şablonunu yaz.\n"
            "Tesis adının otomatik geleceği yere {tesis} yaz (ör. «Merhaba {tesis} yetkilisi,»):"
        )
    if action == "reset":
        c.pop("template", None)
        return send("✅ Şablon varsayılan Rotalink termal iş birliği metnine sıfırlandı.")
    if action == "hist":
        hist = c.get("history") or {}
        if not hist:
            return send("📋 Henüz WhatsApp linki üretilen tesis yok.")
        items = list(hist.items())[-20:]
        lines = [f"• {v.get('name')} (+{k}) — {v.get('date')}" for k, v in reversed(items)]
        return send(f"📋 Son üretilen WhatsApp linkleri ({len(hist)} toplam):\n" + "\n".join(lines))
    return show_panel(st)
