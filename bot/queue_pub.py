"""7) Zamanlı paylaşım kuyruğu: Telegram'dan gelen görsel/videoyu en iyi saatte rotalink_tr'ye paylaşır."""
import datetime as dt
import json

import requests

from common import (MEDIA_DIR, ROOT, TG_TOKEN, TR, now_tr, publish, raw_url, send, tg)

HOUR_CHOICES = (10, 13, 19, 21, 22)


def _download(file_id, dest):
    info = tg("getFile", {"file_id": file_id})
    if not info:
        raise RuntimeError("Telegram dosyası alınamadı (20 MB sınırı olabilir)")
    r = requests.get(f"https://api.telegram.org/file/bot{TG_TOKEN}/{info['file_path']}", timeout=300)
    r.raise_for_status()
    dest.write_bytes(r.content)
    return dest


def intake(st, msg):
    """Fotoğraf / video / dosya mesajını kuyruğa alır. Kuyruğa alındıysa True döner."""
    kind, file_id = None, None
    if msg.get("photo"):
        kind, file_id = "image", msg["photo"][-1]["file_id"]
    elif msg.get("video"):
        kind, file_id = "reels", msg["video"]["file_id"]
    elif msg.get("document"):
        mt = msg["document"].get("mime_type", "")
        if mt.startswith("image/"):
            kind, file_id = "image", msg["document"]["file_id"]
        elif mt.startswith("video/"):
            kind, file_id = "reels", msg["document"]["file_id"]
    if not kind:
        return False
    qid = str(st.get("next_q", 1))
    st["next_q"] = int(qid) + 1
    MEDIA_DIR.mkdir(exist_ok=True)
    if kind == "image":
        tmp = _download(file_id, MEDIA_DIR / f"q{qid}.src")
        from PIL import Image
        dest = MEDIA_DIR / f"q{qid}.jpg"
        Image.open(tmp).convert("RGB").save(dest, "JPEG", quality=93)
        tmp.unlink()
    else:
        dest = _download(file_id, MEDIA_DIR / f"q{qid}.mp4")
    item = {"id": qid, "kind": kind, "file": dest.relative_to(ROOT).as_posix(),
            "caption": msg.get("caption") or "", "due": None, "status": "bekliyor"}
    st.setdefault("queue", []).append(item)
    if msg.get("photo"):
        send("ℹ️ Fotoğraf olarak geldi, Telegram kaliteyi düşürmüş olabilir. En iyi kalite için 📎 → Dosya olarak gönder.")
    if not item["caption"]:
        st["await"] = f"caption:{qid}"
        send(f"📝 #{qid} alındı. Şimdi gönderi açıklamasını (caption) yaz:")
    else:
        ask_time(st, item)
    return True


def set_caption(st, qid, text):
    item = _get(st, qid)
    if not item:
        return send("Bu taslak bulunamadı.")
    item["caption"] = text
    ask_time(st, item)


def _next_slot(hours):
    now = now_tr()
    for add in range(0, 3):
        day = now.date() + dt.timedelta(days=add)
        for h in sorted(hours):
            t = dt.datetime(day.year, day.month, day.day, h, 0, tzinfo=TR)
            if t > now + dt.timedelta(minutes=20):
                return t
    return now + dt.timedelta(hours=1)


def ask_time(st, item):
    best = _next_slot(st.get("best_hours") or [19, 21])
    rows = [[{"text": "🚀 Şimdi paylaş", "callback_data": f"qnow:{item['id']}"},
             {"text": f"⭐ En iyi saat ({best.strftime('%H:%M')})", "callback_data": f"qbest:{item['id']}"}],
            [{"text": f"{h:02d}:00", "callback_data": f"qh{h}:{item['id']}"} for h in HOUR_CHOICES],
            [{"text": "❌ İptal", "callback_data": f"qdel:{item['id']}"}]]
    send(f"⏰ #{item['id']} ne zaman paylaşılsın?\n\n📝 {item['caption'][:300]}", buttons=rows)


def _get(st, qid):
    return next((q for q in st.get("queue", []) if q["id"] == qid and q["status"] == "bekliyor"), None)


def schedule(st, action, qid):
    item = _get(st, qid)
    if not item:
        return send(f"#{qid} artık beklemede değil.")
    if action == "qdel":
        item["status"] = "iptal"
        (ROOT / item["file"]).unlink(missing_ok=True)
        return send(f"🗑 #{qid} iptal edildi.")
    if action == "qnow":
        t = now_tr()
    elif action == "qbest":
        t = _next_slot(st.get("best_hours") or [19, 21])
    else:
        t = _next_slot([int(action[2:])])
    item["due"] = t.isoformat()
    when = "birkaç dakika içinde" if action == "qnow" else t.strftime("%d.%m %H:%M")
    send(f"✅ #{qid} sıraya alındı: {when} paylaşılacak.\n(GitHub gecikmesiyle 5-15 dk sapabilir.)")


def due_items(st):
    now = now_tr()
    return [q for q in st.get("queue", [])
            if q["status"] == "bekliyor" and q.get("due") and dt.datetime.fromisoformat(q["due"]) <= now]


def publish_due(st):
    for item in due_items(st):
        if not (ROOT / item["file"]).exists():
            item["status"] = "hata"
            send(f"⚠️ #{item['id']} dosyası bulunamadı.")
            continue
        try:
            link = publish(raw_url(item["file"]), item["caption"], item["kind"])
            item["status"] = "paylasildi"
            item["link"] = link
            (ROOT / item["file"]).unlink(missing_ok=True)
            send(f"✅ #{item['id']} rotalink_tr'de yayında! {link}\n📩 DM otomasyonu kelimesi: ROTALINK")
        except Exception as e:
            item["status"] = "hata"
            send(f"⚠️ #{item['id']} paylaşılamadı: {e}\nDosya kuyrukta duruyor; tekrar denemek için yeniden gönder.")
    st["queue"] = [q for q in st.get("queue", []) if q["status"] == "bekliyor"] + \
                  [q for q in st.get("queue", []) if q["status"] != "bekliyor"][-20:]


def show_queue(st):
    items = [q for q in st.get("queue", []) if q["status"] == "bekliyor"]
    if not items:
        return send("🗓 Kuyruk boş.\nPaylaşmak istediğin görseli/videoyu bana gönder (📎 Dosya olarak), açıklamasını yaz, saatini seç.")
    lines = ["🗓 PAYLAŞIM KUYRUĞU"]
    for q in items:
        due = dt.datetime.fromisoformat(q["due"]).strftime("%d.%m %H:%M") if q.get("due") else "saat seçilmedi"
        lines.append(f"#{q['id']} · {'🎬 Reels' if q['kind'] == 'reels' else '🖼 Görsel'} · ⏰ {due}\n   {q['caption'][:70]}")
    rows = [[{"text": f"❌ #{q['id']} iptal", "callback_data": f"qdel:{q['id']}"}] for q in items]
    send("\n".join(lines), buttons=rows)
