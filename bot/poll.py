"""Telegram mesajlarını okur: menü butonları, analizler, paylaşım kuyruğu, (API varsa) içerik üretimi."""
import json
import os
import re
import subprocess
import time
import traceback

import extras
import insights
import queue_pub
import studio
import tesisler
from ai import make_carousel_spec, make_spec
from common import (AI_KEY, MEDIA_DIR, ROOT, TG_CHAT_ID, load_state, publish, publish_carousel, raw_url, save_state,
    send_album,
                    send, send_file, tg)
from render import png_to_jpg, png_to_reels, render_png
from scan import scan

B = {
    "oneri": "🔎 En çok beğenilenler", "son24": "🕐 Son 24 saat",
    "perf": "📊 Performansım",
    "rapor": "📈 Haftalık rapor", "firsat": "🎯 Konu fırsatları",
    "fiyat": "💰 Fiyat değişiklikleri", "takvim": "⏰ Özel günler",
    "iste": "✍️ İçerik iste",
    "liste": "📋 Takip listesi", "ekle": "➕ Sayfa ekle", "sil": "➖ Sayfa sil",
    "mail": "📧 Kurumlara mail",
    "dm": "💬 Instagram DM",
    "yardim": "❓ Yardım",
}
LEGACY = {"🔎 öneri al": "oneri", "/oneri": "oneri", "/sayfalar": "liste", "/start": "yardim",
          "/yardim": "yardim", "/help": "yardim", "🔥 viral kontrol": "son24", "/son24": "son24",
          "/viral": "viral", "/dm": "dm"}
KEYBOARD = json.dumps({"keyboard": [
    [{"text": B["oneri"]}, {"text": B["son24"]}],
    [{"text": B["perf"]}, {"text": B["rapor"]}],
    [{"text": B["firsat"]}, {"text": B["iste"]}],
    [{"text": B["fiyat"]}, {"text": B["takvim"]}],
    [{"text": B["mail"]}, {"text": B["dm"]}],
    [{"text": B["liste"]}, {"text": B["ekle"]}, {"text": B["sil"]}]],
    "resize_keyboard": True, "is_persistent": True})

HELP = """🤖 ROTALINK BÜYÜME ASİSTANI

📈 RAKİPTEN ÖĞREN
🔎 En çok beğenilenler — rakiplerin son 30 günde normalinin en çok üstüne çıkan gönderileri
🕐 Son 24 saat — takip ettiğin sayfaların son 24 saatte paylaştığı tüm gönderiler (yeniden eskiye)
📈 Haftalık rapor — rakiplerin en iyi gün/saat/format/kelimeleri + takipçi artışı (her Pazartesi)
🎯 Konu fırsatları — rakipte normalinin üstünde tutan, senin hiç işlemediğin konular

📊 KENDİ HESABIN
📊 Performansım — son 48 saat: izlenme, erişim, kaydetme, paylaşım + en iyi saatler (her sabah)

⚡ İŞİNİ KOLAYLAŞTIR
✍️ Kartın altındaki "Rotalink için üret" ya da ✍️ İçerik iste — yapay zekâ araştırır, görseli hazırlar, önizleme 1-3 dk'da gelir
✏️ Önizlemeye yanıt yazarsan düzeltir · ✅ Paylaş ile rotalink_tr'de yayınlanır
💰 Fiyat değişiklikleri — Rotalink verisinde tarifesi değişen tesisler = içerik fırsatı (her sabah)
⏰ Özel günler — tatil/bayram öncesi 30-14-5 gün kala hatırlatma

📧 Kurumlara mail — rotalinkinfo@gmail.com'dan kurumlara tanıtım maili (önizleme, başlat/durdur, durum)
💬 Instagram DM — gelen DM'lere yapay zekâ cevabı, Telegram'dan botu eğitme ve canlı test

📋 ➕ ➖ Takip listesini yönet
⏱ İlk mesaja cevap ~1 dk sürer; sonraki 5 dakika butonlar anında çalışır."""


def menu(text):
    """Mesajı alttaki sabit butonlarla birlikte gönderir."""
    return tg("sendMessage", {"chat_id": TG_CHAT_ID, "text": text, "reply_markup": KEYBOARD,
                              "disable_web_page_preview": "true"})


def caption_of(spec):
    return spec.get("gonderi_metni", "")


