"""Kurumlara Rotalink tanıtım maili (rotalinkinfo@gmail.com, Gmail uygulama şifresi ile).

- Alıcılar: Serdarza/rotalink-data/tesisler_rezervasyon.json içindeki tesis e-postaları (kapalı tesisler hariç).
- Telegram'dan yönetilir: 👁 önizleme (kendi adresine), ✅ başlat, ⏸ durdur, 📊 durum.
- Yalnız hafta içi 09:00-17:00 arası, saatlik işte birkaç mail; günlük üst sınır var.
- Her adrese bir kez gider. "İSTEMİYORUM" yanıtı gelen ya da geri dönen (bounce) adres listeden çıkar.
Gizli bilgiler yalnız ortam değişkeninden okunur: GMAIL_USER, GMAIL_APP_PASSWORD.
"""
import email
import html
import imaplib
import json
import os
import random
import re
import smtplib
import ssl
import time
import datetime as dt
from email.header import decode_header
from email.message import EmailMessage
from email.utils import formataddr, make_msgid, parseaddr
from pathlib import Path

import requests

from common import now_tr, send

ROOT = Path(__file__).resolve().parent.parent
ATTACH_DIR = ROOT / "assets" / "mail"
USER = os.environ.get("GMAIL_USER") or "rotalinkinfo@gmail.com"
_RAW_PASS = os.environ.get("GMAIL_APP_PASSWORD") or ""
PASS = re.sub(r"\s", "", _RAW_PASS)  # boşluk, satır sonu, görünmez boşluklar temizlenir
DATA = "https://raw.githubusercontent.com/Serdarza/rotalink-data/main/tesisler_rezervasyon.json"
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

SUBJECT = "Rotalink Kamu Misafirhaneleri ve Ücretleri Mobil Uygulaması"
MADDELER = [
    "Türkiye genelinde 1.800'ü aşkın kamu tesisini harita üzerinde gösterir.",
    "Sivil, kamu ve kurum personeli için güncel konaklama fiyatlarını listeler.",
    "Konaklama ücretini gece ve kişi sayısına göre hesaplar.",
    "Kamu personeline özel indirim ve kampanyaları duyurur.",
    "Tesisin telefonuna, adresine ve yol tarifine tek dokunuşla ulaştırır.",
]
GIRIS = ("Kamu misafirhanelerini, öğretmenevlerini, polisevlerini ve orduevlerini tek yerde toplayan "
         "ücretsiz mobil uygulamamız Rotalink'i tanıtmak isteriz.")
KAPANIS = ("Misafirlerinizle ve personelinizle paylaşmanızdan memnuniyet duyarız. "
           "Uygulamadan birkaç ekran görüntüsünü ekte bulabilirsiniz.")
SITE = "https://rotalink.tr"
CIKIS = 'Bu e-postayı bir daha almak istemezseniz "İSTEMİYORUM" yazarak yanıtlamanız yeterlidir.'

GUNLUK = int(os.environ.get("MAIL_GUNLUK") or 30)
SAAT_BAS, SAAT_BIT = 9, 17


def _st(st):
    m = st.setdefault("mail", {})
    for k, v in (("aktif", False), ("gonderilen", {}), ("istemeyen", []), ("hatali", {}), ("gun", ""),
                 ("bugun", 0), ("gunluk", GUNLUK)):
        m.setdefault(k, v)
    return m


def recipients(st):
    """[(eposta, tesis adı, il)] — tekil, geçerli, kapalı olmayan; listedeki sırayla."""
    import tesisler
    try:
        closed = tesisler.load()["closed"]
    except Exception:
        closed = set()
    out, seen = [], set()
    for t in requests.get(DATA, timeout=90).json():
        mail = (t.get("eposta") or "").strip().lower()
        if not EMAIL_RE.fullmatch(mail) or mail in seen:
            continue
        if " ".join(tesisler.norm(t.get("isim"))) in closed:
            continue
        seen.add(mail)
        out.append((mail, (t.get("isim") or "").strip(), t.get("il") or ""))
    return out


def pending(st):
    m = _st(st)
    skip = set(m["gonderilen"]) | set(m["istemeyen"]) | set(m["hatali"])
    return [r for r in recipients(st) if r[0] not in skip]


