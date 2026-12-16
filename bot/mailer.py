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
                 ("bugun", 0), ("gunluk", GUNLUK), ("ekstra", [])):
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
    for t in _st(st)["ekstra"]:  # senin eklediklerin her zaman önce
        if t["eposta"] not in seen:
            seen.add(t["eposta"])
            out.append((t["eposta"], t.get("isim") or "", ""))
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
    return _deliver(st, todo)


def _deliver(st, todo, pause=(20, 45)):
    """todo listesini gönderir; gönderilen sayısını döndürür."""
    m = _st(st)
    sent = 0
    s = _smtp()
    try:
        for i, (to, tesis, il) in enumerate(todo):
            try:
                s.send_message(build(to, tesis))
                m["gonderilen"][to] = now_tr().strftime("%Y-%m-%d %H:%M")
                m["bugun"] = (m["bugun"] if m["gun"] == now_tr().date().isoformat() else 0) + 1
                m["gun"] = now_tr().date().isoformat()
                sent += 1
            except smtplib.SMTPRecipientsRefused as e:
                m["hatali"][to] = str(e)[:120]
            except smtplib.SMTPDataError as e:
                if "limit" in str(e).lower():
                    m["aktif"] = False
                    send(f"⏸ Gmail gönderim sınırına takıldı, gönderim durduruldu: {e}")
                    break
                m["hatali"][to] = str(e)[:120]
            if i < len(todo) - 1:
                time.sleep(random.randint(*pause))
    finally:
        try:
            s.quit()
        except Exception:
            pass
    return sent


def add_manual(st, text):
    """Yapıştırılan metindeki e-postaları ekler. Satır: «adres» ya da «Kurum Adı - adres»."""
    m = _st(st)
    known = {t["eposta"] for t in m["ekstra"]}
    added, skipped = [], []
    for line in str(text).splitlines():
        mails = EMAIL_RE.findall(line)
        name = re.sub(r"mailto:|https?://\S+|\+?\d[\d\s()./-]{6,}\d", " ", EMAIL_RE.sub(" ", line))  # link/telefon at
        name = re.sub(r"[<>\[\]()\"';|,:\t]+|\s[-–—]\s|^[-–—\s]+|[-–—\s]+$", " ", name)
        name = " ".join(name.split())[:80] if len(mails) == 1 else ""
        for e in mails:
            e = e.strip(".-_").lower()
            if e in known:
                continue
            if e in m["gonderilen"] or e in m["istemeyen"]:
                skipped.append(e)
                continue
            known.add(e)
            m["ekstra"].append({"eposta": e, "isim": name, "eklendi": now_tr().strftime("%Y-%m-%d")})
            added.append(e)
    return added, skipped


def manual_pending(st):
    m = _st(st)
    skip = set(m["gonderilen"]) | set(m["istemeyen"]) | set(m["hatali"])
    return [(t["eposta"], t.get("isim") or "", "") for t in m["ekstra"] if t["eposta"] not in skip]