def ensure_render_tools():
    """Görsel çizimi için tarayıcı/ffmpeg/fontları sadece ilk üretimde kurar (normal butonlar hızlı kalsın)."""
    try:
        import playwright  # noqa: F401
        if subprocess.run(["which", "ffmpeg"], capture_output=True).returncode == 0 or os.name == "nt":
            return
    except ImportError:
        pass
    send("🧰 İlk üretim: çizim araçları kuruluyor (1-2 dk)…")
    subprocess.run(["bash", str(ROOT / "scripts" / "setup.sh")], cwd=ROOT, check=True)
    import importlib
    importlib.invalidate_caches()


def card_request(card):
    cap = (card.get("caption") or "")[:1800]
    return (f"Rakip gönderisi (@{card.get('sayfa')}, ❤️ {card.get('like_count')}):\n{cap}\n\n"
            "Bu gönderinin konusunu Rotalink için ÖZGÜN bir içeriğe çevir. Rakibin metnini ve tasarımını kopyalama; "
            "aynı konuyu Rotalink verisi ve kendi kurgunla anlat. Gönderi reklam/özel işletme ise aynı il veya "
            "bölgedeki uygun KAMU tesisleriyle benzer bir içerik kur.")


def produce(st, request_text, kind, previous=None, prev_id=None, card=None):
    send(f"⏳ Hazırlıyorum ({'Reels' if kind == 'reels' else 'görsel'})… "
         + ("rakip görselini okuyup tesisleri araştırıyorum, " if card else "tesisleri araştırıyorum, ") + "2-4 dk.")
    ensure_render_tools()
    spec = make_spec(request_text, kind, previous, card)
    did = str(st.get("next_draft", 1))
    st["next_draft"] = int(did) + 1
    MEDIA_DIR.mkdir(exist_ok=True)
    png = render_png(spec, MEDIA_DIR / f"d{did}.png", "reels" if kind == "reels" else "post")
    if kind == "reels":  # aynı görsel, 10 sn sabit video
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


def produce_carousel(st, request_text, n, previous=None, prev_id=None, card=None):
    send(f"⏳ {n} görsellik kaydırmalı gönderi hazırlanıyor… "
         + ("rakip görselini okuyup tesisleri araştırıyorum, " if card else "tesisleri araştırıyorum, ") + "2-4 dk.")
    ensure_render_tools()
    from carousel import render_carousel
    spec = make_carousel_spec(request_text, n, previous, card)
    did = str(st.get("next_draft", 1))
    st["next_draft"] = int(did) + 1
    paths = render_carousel(spec, MEDIA_DIR, f"d{did}")
    send_album(paths)
    msg = send(f"🖼 Taslak #{did} · {len(paths)} görsel, kaydırmalı gönderi\n"
               "✏️ Düzeltmek için bu mesaja YANIT yaz (ör. «3. görselde saati 15:00 yap»).",
               buttons=[[{"text": "✅ Paylaş", "callback_data": f"pub:{did}"},
                         {"text": "❌ İptal", "callback_data": f"del:{did}"}]])
    send(caption_of(spec))
    notes = spec.get("emin_olunmayan") or []
    src = spec.get("kaynaklar") or []
    if notes or src:
        send("ℹ️ Emin olunmayan: " + ("; ".join(notes) or "yok") + "\n📚 Kaynaklar:\n" + "\n".join(src[:6]))
    files = [pp.relative_to(ROOT).as_posix() for pp in paths]
    st["drafts"][did] = {"kind": "carousel", "n": n, "request": request_text, "spec": spec, "file": files[0],
                         "files": files, "msg_id": (msg or {}).get("message_id"), "status": "taslak"}
    if prev_id and prev_id in st["drafts"]:
        old = st["drafts"][prev_id]
        old["status"] = "yenilendi"
        for f in old.get("files") or []:
            (ROOT / f).unlink(missing_ok=True)


COUNT_RE = re.compile(r"\b(\d{1,2})\s*(?:görsel|gorsel|resim|slayt|sayfa|fotoğraf|foto)", re.I)


def closed_cmd(st, m):
    """«kapalı: Kayseri Öğretmenevi» → bu tesis içeriklerde asla kullanılmaz. «açık: …» geri alır."""
    lst = st.setdefault("kapali", [])
    if m:
        name = m.group(2).strip()
        if m.group(1).lower() in ("açık", "acik"):
            lst[:] = [x for x in lst if x.lower() != name.lower()]
            msg = f"✅ «{name}» tekrar kullanılabilir."
        elif name.lower() not in [x.lower() for x in lst]:
            lst.append(name)
            msg = f"🚫 «{name}» kapalı olarak işaretlendi; içeriklerde artık kullanılmayacak."
        else:
            msg = f"«{name}» zaten kapalı listesinde."
    else:
        msg = "🚫 Kapalı/yıkık tesisler:"
    tesisler.EXTRA_CLOSED = list(lst)
    tesisler._cache.clear()
    return send(msg + "\n" + ("\n".join("• " + x for x in lst) or "(liste boş)")
                + "\n\nEklemek: «kapalı: Tesis Adı» · Çıkarmak: «açık: Tesis Adı»")