def build(to, tesis):
    hitap = f"Sayın {tesis} Yetkilisi," if tesis else "Sayın Yetkili,"
    text = "\n".join([hitap, "", GIRIS, "", "Rotalink ne işe yarar?"] + [f"• {x}" for x in MADDELER]
                     + ["", KAPANIS, "", f"🌐 {SITE}", "", "Saygılarımızla,", "Rotalink Ekibi", "", CIKIS])
    li = "".join(f"<li style='margin:4px 0'>{html.escape(x)}</li>" for x in MADDELER)
    body = f"""<div style="font-family:Arial,Helvetica,sans-serif;font-size:15px;color:#1d2433;line-height:1.5;max-width:600px">
<p>{html.escape(hitap)}</p>
<p>{html.escape(GIRIS).replace("Rotalink", "<b>Rotalink</b>", 1)}</p>
<p style="margin-bottom:4px"><b>Rotalink ne işe yarar?</b></p>
<ul style="padding-left:20px;margin-top:4px">{li}</ul>
<p>{html.escape(KAPANIS)}</p>
<p>🌐 <a href="{SITE}" style="color:#0e8c8c;font-weight:bold">rotalink.tr</a></p>
<p>Saygılarımızla,<br>Rotalink Ekibi</p>
<p style="font-size:12px;color:#7a8194;margin-top:24px">{html.escape(CIKIS)}</p></div>"""
    msg = EmailMessage()
    msg["Subject"] = SUBJECT
    msg["From"] = formataddr(("Rotalink", USER))
    msg["To"] = to
    msg["Reply-To"] = USER
    msg["Message-ID"] = make_msgid(domain="rotalink.tr")
    msg["List-Unsubscribe"] = f"<mailto:{USER}?subject=ISTEMIYORUM>"
    msg.set_content(text)
    msg.add_alternative(body, subtype="html")
    for f in sorted(ATTACH_DIR.glob("*.jpg")):
        msg.add_attachment(f.read_bytes(), maintype="image", subtype="jpeg", filename=f.name)
    return msg


def pass_info():
    """Şifrenin kendisini göstermeden biçimini anlatır (tanı için)."""
    p = PASS
    return (f"{len(p)} karakter, " + ("yalnız küçük harf" if p.isalpha() and p.islower() else
            "harf dışı karakter de var" if not p.isalpha() else "büyük harf de var")
            + (", ASCII dışı karakter var" if not p.isascii() else ""))


def _smtp():
    if not PASS:
        raise RuntimeError("GMAIL_APP_PASSWORD tanımlı değil (GitHub Secrets).")
    errs = []
    for mode in ("ssl", "starttls"):
        try:
            if mode == "ssl":
                s = smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=60)
            else:
                s = smtplib.SMTP("smtp.gmail.com", 587, timeout=60)
                s.ehlo()
                s.starttls(context=ssl.create_default_context())
                s.ehlo()
            s.login(USER, PASS)
            return s
        except smtplib.SMTPAuthenticationError as e:
            raise RuntimeError(f"Gmail girişi reddedildi ({e.smtp_code}). Uygulama şifresi yanlış ya da iptal edilmiş; "
                               f"{USER} hesabında yeni bir uygulama şifresi oluşturup GitHub'a tekrar ekle. "
                               f"(Kayıtlı şifre: {pass_info()})")
        except Exception as e:
            errs.append(f"{mode}: {type(e).__name__}: {e}")
    raise RuntimeError("Gmail'e bağlanılamadı. " + " | ".join(errs) + f" (Kayıtlı şifre: {pass_info()}; "
                       "uygulama şifresi 16 küçük harften oluşur.)")


def send_preview(st):
    s = _smtp()
    try:
        s.send_message(build(USER, "Örnek Öğretmenevi"))
    finally:
        s.quit()
    return USER


def _decode(v):
    return "".join(p.decode(c or "utf-8", "replace") if isinstance(p, bytes) else p for p, c in decode_header(v or ""))


def check_inbox(st):
    """«İSTEMİYORUM» yanıtlarını ve geri dönen mailleri işler. Dönen: (istemeyen, hatali) sayıları."""
    m = _st(st)
    if not PASS:
        return 0, 0
    since = (dt.date.today() - dt.timedelta(days=14)).strftime("%d-%b-%Y")
    ist = hat = 0
    im = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    try:
        im.login(USER, PASS)
        im.select("INBOX", readonly=True)
        _, ids = im.search(None, f'(SINCE "{since}")')
        for i in ids[0].split()[-300:]:
            _, data = im.fetch(i, "(RFC822)")
            msg = email.message_from_bytes(data[0][1])
            frm = parseaddr(msg.get("From", ""))[1].lower()
            subj = _decode(msg.get("Subject"))
            body = ""
            for part in msg.walk():
                if part.get_content_type() in ("text/plain", "message/delivery-status"):
                    try:
                        body += part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
                    except Exception:
                        body += str(part.get_payload())
            if "mailer-daemon" in frm or "postmaster" in frm or "delivery status" in subj.lower():
                for r in re.findall(r"(?:Final-Recipient|Original-Recipient):\s*rfc822;\s*(\S+)", body, re.I):
                    r = r.strip("<>").lower()
                    if r in m["gonderilen"] and r not in m["hatali"]:
                        m["hatali"][r] = "geri döndü"
                        hat += 1
                continue
            if frm in m["gonderilen"] and frm not in m["istemeyen"] and re.search(
                    r"istem[ıi]yorum|ıstemıyorum|ISTEMIYORUM", subj + " " + body[:400], re.I):
                m["istemeyen"].append(frm)
                ist += 1
    finally:
        try:
            im.logout()
        except Exception:
            pass
    return ist, hat