ANINDA = 20  # bir tıkta en fazla bu kadar «şimdi gönder»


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
            f"✍️ Senin eklediklerin: {len(m['ekstra'])} (bekleyen {len(manual_pending(st))})\n"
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
            [{"text": "➕ Mail adresi ekle", "callback_data": "mail:add"},
             {"text": "📋 Eklediklerim", "callback_data": "mail:mine"}],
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
    if what == "add":
        st["await"] = "mailekle"
        return send("✍️ Mail adreslerini kopyala, tek mesajda yapıştır gönder. 10, 20, 100 tane fark etmez;\n"
                    "virgülle, boşlukla, alt alta, Excel'den ya da bir yazının içinden — nasıl olursa olsun "
                    "bot içindeki tüm adresleri bulur.\n\n"
                    "Örn: info@a.gov.tr, bilgi@b.bel.tr; iletisim@c.com\n\n"
                    "(İstersen «Van Polisevi - vanpolisevi@egm.gov.tr» gibi satır başına kurum adı da yazabilirsin; "
                    "yazmazsan mail «Sayın Yetkili,» diye başlar.)\n"
                    "💡 ➕'ya basmadan da olur: bota sadece adresleri yapıştırman yeterli.")
    if what == "now":
        todo = manual_pending(st)[:ANINDA]
        if not todo:
            return send("Eklediğin adreslerin hepsine zaten gönderildi.", buttons=buttons(st))
        send(f"📤 {len(todo)} adrese gönderiliyor… (adres başına ~15 sn)")
        n = _deliver(st, todo, pause=(8, 15))
        kalan = len(manual_pending(st))
        return send(f"✅ {n} mail gönderildi." + (f" {kalan} adres kaldı, tekrar 🚀 bas." if kalan else ""),
                    buttons=buttons(st))
    if what == "mine":
        lst = m["ekstra"]
        if not lst:
            return send("Henüz adres eklemedin. ➕ Mail adresi ekle'ye bas.", buttons=buttons(st))
        rows, lines = [], []
        for i, t in enumerate(lst[-30:], len(lst[-30:]) and len(lst) - len(lst[-30:])):
            e = t["eposta"]
            durum = ("✅ " + m["gonderilen"][e] if e in m["gonderilen"] else "🙅 istemiyor" if e in m["istemeyen"]
                     else "⚠️ hatalı" if e in m["hatali"] else "⏳ bekliyor")
            lines.append(f"{i + 1}. {e}" + (f" ({t['isim']})" if t.get("isim") else "") + f" · {durum}")
            if e not in m["gonderilen"]:
                rows.append([{"text": f"❌ {i + 1}. {e}"[:60], "callback_data": f"mail:rm{i}"}])
        rows.append([{"text": "🚀 Bekleyenlere şimdi gönder", "callback_data": "mail:now"}])
        return send("📋 SENİN EKLEDİĞİN ADRESLER (son 30)\n" + "\n".join(lines), buttons=rows)
    if what.startswith("rm") and what[2:].isdigit():
        i = int(what[2:])
        if 0 <= i < len(m["ekstra"]):
            e = m["ekstra"].pop(i)["eposta"]
            return send(f"🗑 {e} listeden çıkarıldı.", buttons=buttons(st))
        return send("Bu adres bulunamadı, 📋 Eklediklerim'i yenile.")
    if what == "stop":
        m["aktif"] = False
        return send("⏸ Gönderim durduruldu.\n" + status_text(st), buttons=buttons(st))


def on_text(st, text):
    """«mailekle» beklenirken gelen metin."""
    added, skipped = add_manual(st, text)
    if not added and not skipped:
        st["await"] = "mailekle"
        return send("⚠️ Metinde e-posta adresi bulamadım. Tekrar yapıştır (ör. info@ornek.gov.tr).")
    msg = f"✅ {len(added)} adres eklendi." + ("\n" + "\n".join("• " + e for e in added[:20]) if added else "")
    if len(added) > 20:
        msg += f"\n… ve {len(added) - 20} adres daha"
    if skipped:
        msg += f"\n⏭ {len(skipped)} adrese daha önce gönderilmiş ya da istemiyor: " + ", ".join(skipped[:5])
    msg += ("\n\n🚀 Şimdi gönder: hemen gider (bir tıkta en fazla %d)\n"
            "⏳ Ya da beklet: başlatılmış gönderimde sıranın EN BAŞINA alınır." % ANINDA)
    return send(msg, buttons=[[{"text": "🚀 Şimdi gönder", "callback_data": "mail:now"},
                               {"text": "📋 Eklediklerim", "callback_data": "mail:mine"}]])


def looks_like_list(text):
    """Mesaj çoğunlukla e-posta adreslerinden mi oluşuyor? (➕'ya basmadan yapıştırma)"""
    mails = EMAIL_RE.findall(text or "")
    if not mails:
        return False
    rest = re.sub(r"[\W\d_]+", "", EMAIL_RE.sub("", text))
    return len(mails) >= 2 and len(rest) <= 40 * len(mails) or len(rest) <= 25