def handle_text(st, text, reply_to_id):
    t = text.strip()
    low = t.lower()
    waiting = st.pop("await", None)
    cmd = next((k for k, v in B.items() if v.lower() == low), None) or LEGACY.get(low)
    m = re.match(r"^(kapal[ıi]|kapandı|yıkıldı|açık|acik)\s*[:：]\s*(.+)$", t, re.I)
    if m or low in ("kapalılar", "kapalilar", "kapalı", "kapali"):
        return closed_cmd(st, m)
    if cmd == "yardim":
        return menu(HELP)
    if cmd == "mail":
        import mailer
        return mailer.handle(st, "stat")
    if cmd == "dm":
        import ig_dm
        return ig_dm.show_panel(st)
    if cmd == "liste":
        return menu("📋 Takip edilenler:\n" + ("\n".join("@" + p for p in st["pages"]) or "boş"))
    if cmd == "ekle":
        st["await"] = "ekle"
        return send("✍️ Eklenecek Instagram kullanıcı adını ya da profil linkini yaz:")
    if cmd == "sil":
        if not st["pages"]:
            return menu("Takip listesi boş.")
        rows = [[{"text": f"❌ @{p}", "callback_data": f"rm:{p}"}] for p in st["pages"]]
        return send("Hangisini çıkarayım?", buttons=rows)
    if cmd == "oneri":
        send("🔎 Rakipleri tarıyorum…")
        return scan(st)
    if cmd == "son24":
        send("🕐 Takip ettiğin sayfaların son 24 saatteki gönderilerine bakıyorum…")
        return insights.last_24h(st)
    if cmd == "viral":
        send("🔥 Viral kontrol yapıyorum…")
        return insights.check_viral(st, quiet=False)
    if cmd == "perf":
        send("📊 rotalink_tr istatistiklerini topluyorum… (1 dk)")
        return insights.own_daily(st)
    if cmd == "firsat":
        send("🎯 Rakiplerde tutan konuları seninkilerle karşılaştırıyorum… (1 dk)")
        import analysis
        comp, errors = insights._fetch_competitors(st)
        analysis.record(st, comp)
        from common import own_media
        return analysis.send_gaps(st, comp, own_media(100))
    if cmd == "rapor":
        send("📈 Haftalık rapor hazırlanıyor…")
        return insights.weekly_report(st)
    if cmd == "iste":
        st["await"] = "istek"
        return send("✍️ Ne hazırlayayım? Konuyu yaz.\n"
                    "• «5 görsel …» yazarsan kaydırmalı gönderi (3-10 görsel)\n"
                    "• «reels …» yazarsan 10 sn Reels\n"
                    "• ikisi de yoksa tek görsel\n"
                    "Tesisler yalnızca Rotalink verisinden alınır. Kapanan bir tesisi «kapalı: Tesis Adı» yazarak bildir.\n"
                    "Örn: «5 görsel Kızılcahamam öğretmenevi» · «reels İzmir'de denize yakın öğretmenevi»")
    if cmd == "fiyat":
        send("💰 Rotalink fiyat verisini kontrol ediyorum…")
        return extras.price_changes(manual=True)
    if cmd == "takvim":
        return extras.reminders(st, manual=True)
    if waiting == "mailekle":
        import mailer
        return mailer.on_text(st, t)
    if waiting == "dm_egit":
        import ig_dm
        return ig_dm.on_train_text(st, t)
    if waiting == "dm_test":
        import ig_dm
        return ig_dm.on_test_text(st, t)
    if not waiting and "@" in t:
        import mailer
        if mailer.looks_like_list(t):  # sadece adres yapıştırıldıysa doğrudan ekle
            return mailer.on_text(st, t)
    if waiting and waiting.startswith("caption:"):
        return queue_pub.set_caption(st, waiting.split(":", 1)[1], t)
    if waiting == "istek" and not AI_KEY:
        kind = "reels" if re.search(r"\breels\b", low) else "gorsel"
        return studio.create(st, kind, text=t)
    if waiting == "ekle":
        m = re.search(r"instagram\.com/([\w.]+)", t) or re.match(r"@?([\w.]+)$", t)
        if not m:
            return menu("⚠️ Kullanıcı adını anlayamadım. Tekrar ➕ Sayfa ekle'ye bas.")
        u = m.group(1).lower()
        if u not in st["pages"]:
            st["pages"].append(u)
        return menu(f"✅ @{u} eklendi. Takip listesi: {', '.join('@' + p for p in st['pages'])}")
    m = re.match(r"/(ekle|sil)\s+@?([\w.]+)", low)
    if m:
        u = m.group(2)
        if m.group(1) == "ekle" and u not in st["pages"]:
            st["pages"].append(u)
        if m.group(1) == "sil" and u in st["pages"]:
            st["pages"].remove(u)
        return send(f"✅ Tamam. Takip listesi: {', '.join('@' + p for p in st['pages']) or 'boş'}")

    if not AI_KEY:
        for did, d in st["drafts"].items():
            if reply_to_id and d.get("msg_id") == reply_to_id and d["status"] == "taslak":
                return studio.create(st, d["kind"], text=t, revise_of=did)
        return menu("Yeni içerik için ✍️ İçerik iste'ye bas; bir taslağı düzeltmek için önizleme mesajına YANIT yaz.\n"
                    "Aşağıdaki butonları kullanabilirsin.")

    # Önizlemeye yanıt = düzeltme
    for did, d in st["drafts"].items():
        if reply_to_id and d.get("msg_id") == reply_to_id and d["status"] == "taslak":
            if d["kind"] == "carousel":
                return produce_carousel(st, d["request"] + "\nDÜZELTME: " + t, d.get("n", 5), d["spec"], did)
            return produce(st, d["request"] + "\nDÜZELTME: " + t, d["kind"], d["spec"], did)

    kind = "reels" if re.search(r"\breels\b", low) else "gorsel"
    m = re.fullmatch(r"(\d+)\.?\s*(?:reels|görsel|gorsel)?", low)  # yalnızca «3» / «3 reels» = fikir numarası
    if m and st.get("ideas") and 1 <= int(m.group(1)) <= len(st["ideas"]):
        idea = st["ideas"][int(m.group(1)) - 1]
        if not re.search(r"\b(reels|görsel|gorsel)\b", low):
            kind = idea.get("tur", "gorsel")
        return produce(st, idea.get("uret_metni") or idea["baslik"], kind)
    m = COUNT_RE.search(t)
    if kind != "reels" and (m or re.search(r"kaydırmalı|carousel|gönderi", low)):
        n = min(max(int(m.group(1)) if m else 5, 3), 10)
        return produce_carousel(st, t, n)
    return produce(st, t, kind)


