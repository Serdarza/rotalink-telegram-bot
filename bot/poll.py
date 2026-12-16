"""Telegram mesajlarını okur: komutlar, üretim istekleri, düzeltmeler, Paylaş/İptal butonları."""
import re
import traceback

from ai import make_spec
from common import (ANTHROPIC_KEY, MEDIA_DIR, ROOT, TG_CHAT_ID, load_state, publish, raw_url, save_state,
                    send, send_file, tg)
from render import png_to_jpg, png_to_reels, render_png
from scan import scan

HELP = """🤖 Rotalink rakip takip botu
• Her sabah 08:37 rakiplerin son 30 günde en çok beğeni alan gönderilerini atar
• İçerik üretimi: beğendiğin gönderiyi Claude'a at
(Aşağıdakiler ANTHROPIC_API_KEY eklenirse çalışır)
• Herhangi bir şey yaz → görsel hazırlar (ör. «Ankara'da sivilin kalabileceği bir tesis»)
• Başına «reels» yaz → 10 sn Reels hazırlar
• «3» / «3 reels» → son fikir listesindeki 3. fikri üretir
• Önizlemeye YANIT olarak yaz → o tasarımı düzeltir
• /oneri → sayfaları şimdi tara
• /sayfalar · /ekle kullaniciadi · /sil kullaniciadi
⏱ Bot birkaç dakikada bir kontrol eder; cevap 5-15 dk gecikebilir."""


def caption_of(spec):
    return spec.get("gonderi_metni", "")


def produce(st, request_text, kind, previous=None, prev_id=None):
    send(f"⏳ Hazırlıyorum ({'Reels' if kind == 'reels' else 'görsel'})… 1-3 dk.")
    spec = make_spec(request_text, kind, previous)
    did = str(st.get("next_draft", 1))
    st["next_draft"] = int(did) + 1
    MEDIA_DIR.mkdir(exist_ok=True)
    png = render_png(spec, MEDIA_DIR / f"d{did}.png")
    if kind == "reels":
        media = png_to_reels(png, MEDIA_DIR / f"d{did}.mp4")
    else:
        media = png_to_jpg(png, MEDIA_DIR / f"d{did}.jpg")
    png.unlink()
    rel = media.relative_to(ROOT).as_posix()
    buttons = [[{"text": "✅ Paylaş", "callback_data": f"pub:{did}"},
                {"text": "❌ İptal", "callback_data": f"del:{did}"}]]
    msg = send_file(media, f"Taslak #{did} · düzeltmek için bu mesaja yanıt yaz",
                    "video" if kind == "reels" else "photo", buttons)
    send(caption_of(spec))
    notes = spec.get("emin_olunmayan") or []
    src = spec.get("kaynaklar") or []
    if notes or src:
        send("ℹ️ Emin olunmayan: " + ("; ".join(notes) or "yok") + "\n📚 Kaynaklar:\n" + "\n".join(src[:6]))
    st["drafts"][did] = {"kind": kind, "request": request_text, "spec": spec, "file": rel,
                         "msg_id": (msg or {}).get("message_id"), "status": "taslak"}
    if prev_id and prev_id in st["drafts"]:
        st["drafts"][prev_id]["status"] = "yenilendi"


def handle_text(st, text, reply_to_id):
    t = text.strip()
    low = t.lower()
    if low in ("/start", "/yardim", "/help"):
        return send(HELP)
    if low == "/sayfalar":
        return send("📋 Takip edilenler:\n" + ("\n".join("@" + p for p in st["pages"]) or "boş"))
    m = re.match(r"/(ekle|sil)\s+@?([\w.]+)", low)
    if m:
        u = m.group(2)
        if m.group(1) == "ekle" and u not in st["pages"]:
            st["pages"].append(u)
        if m.group(1) == "sil" and u in st["pages"]:
            st["pages"].remove(u)
        return send(f"✅ Tamam. Takip listesi: {', '.join('@' + p for p in st['pages']) or 'boş'}")
    if low == "/oneri":
        send("🔎 Sayfaları tarıyorum…")
        return scan(st)

    if not ANTHROPIC_KEY:
        return send("✍️ İçerik üretimi Claude'da yapılıyor: gönderi linkini veya fikrini Claude sohbetine at.\n"
                    "Burada: /oneri · /sayfalar · /ekle kullaniciadi · /sil kullaniciadi")

    # Önizlemeye yanıt = düzeltme
    for did, d in st["drafts"].items():
        if reply_to_id and d.get("msg_id") == reply_to_id and d["status"] == "taslak":
            return produce(st, d["request"] + "\nDÜZELTME: " + t, d["kind"], d["spec"], did)

    kind = "reels" if re.search(r"\breels\b", low) else "gorsel"
    m = re.match(r"^(\d+)\b", t)
    if m and st.get("ideas") and 1 <= int(m.group(1)) <= len(st["ideas"]):
        idea = st["ideas"][int(m.group(1)) - 1]
        if not re.search(r"\b(reels|görsel|gorsel)\b", low):
            kind = idea.get("tur", "gorsel")
        return produce(st, idea.get("uret_metni") or idea["baslik"], kind)
    return produce(st, t, kind)


def handle_callback(st, cb):
    data = cb.get("data", "")
    tg("answerCallbackQuery", {"callback_query_id": cb["id"]})
    action, did = data.split(":", 1)
    d = st["drafts"].get(did)
    if not d or d["status"] != "taslak":
        return send(f"Taslak #{did} artık geçerli değil.")
    if action == "del":
        d["status"] = "iptal"
        (ROOT / d["file"]).unlink(missing_ok=True)
        return send(f"🗑 Taslak #{did} iptal edildi.")
    send(f"🚀 Taslak #{did} Instagram'a gönderiliyor…")
    link = publish(raw_url(d["file"]), caption_of(d["spec"]), "reels" if d["kind"] == "reels" else "image")
    d["status"] = "paylasildi"
    d["link"] = link
    (ROOT / d["file"]).unlink(missing_ok=True)
    send(f"✅ Paylaşıldı! {link}\n📩 DM otomasyonu: anahtar kelime ROTALINK")


def main():
    st = load_state()
    updates = tg("getUpdates", {"offset": st.get("offset", 0), "timeout": 0,
                                "allowed_updates": '["message","callback_query"]'}) or []
    for u in updates:
        st["offset"] = u["update_id"] + 1
        save_state(st)  # bir güncelleme hata verse bile tekrar işlenmesin
        msg = u.get("message")
        cb = u.get("callback_query")
        chat = str((msg or (cb or {}).get("message") or {}).get("chat", {}).get("id", ""))
        if not TG_CHAT_ID:
            send(f"Chat ID'n: {chat}\nBunu GitHub Secrets'a TELEGRAM_CHAT_ID olarak ekle.", chat_id=chat)
            continue
        if chat != TG_CHAT_ID:
            continue  # yalnızca senin sohbetin
        try:
            if cb:
                handle_callback(st, cb)
            elif msg and msg.get("text"):
                handle_text(st, msg["text"], (msg.get("reply_to_message") or {}).get("message_id"))
        except Exception as e:
            traceback.print_exc()
            send(f"⚠️ Hata: {e}")
        save_state(st)
    # eski taslakları sadeleştir
    if len(st["drafts"]) > 40:
        for k in sorted(st["drafts"], key=int)[:-40]:
            st["drafts"].pop(k)
    save_state(st)


if __name__ == "__main__":
    main()
