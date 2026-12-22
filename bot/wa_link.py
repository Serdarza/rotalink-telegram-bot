"""WhatsApp + E-posta İş Birliği Aracı — Telegram'dan tek tıkla WhatsApp linki veya görselli iş birliği maili.

Kullanım:
- Telegram'dan «📲 WhatsApp» butonuna bas.
- İşletme adı + telefon numarası ve/veya e-posta adresi yaz (tek satır veya karışık liste):
    Umut Termal 0532 123 45 67
    Kızılcahamam Termal info@kizilcahamamtermal.com
- Telefon numarası olanlara tek dokunuşla açılan WhatsApp butonu üretir.
- E-posta adresi olanlara vitrin ekran görüntüsü mailin içinde gömülü olarak rotalinkinfo@gmail.com'dan
  onaylı iş birliği maili gönderir.
"""
import html
import json
import random
import re
import time
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from urllib.parse import quote

from common import ROOT, now_tr, raw_url, send

VITRIN_IMG = ROOT / "assets" / "isbirligi" / "vitrin.jpg"
VITRIN_URL = "https://rotalink.tr/vitrin.jpg"

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(\+?\s*(?:00)?\s*(?:90)?\s*0?\s*[1-9]\d[\d\s().-]{7,16}\d)")

MAIL_SUBJECT = "Rotalink İş Birliği Teklifi — Aylık 8 Milyon+ İzlenme ve Uygulama Vitrini"

DEFAULT_TEMPLATE = f"""Merhaba *{{tesis}}* yetkilisi,

Türkiye genelinde tatil, gezi, yeme-içme ve tesis rehberi sunan *Rotalink* mobil uygulaması ile *aylık 8 milyon+ izlenmeye* ulaşan Instagram ve Facebook sayfalarımız adına yazıyorum.

Bölgenize seyahat ve ziyaret planlayan aileler ile gezginler için uygulamamızın *Kampanya & Fırsatlar* bölümünde seçkin işletmelere ve tesislere yer veriyoruz.

*Aylık sadece 1.000 TL* karşılığında işletmenizi:
✅ *Rotalink Kampanya & Fırsatlar* bölümünde yayınlıyoruz
✅ *Doğrudan WhatsApp, telefon, web/rezervasyon linki ve yol tarifi* butonlarıyla ekliyoruz
✅ *Instagram ve Facebook sayfalarımızdan paylaşım yaparak* aylık 8 milyon+ izlenen kitlemizle buluşturuyoruz

🖼️ *Örnek Vitrin:* {VITRIN_URL}

Uygulamamız ve hesaplarımız:
🌐 *Web:* https://rotalink.tr/
📸 *Instagram:* https://www.instagram.com/rotalink_tr/
📱 *Android:* https://play.google.com/store/apps/details?id=com.serdarza.rotalink
🍎 *iOS:* https://apps.apple.com/app/id6764678799

İş birliği düşünürseniz buradan dönüş yapabilirsiniz. İyi çalışmalar dilerim.

*Rotalink Ekibi*"""


def _cfg(st):
    c = st.setdefault("wa", {})
    c.setdefault("history", {})       # "905xxxxxxxxx" -> {"name": ..., "date": ...}
    c.setdefault("mail_history", {})  # "info@..." -> {"name": ..., "date": ...}
    c.setdefault("mail_queue", {})    # "1" -> [{"name": ..., "email": ...}, ...]
    c.setdefault("next_mq", 1)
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


def _clean_name(raw_name):
    name = re.sub(r"mailto:|https?://\S+", " ", raw_name)
    name = re.sub(r"^[\s\-–—|:;,•*<>()\[\]]+|[\s\-–—|:;,•*<>()\[\]]+$", "", name)
    name = " ".join(name.split())
    return name[:80] if name else "Değerli İşletme"