def handle_callback(st, cb):
    data = cb.get("data", "")
    tg("answerCallbackQuery", {"callback_query_id": cb["id"]})
    action, did = data.split(":", 1)
    if action == "mail":
        import mailer
        return mailer.handle(st, did)
    if action == "dm":
        import ig_dm
        return ig_dm.handle(st, did)
    if action == "gen":
        return studio.ask_kind(st, did)
    if action == "gc":
        return studio.ask_count(st, did)
    if action.startswith("gn") and action[2:].isdigit():
        card = (st.get("cards") or {}).get(did)
        if not card:
            return send("Bu kartın bilgisi bulunamadı (çok eski olabilir). 🔎 ile listeyi yenile.")
        if not AI_KEY:
            return send("Kaydırmalı gönderi için Gemini anahtarı gerekli (GEMINI_API_KEY).")
        return produce_carousel(st, card_request(card), int(action[2:]), card=card)
    if action in ("gi", "gr"):
        kind = "reels" if action == "gr" else "gorsel"
        if AI_KEY:
            card = (st.get("cards") or {}).get(did)
            if not card:
                return send("Bu kartın bilgisi bulunamadı (çok eski olabilir). 🔎 ile listeyi yenile.")
            return produce(st, card_request(card), kind, card=card)
        return studio.create(st, kind, mid=did)
    if action == "rq":
        return studio.cancel(st, did)
    if action.startswith("q"):
        return queue_pub.schedule(st, action, did)
    if action == "rm":
        if did in st["pages"]:
            st["pages"].remove(did)
        return menu(f"🗑 @{did} çıkarıldı. Takip listesi: {', '.join('@' + p for p in st['pages']) or 'boş'}")
    d = st["drafts"].get(did)
    if not d or d["status"] != "taslak":
        return send(f"Taslak #{did} artık geçerli değil.")
    if action == "dbest":
        item = {"id": f"t{did}", "kind": "reels" if d["kind"] == "reels" else "image", "file": d["file"],
                "caption": caption_of(d["spec"]), "due": None, "status": "bekliyor"}
        st.setdefault("queue", []).append(item)
        d["status"] = "kuyrukta"
        return queue_pub.schedule(st, "qbest", item["id"])
    files = d.get("files") or [d["file"]]
    if action == "del":
        d["status"] = "iptal"
        for f in files:
            (ROOT / f).unlink(missing_ok=True)
        return send(f"🗑 Taslak #{did} iptal edildi.")
    send(f"🚀 Taslak #{did} Instagram'a gönderiliyor…")
    if d["kind"] == "carousel":
        link = publish_carousel([raw_url(f) for f in files], caption_of(d["spec"]))
    else:
        link = publish(raw_url(d["file"]), caption_of(d["spec"]), "reels" if d["kind"] == "reels" else "image")
    d["status"] = "paylasildi"
    d["link"] = link
    for f in files:
        (ROOT / f).unlink(missing_ok=True)
    send(f"✅ Paylaşıldı! {link}\n📩 DM otomasyonu: anahtar kelime ROTALINK")