def send_batch(st, max_n=None):
    """Saatlik işte çağrılır: aktifse, mesai saatinde, günlük sınıra kadar birkaç mail gönderir."""
    m = _st(st)
    if not m["aktif"]:
        return 0
    now = now_tr()
    if now.weekday() >= 5 or not (SAAT_BAS <= now.hour < SAAT_BIT):
        return 0
    today = now.date().isoformat()
    if m["gun"] != today:
        m["gun"], m["bugun"] = today, 0
    try:
        check_inbox(st)
    except Exception as e:
        print("Gelen kutusu okunamadı:", e)
    left_today = m["gunluk"] - m["bugun"]
    hours_left = max(SAAT_BIT - now.hour, 1)
    n = max_n or min(left_today, -(-left_today // hours_left))  # kalan günü saatlere böl
    if n <= 0:
        return 0
    todo = pending(st)[:n]
    if not todo:
        m["aktif"] = False
        send("📧 Tanıtım maili tüm kurumlara gönderildi; gönderim bitti.\n" + status_text(st))
        return 0
    sent = 0
    s = _smtp()
    try:
        for i, (to, tesis, il) in enumerate(todo):
            try:
                s.send_message(build(to, tesis))
                m["gonderilen"][to] = now_tr().strftime("%Y-%m-%d %H:%M")
                m["bugun"] += 1
                sent += 1
            except smtplib.SMTPRecipientsRefused as e:
                m["hatali"][to] = str(e)[:120]
            except smtplib.SMTPDataError as e:
                if e.smtp_code in (421, 450, 451, 452, 550) and "limit" in str(e).lower():
                    m["aktif"] = False
                    send(f"⏸ Gmail gönderim sınırına takıldı, gönderim durduruldu: {e}")
                    break
                m["hatali"][to] = str(e)[:120]
            if i < len(todo) - 1:
                time.sleep(random.randint(20, 45))  # bot kilitlenmesin diye kısa tutuldu
    finally:
        try:
            s.quit()
        except Exception:
            pass
    return sent


def status_text(st):
    m = _st(st)
    try:
        total = len(recipients(st))
        kalan = len(pending(st))
    except Exception:
        total = kalan = "?"
    son = sorted(m["gonderilen"].items(), key=lambda kv: kv[1])[-3:]
    return (f"📧 KURUMLARA TANITIM MAİLİ · {'▶️ gönderiliyor' if m['aktif'] else '⏸ durduruldu'}\n"
            f"Gönderen: {USER}\n"
            f"👥 Liste: {total} adres · ✅ gönderildi: {len(m['gonderilen'])} · ⏳ kalan: {kalan}\n"
            f"🙅 İstemeyen: {len(m['istemeyen'])} · ⚠️ Hatalı/geri dönen: {len(m['hatali'])}\n"
            f"📅 Bugün: {m['bugun'] if m['gun'] == now_tr().date().isoformat() else 0}/{m['gunluk']} · "
            f"hafta içi {SAAT_BAS:02d}:00-{SAAT_BIT:02d}:00 arası, saatte birkaç mail\n"
            + ("Son gönderilenler: " + ", ".join(k for k, _ in son) if son else "")
            + ("" if PASS else "\n\n⚠️ Gmail uygulama şifresi henüz eklenmedi (GMAIL_APP_PASSWORD); mail gönderilemez."))


def buttons(st):
    m = _st(st)
    return [[{"text": "👁 Önizleme gönder", "callback_data": "mail:prev"},
             {"text": "⏸ Durdur" if m["aktif"] else "✅ Başlat", "callback_data": "mail:stop" if m["aktif"] else "mail:ask"}],
            [{"text": "📊 Durumu yenile", "callback_data": "mail:stat"}]]


def handle(st, what):
    m = _st(st)
    if what == "stat":
        return send(status_text(st), buttons=buttons(st))
    if what == "prev":
        to = send_preview(st)
        return send(f"👁 Önizleme {to} adresine gönderildi. Gmail'de kontrol et; uygunsa ✅ Başlat.",
                    buttons=buttons(st))
    if what == "ask":
        if not PASS:
            return send("⚠️ Önce Gmail uygulama şifresini GitHub Secrets'a GMAIL_APP_PASSWORD olarak ekle.")
        n = len(pending(st))
        return send(f"⚠️ {n} kuruma tanıtım maili gönderilecek (günde en fazla {m['gunluk']}, hafta içi mesai saatinde). "
                    "Başlatayım mı?", buttons=[[{"text": "✅ Evet, başlat", "callback_data": "mail:go"},
                                                {"text": "Vazgeç", "callback_data": "mail:stat"}]])
    if what == "go":
        m["aktif"] = True
        return send("▶️ Gönderim başladı. İlk mailler bir sonraki saatlik çalışmada (hafta içi 09-17) gider.\n"
                    + status_text(st), buttons=buttons(st))
    if what == "stop":
        m["aktif"] = False
        return send("⏸ Gönderim durduruldu.\n" + status_text(st), buttons=buttons(st))