def parse_contacts(text):
    """Metindeki her satırdan telefon ve e-posta kayıtlarını ayırır."""
    phones = []
    emails = []
    errors = []
    for raw_line in str(text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        found_emails = [e.strip(".-_").lower() for e in EMAIL_RE.findall(line)]
        without_emails = EMAIL_RE.sub(" ", line)
        m_phone = PHONE_RE.search(without_emails)
        phone = normalize_tr_phone(m_phone.group(1)) if m_phone else None

        if not found_emails and not phone:
            errors.append(line)
            continue

        name_src = without_emails
        if m_phone:
            name_src = name_src[: m_phone.start()] + " " + name_src[m_phone.end() :]
        name = _clean_name(name_src)

        if phone:
            phones.append((name, phone))
        for em in found_emails:
            emails.append((name, em))
    return phones, emails, errors


def build_message(template, tesis_name):
    if "{tesis}" in template:
        return template.replace("{tesis}", tesis_name)
    return f"Merhaba *{tesis_name}* yetkilisi,\n\n{template}"


def build_wa_url(phone, message):
    return f"https://wa.me/{phone}?text={quote(message, safe='')}"


def build_collab_email(to_addr, tesis_name):
    """Vitrin ekran görüntüsü içine gömülü (inline CID) profesyonel iş birliği HTML maili oluşturur."""
    import mailer

    hitap = f"Merhaba {tesis_name} yetkilisi," if tesis_name and tesis_name != "Değerli İşletme" else "Sayın Yetkili,"
    plain = "\n".join([
        hitap,
        "",
        "Türkiye genelinde tatil, gezi, yeme-içme ve tesis rehberi sunan Rotalink mobil uygulaması ile "
        "aylık 8 milyon+ izlenmeye ulaşan Instagram ve Facebook sayfalarımız adına yazıyorum.",
        "",
        "Bölgenize seyahat ve ziyaret planlayan aileler ile gezginler için uygulamamızın "
        "Kampanya & Fırsatlar bölümünde seçkin işletmelere ve tesislere yer veriyoruz.",
        "",
        "Aylık sadece 1.000 TL karşılığında işletmenizi:",
        "• Rotalink Kampanya & Fırsatlar bölümünde yayınlıyoruz",
        "• Doğrudan WhatsApp, telefon, web/rezervasyon linki ve yol tarifi butonlarıyla ekliyoruz",
        "• Instagram ve Facebook sayfalarımızdan paylaşım yaparak aylık 8 milyon+ izlenen kitlemizle buluşturuyoruz",
        "",
        "Uygulamamızdaki örnek vitrin görünümünü ekte inceleyebilirsiniz.",
        "",
        "Uygulamamız ve hesaplarımız:",
        "• Web: https://rotalink.tr/",
        "• Instagram: https://www.instagram.com/rotalink_tr/",
        "• Android: https://play.google.com/store/apps/details?id=com.serdarza.rotalink&hl=tr",
        "• iOS: https://apps.apple.com/us/app/rotalink-kamu-misafirhaneleri/id6764678799",
        "",
        "İş birliği düşünürseniz bu e-postayı yanıtlayarak veya WhatsApp (+90 555 021 80 81) üzerinden dönüş yapabilirsiniz.",
        "İyi çalışmalar dilerim.",
        "",
        "Rotalink Ekibi",
        "",
        mailer.CIKIS,
    ])

    img_cid = make_msgid(domain="rotalink.tr")
    cid_clean = img_cid.strip("<>")
    has_img = VITRIN_IMG.exists()
    img_block = (
        f'<div style="margin:18px 0;text-align:center">'
        f'<p style="font-size:13px;color:#5a6478;margin:0 0 8px"><b>Uygulama İçi Örnek Vitrin Görünümü</b></p>'
        f'<img src="cid:{cid_clean}" alt="Rotalink Keşfet Vitrin Fırsatları" '
        f'style="max-width:300px;width:100%;border-radius:14px;border:1px solid #dce3ec;box-shadow:0 4px 14px rgba(0,0,0,0.08)">'
        f'</div>'
        if has_img
        else ""
    )

    body_html = f"""<div style="font-family:Arial,Helvetica,sans-serif;font-size:15px;color:#1d2433;line-height:1.55;max-width:600px">
<p>{html.escape(hitap)}</p>
<p>Türkiye genelinde tatil, gezi, yeme-içme ve tesis rehberi sunan <b>Rotalink</b> mobil uygulaması ile <b>aylık 8 milyon+ izlenmeye</b> ulaşan Instagram ve Facebook sayfalarımız adına yazıyorum.</p>
<p>Bölgenize seyahat ve ziyaret planlayan aileler ile gezginler için uygulamamızın <b>Kampanya &amp; Fırsatlar</b> bölümünde seçkin işletmelere ve tesislere yer veriyoruz.</p>
<div style="background:#f4f9f9;border-left:4px solid #0e8c8c;padding:12px 16px;border-radius:8px;margin:14px 0">
<p style="margin:0 0 8px"><b>Aylık sadece 1.000 TL</b> karşılığında işletmenizi:</p>
<ul style="padding-left:20px;margin:0">
<li style="margin:5px 0"><b>Rotalink Kampanya &amp; Fırsatlar</b> bölümünde yayınlıyoruz</li>
<li style="margin:5px 0"><b>Doğrudan WhatsApp, telefon, web/rezervasyon linki ve yol tarifi</b> butonlarıyla ekliyoruz</li>
<li style="margin:5px 0"><b>Instagram ve Facebook sayfalarımızdan paylaşım yaparak</b> aylık 8 milyon+ izlenen kitlemizle buluşturuyoruz</li>
</ul>
</div>
{img_block}
<p style="margin-bottom:6px"><b>Uygulamamız ve hesaplarımız:</b></p>
<p style="margin:4px 0">🌐 <b>Web:</b> <a href="https://rotalink.tr/" style="color:#0e8c8c;font-weight:bold">rotalink.tr</a></p>
<p style="margin:4px 0">📸 <b>Instagram:</b> <a href="https://www.instagram.com/rotalink_tr/" style="color:#0e8c8c;font-weight:bold">@rotalink_tr</a></p>
<p style="margin:4px 0">📱 <b>Android:</b> <a href="https://play.google.com/store/apps/details?id=com.serdarza.rotalink&amp;hl=tr" style="color:#0e8c8c">Google Play</a> &nbsp;|&nbsp; 🍎 <b>iOS:</b> <a href="https://apps.apple.com/us/app/rotalink-kamu-misafirhaneleri/id6764678799" style="color:#0e8c8c">App Store</a></p>
<p style="margin-top:16px">İş birliği düşünürseniz bu e-postayı yanıtlayarak veya WhatsApp (<a href="https://wa.me/905550218081" style="color:#0e8c8c;font-weight:bold">+90 555 021 80 81</a>) üzerinden dönüş yapabilirsiniz. İyi çalışmalar dilerim.</p>
<p><b>Rotalink Ekibi</b></p>
<p style="font-size:12px;color:#7a8194;margin-top:22px">{html.escape(mailer.CIKIS)}</p>
</div>"""

    msg = EmailMessage()
    msg["Subject"] = MAIL_SUBJECT
    msg["From"] = formataddr(("Rotalink", mailer.USER))
    msg["To"] = to_addr
    msg["Reply-To"] = mailer.USER
    msg["Message-ID"] = make_msgid(domain="rotalink.tr")
    msg["List-Unsubscribe"] = f"<mailto:{mailer.USER}?subject=ISTEMIYORUM>"
    msg.set_content(plain)
    msg.add_alternative(body_html, subtype="html")
    if has_img:
        msg.get_payload()[1].add_related(
            VITRIN_IMG.read_bytes(),
            maintype="image",
            subtype="jpeg",
            cid=img_cid,
            filename="rotalink-vitrin.jpg",
        )
    return msg


def show_panel(st):
    c = _cfg(st)
    wa_hist = c.get("history") or {}
    mail_hist = c.get("mail_history") or {}
    st["await"] = "wa_send"
    text = (
        "📲 İŞ BİRLİĞİ (WHATSAPP + MAİL)\n\n"
        f"• WhatsApp kayıtları: {len(wa_hist)} · Gönderilen iş birliği maili: {len(mail_hist)}\n\n"
        "İşletme adı ile telefon numarası ve/veya e-posta yaz (alt alta karışık liste de olur):\n"
        "Örnek:\n"
        "Umut Termal 0532 123 45 67\n"
        "Kızılcahamam Termal info@kizilcahamamtermal.com\n\n"
        "• Numara → tek dokunuşla WhatsApp butonu\n"
        "• E-posta → vitrin görselli HTML mail (onaylı gönderim)"
    )
    buttons = [
        [
            {"text": "👁 Mail önizleme at", "callback_data": "wa:mprev"},
            {"text": "👁 WhatsApp şablonu", "callback_data": "wa:tpl"},
        ],
        [
            {"text": "✏️ WA şablonu değiştir", "callback_data": "wa:edit"},
            {"text": "🔄 Varsayılan şablon", "callback_data": "wa:reset"},
        ],
        [
            {"text": "📋 Son kayıtlar", "callback_data": "wa:hist"},
        ],
    ]
    return send(text, buttons=buttons)


def on_entries_text(st, text):
    c = _cfg(st)
    phones, emails, errors = parse_contacts(text)
    if not phones and not emails:
        st["await"] = "wa_send"
        return send(
            "⚠️ Geçerli bir telefon numarası veya e-posta adresi bulamadım.\n"
            "Örnek:\nUmut Termal 0532 123 45 67\nUmut Termal info@umuttermal.com"
        )

    today = now_tr().strftime("%d.%m.%Y")

    # 1) Telefon numaraları -> tek tıkla WhatsApp butonları
    # Telegram inline_keyboard 10 KB sınırına takılmaması için 7.5 KB / en fazla 3 butonluk gruplara böl
    if phones:
        hist = c.setdefault("history", {})
        tpl = c.get("template") or DEFAULT_TEMPLATE
        chunks = []
        cur_lines, cur_btns, cur_bytes = [], [], 0
        for name, phone in phones:
            prev = hist.get(phone)
            msg = build_message(tpl, name)
            url = build_wa_url(phone, msg)
            warn = f" (⚠️ daha önce: {prev.get('date')})" if prev else ""
            line = f"• {name} (+{phone}){warn}"
            btn_row = [{"text": f"📲 {name[:32]} — WhatsApp'ta Aç", "url": url}]
            row_bytes = len(json.dumps(btn_row, ensure_ascii=False).encode("utf-8"))
            if cur_btns and (len(cur_btns) >= 3 or cur_bytes + row_bytes > 7500):
                chunks.append((cur_lines, cur_btns))
                cur_lines, cur_btns, cur_bytes = [], [], 0
            cur_lines.append(line)
            cur_btns.append(btn_row)
            cur_bytes += row_bytes
            hist[phone] = {"name": name, "date": today}
        if cur_btns:
            chunks.append((cur_lines, cur_btns))

        total_parts = len(chunks)
        for idx, (clines, cbtns) in enumerate(chunks, 1):
            hdr = (
                f"📲 WhatsApp linkleri ({idx}/{total_parts} · dokun → Gönder'e bas):"
                if total_parts > 1
                else "📲 WhatsApp linkleri hazır (dokun → Gönder'e bas):"
            )
            send("\n".join([hdr] + clines), buttons=cbtns)

    # 2) E-posta adresleri -> vitrin görselli iş birliği maili onayı
    if emails:
        mhist = c.setdefault("mail_history", {})
        mq = c.setdefault("mail_queue", {})
        qid = str(c.get("next_mq", 1))
        c["next_mq"] = int(qid) + 1
        batch = []
        lines = [f"📧 İş birliği maili hazır ({len(emails)} adres — vitrin görseli mail içinde gömülü):"]
        for name, addr in emails:
            prev = mhist.get(addr)
            warn = f" (⚠️ daha önce: {prev.get('date')})" if prev else ""
            lines.append(f"• {name} — {addr}{warn}")
            batch.append({"name": name, "email": addr})
        mq[qid] = batch
        # Eski kuyrukları sadeleştir
        if len(mq) > 20:
            for old_k in sorted(mq, key=int)[:-20]:
                mq.pop(old_k, None)
        send(
            "\n".join(lines) + "\n\nGönderen: rotalinkinfo@gmail.com",
            buttons=[
                [
                    {"text": f"✅ Maili Gönder ({len(batch)})", "callback_data": f"wa:msend:{qid}"},
                    {"text": "❌ İptal", "callback_data": f"wa:mcancel:{qid}"},
                ]
            ],
        )

    if errors:
        send("⚠️ Numara veya e-posta okunamayan satırlar:\n" + "\n".join("• " + e[:80] for e in errors[:10]))


def _send_mail_batch(st, batch):
    import mailer

    c = _cfg(st)
    mhist = c.setdefault("mail_history", {})
    today = now_tr().strftime("%d.%m.%Y")
    ok_list, fail_list = [], []
    s = mailer._smtp()
    try:
        for i, item in enumerate(batch):
            try:
                s.send_message(build_collab_email(item["email"], item["name"]))
                mhist[item["email"]] = {"name": item["name"], "date": today}
                ok_list.append(f"{item['name']} ({item['email']})")
            except Exception as e:
                fail_list.append(f"{item['email']}: {str(e)[:100]}")
            if i < len(batch) - 1:
                time.sleep(random.randint(3, 7))
    finally:
        try:
            s.quit()
        except Exception:
            pass
    return ok_list, fail_list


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
    parts = action.split(":", 1)
    cmd = parts[0]
    arg = parts[1] if len(parts) > 1 else ""

    if cmd == "tpl":
        tpl = c.get("template") or DEFAULT_TEMPLATE
        return send("👁 Mevcut WhatsApp şablonu:\n\n" + tpl)
    if cmd == "edit":
        st["await"] = "wa_tpl"
        return send(
            "✏️ Yeni WhatsApp mesaj şablonunu yaz.\n"
            "İşletme adının otomatik geleceği yere {tesis} yaz (ör. «Merhaba *{tesis}* yetkilisi,»):"
        )
    if cmd == "reset":
        c.pop("template", None)
        return send("✅ WhatsApp şablonu varsayılan Rotalink iş birliği metnine sıfırlandı.")
    if cmd == "mprev":
        import mailer

        send(f"📧 Vitrin görselli örnek iş birliği maili {mailer.USER} adresine gönderiliyor…")
        s = mailer._smtp()
        try:
            s.send_message(build_collab_email(mailer.USER, "Örnek Termal Otel"))
        finally:
            try:
                s.quit()
            except Exception:
                pass
        return send(f"✅ Önizleme maili {mailer.USER} adresine gönderildi; gelen kutundan kontrol edebilirsin.")
    if cmd == "msend":
        batch = (c.get("mail_queue") or {}).pop(arg, None)
        if not batch:
            return send("Bu mail gönderimi zaten işlenmiş veya iptal edilmiş.")
        send(f"🚀 {len(batch)} iş birliği maili gönderiliyor…")
        ok_list, fail_list = _send_mail_batch(st, batch)
        lines = []
        if ok_list:
            lines.append(f"✅ Gönderilen ({len(ok_list)}):\n" + "\n".join("• " + x for x in ok_list))
        if fail_list:
            lines.append(f"⚠️ Gönderilemeyen ({len(fail_list)}):\n" + "\n".join("• " + x for x in fail_list))
        return send("\n\n".join(lines) or "İşlem tamamlandı.")
    if cmd == "mcancel":
        (c.get("mail_queue") or {}).pop(arg, None)
        return send("❌ İş birliği maili iptal edildi.")
    if cmd == "hist":
        wa_hist = c.get("history") or {}
        m_hist = c.get("mail_history") or {}
        lines = []
        if wa_hist:
            items = list(wa_hist.items())[-12:]
            lines.append(
                f"📲 Son WhatsApp linkleri ({len(wa_hist)} toplam):\n"
                + "\n".join(f"• {v.get('name')} (+{k}) — {v.get('date')}" for k, v in reversed(items))
            )
        if m_hist:
            items = list(m_hist.items())[-12:]
            lines.append(
                f"📧 Son İş Birliği Mailleri ({len(m_hist)} toplam):\n"
                + "\n".join(f"• {v.get('name')} ({k}) — {v.get('date')}" for k, v in reversed(items))
            )
        return send("\n\n".join(lines) if lines else "📋 Henüz kayıt yok.")
    return show_panel(st)