# Canlı mod: ilk mesajdan sonra bot birkaç dakika açık kalır ve Telegram'ı uzun bekleme
# (long polling) ile dinler; bu sürede butonlar 1-2 saniyede cevap verir.
IDLE_SECONDS = int(os.environ.get("LIVE_IDLE_SECONDS", "300"))   # son mesajdan sonra bu kadar bekler
MAX_SECONDS = int(os.environ.get("LIVE_MAX_SECONDS", "1200"))    # tek çalışmanın üst sınırı


def process(st, updates):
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
            elif msg and (msg.get("photo") or msg.get("video") or msg.get("document")):
                menu("ℹ️ Görsel/video kabul etmiyorum. Yeni içerik için ✍️ İçerik iste'ye bas.")
            elif msg and msg.get("text"):
                handle_text(st, msg["text"], (msg.get("reply_to_message") or {}).get("message_id"))
        except Exception as e:
            traceback.print_exc()
            send(f"⚠️ Hata: {e}")
        save_state(st)


def get_updates(st, wait):
    return tg("getUpdates", {"offset": st.get("offset", 0), "timeout": wait,
                             "allowed_updates": '["message","callback_query"]'}, timeout=wait + 15) or []


def checkpoint(msg):
    """Durumu repoya yazar; böylece canlı mod sürerken yapılan işler kaybolmaz."""
    if os.environ.get("GITHUB_ACTIONS"):
        subprocess.run(["bash", str(ROOT / "scripts" / "commit.sh"), msg], cwd=ROOT)


def main():
    st = load_state()
    tesisler.EXTRA_CLOSED = st.setdefault("kapali", ["Kayseri Öğretmenevi"])
    # Önce saati gelen paylaşımlar (dosyaları önceki çalıştırmada repoya yüklenmiş olur)
    try:
        queue_pub.publish_due(st)
    except Exception as e:
        traceback.print_exc()
        send(f"⚠️ Kuyruk hatası: {e}")
    try:
        studio.import_outbox(st)
    except Exception as e:
        traceback.print_exc()
        send(f"⚠️ Taslak önizleme hatası: {e}")
    try:
        import ig_dm
        ig_dm.check_inbox(st, quiet=True)
    except Exception as e:
        traceback.print_exc()
    save_state(st)

    started = last = time.time()
    first = get_updates(st, 0)
    if first:
        process(st, first)
        checkpoint("bot - mesajlar işlendi")
    while True:
        now = time.time()
        if now - last >= IDLE_SECONDS or now - started >= MAX_SECONDS:
            break
        wait = int(min(25, IDLE_SECONDS - (now - last), MAX_SECONDS - (now - started)))
        if wait < 1:
            break
        t0 = time.time()
        try:
            updates = get_updates(st, wait)
        except Exception as e:
            print("getUpdates hatası:", e)
            time.sleep(3)
            continue
        if not updates and time.time() - t0 < 1:
            time.sleep(2)  # Telegram hata/çakışma ile hemen döndüyse boşa dönmesin
        if updates:
            process(st, updates)
            last = time.time()
            checkpoint("bot - mesajlar işlendi")

    # eski taslakları sadeleştir
    if len(st["drafts"]) > 40:
        for k in sorted(st["drafts"], key=int)[:-40]:
            st["drafts"].pop(k)
    save_state(st)


if __name__ == "__main__":
    main()
