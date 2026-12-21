"""Instagram DM AI Asistanı — Rotalink bilgi bankası + Telegram'dan canlı eğitim ve yönetim.

Çalışma modları (st["ig_dm"]["mode"]):
- "onay"   : Gelen DM için Gemini cevabı hazırlar, Telegram'a ✅ Gönder / ❌ Atla butonuyla atar.
- "oto"    : Gelen DM'ye otomatik cevap verir ve Telegram'a kısa özet düşer.
- "kapali" : DM taraması yapmaz (varsayılan: "onay", kullanıcı Telegram'dan değiştirebilir).
"""
import datetime as dt
import json
import re
from pathlib import Path

import requests

from ai import claude, gemini
from common import (
    AI_KEY,
    GEMINI_KEY,
    IG_TOKEN,
    IG_USER_ID,
    ROOT,
    graph_get,
    graph_post,
    now_tr,
    own_profile,
    send,
)

KB_FILE = ROOT / "bot" / "dm_bilgi.md"
KAMPANYA_URL = "https://raw.githubusercontent.com/Serdarza/kampanya/main/kampanya.json"
MAX_IG_CHARS = 950
MAX_REPLIED_KEEP = 500
WINDOW_HOURS = 24  # Instagram API 24 saatlik standart yanıt penceresi
_kampanya_cache = None


def _cfg(st):
    c = st.setdefault("ig_dm", {})
    c.setdefault("mode", "onay")  # "oto" | "onay" | "kapali"
    c.setdefault("notes", [])     # Telegram'dan eklenen özel eğitim bilgileri
    c.setdefault("replied", [])   # Yanıtlanmış veya atlanmış Instagram message id listesi
    c.setdefault("pending", {})   # Onay bekleyen taslaklar: pid -> {...}
    c.setdefault("next_pid", 1)
    c.setdefault("stats", {"sent": 0, "skipped": 0, "last_check": ""})
    return c


def _load_kb(c):
    base = KB_FILE.read_text(encoding="utf-8") if KB_FILE.exists() else ""
    notes = c.get("notes") or []
    if notes:
        extra = "\n\n## Yöneticinin Eklediği Güncel Eğitim Notları\n" + "\n".join(
            f"- {n}" for n in notes
        )
        return base + extra
    return base


def _clean_for_ig(text):
    t = re.sub(r"\*\*(.*?)\*\*", r"\1", str(text or ""))
    t = re.sub(r"^#+\s*", "", t, flags=re.M).strip()
    if len(t) > MAX_IG_CHARS:
        t = t[: MAX_IG_CHARS - 3].rstrip() + "..."
    return t


def _ask_ai(system, user_text):
    if GEMINI_KEY:
        return gemini(system, user_text, web=False, max_tokens=600)
    if AI_KEY:
        return claude(system, user_text, web=False, max_tokens=600)
    raise RuntimeError("GEMINI_API_KEY veya ANTHROPIC_API_KEY tanımlı değil.")


def _norm_tr(text):
    t = str(text or "").translate(str.maketrans("İIĞÜŞÖÇığüşöç", "iigusocigusoc")).lower()
    return re.sub(r"[^a-z0-9\s]", " ", t)


def _load_campaigns():
    """Serdarza/kampanya/kampanya.json verisini çalışma boyunca bir kez çeker."""
    global _kampanya_cache
    if _kampanya_cache is not None:
        return _kampanya_cache
    try:
        r = requests.get(KAMPANYA_URL, timeout=15)
        r.raise_for_status()
        data = r.json()
        items = data.get("kampanyalar", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
        _kampanya_cache = items
    except Exception:
        _kampanya_cache = []
    return _kampanya_cache


def _match_campaigns(user_text, limit=5):
    """Kullanıcının DM sorusuna en alakalı canlı Keşfet kampanyalarını (yoksa en yenileri) döndürür."""
    items = _load_campaigns()
    if not items:
        return ""
    stop = {"merhaba", "selam", "var", "mi", "mu", "nasil", "nerede", "nedir", "icin", "ile", "bir", "bu", "ve", "de", "da", "link", "detay", "bilgi", "rotalink"}
    tokens = [w for w in _norm_tr(user_text).split() if len(w) >= 3 and w not in stop]

    scored = []
    for it in items:
        hay_title = _norm_tr(f"{it.get('baslik', '')} {it.get('kurum', '')} {' '.join(it.get('etiketler') or [])}")
        hay_desc = _norm_tr(it.get("aciklama", ""))
        score = 0
        for tok in tokens:
            if tok in hay_title:
                score += 4
            elif tok in hay_desc:
                score += 1
        if score > 0:
            scored.append((score, it))

    scored.sort(key=lambda x: x[0], reverse=True)
    picked = [x[1] for x in scored[:limit]] if scored else items[:limit]
    header = "Eşleşen Canlı Keşfet Kampanyaları" if scored else "En Güncel Keşfet Kampanyalarından Örnekler"

    lines = [f"## {header} (Kaynak: Keşfet > Kampanyalar)"]
    for it in picked:
        baslik = (it.get("baslik") or "").strip()
        kurum = (it.get("kurum") or "").strip()
        etiket = ", ".join(it.get("etiketler") or [])
        ozet = re.sub(r"\s+", " ", (it.get("aciklama") or "")).strip()[:180]
        meta = f" ({kurum}" + (f" · {etiket}" if etiket else "") + ")" if kurum else ""
        lines.append(f"- {baslik}{meta}: {ozet}")
    return "\n".join(lines)


def generate_dm_reply(st, user_text, history_lines=None):
    """Bilgi bankası + canlı Keşfet kampanyaları + Telegram eğitim notlarıyla Instagram DM cevabı üretir."""
    c = _cfg(st)
    kb = _load_kb(c)
    live_campaigns = _match_campaigns(user_text, limit=5)
    system = (
        "Aşağıdaki Rotalink bilgi bankasını ve canlı Keşfet kampanyalarını kullanarak Instagram DM üzerinden gelen mesajı Türkçe yanıtla.\n"
        "Kurallar:\n"
        "- Kısa, samimi, net ve Instagram DM sohbetine uygun yaz (2-4 cümle, en fazla 900 karakter).\n"
        "- Markdown işaretleri (**, #, `) kullanma, düz metin yaz.\n"
        "- Kullanıcıyı öncelikle https://rotalink.tr/ adresinden uygulamayı indirmeye ve uygulamadaki ilgili bölüme (Sosyal Tesisler veya Keşfet > Kampanyalar) yönlendir.\n"
        "- Sadece bilgi bankasındaki ve canlı listedeki doğrulanmış bilgileri kullan; fiyat veya kampanya uydurma.\n\n"
        f"{kb}\n\n"
        f"{live_campaigns}"
    )
    if history_lines:
        prompt = "Önceki kısa sohbet:\n" + "\n".join(history_lines[-4:]) + f"\n\nSon kullanıcı mesajı:\n{user_text}"
    else:
        prompt = f"Kullanıcı mesajı:\n{user_text}"
    return _clean_for_ig(_ask_ai(system, prompt))


def _remember_mid(c, mid):
    if not mid:
        return
    rep = c.setdefault("replied", [])
    if mid not in rep:
        rep.append(mid)
    if len(rep) > MAX_REPLIED_KEEP:
        del rep[:-MAX_REPLIED_KEEP]


def _parse_iso(ts):
    if not ts:
        return None
    try:
        return dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except Exception:
        return None


def _own_identity(c):
    if c.get("own_id") and c.get("own_username"):
        return str(c["own_id"]), str(c["own_username"]).lower()
    try:
        prof = own_profile()
        c["own_id"] = str(prof.get("id") or IG_USER_ID)
        c["own_username"] = str(prof.get("username") or "rotalink_tr").lower()
    except Exception:
        c["own_id"] = str(IG_USER_ID)
        c["own_username"] = "rotalink_tr"
    return c["own_id"], c["own_username"]


def _is_own_sender(sender, own_id, own_username):
    sid = str((sender or {}).get("id") or "")
    suname = str((sender or {}).get("username") or "").lower()
    return (sid and sid == own_id) or (suname and suname == own_username)


def send_ig_dm(recipient_id, text):
    """Facebook Page token'ı (IG_ACCESS_TOKEN) üzerinden Instagram DM yanıtı gönderir."""
    return graph_post(
        "me/messages",
        {
            "recipient": json.dumps({"id": str(recipient_id)}),
            "message": json.dumps({"text": _clean_for_ig(text)}, ensure_ascii=False),
        },
    )


def _fetch_conversations(limit=15):
    return graph_get(
        "me/conversations",
        {
            "platform": "instagram",
            "fields": "id,updated_time,participants,messages.limit(6){id,from,message,created_time}",
            "limit": limit,
        },
    ).get("data", [])


def _is_permission_error(err_text):
    low = str(err_text).lower()
    return any(
        k in low
        for k in (
            "instagram_manage_messages",
            "pages_messaging",
            "permission",
            "capability",
            "(#3)",
            "(#10)",
            "(#200)",
        )
    )


def check_inbox(st, quiet=True):
    """Gelen Instagram DM'lerini kontrol eder; moda göre otomatik yanıtlar veya Telegram'da onaya sunar."""
    c = _cfg(st)
    mode = c.get("mode", "onay")
    if mode == "kapali" and quiet:
        return 0
    if not IG_TOKEN:
        if not quiet:
            send("⚠️ IG_ACCESS_TOKEN tanımlı değil.")
        return 0

    c["stats"]["last_check"] = now_tr().strftime("%d.%m %H:%M")

    try:
        convs = _fetch_conversations(limit=15)
    except Exception as e:
        msg = str(e)
        if _is_permission_error(msg):
            if not quiet or not c.get("perm_warned"):
                c["perm_warned"] = True
                send(
                    "🔐 Instagram DM okumak için mevcut IG_ACCESS_TOKEN'a DM izni eklenmesi gerekiyor.\n\n"
                    "1) Graph API Explorer'da uygulamanı seç.\n"
                    "2) İzinlere şunları ekle: instagram_manage_messages, pages_messaging (mevcut izinlerle birlikte).\n"
                    "3) Token'ı Extend edip me/accounts → sayfa access_token'ını GitHub Secrets > IG_ACCESS_TOKEN olarak güncelle.\n\n"
                    f"Meta yanıtı: {msg[:240]}"
                )
        elif not quiet:
            send(f"⚠️ Instagram DM okuma hatası: {msg[:300]}")
        return 0

    c["perm_warned"] = False
    own_id, own_username = _own_identity(c)
    replied_set = set(c.get("replied") or [])
    pending_mids = {p.get("mid") for p in (c.get("pending") or {}).values()}
    now_utc = dt.datetime.now(dt.timezone.utc)
    handled = 0

    for conv in convs:
        msgs = (conv.get("messages") or {}).get("data") or []
        if not msgs:
            continue
        latest = msgs[0]
        mid = latest.get("id")
        text = (latest.get("message") or "").strip()
        sender = latest.get("from") or {}
        sender_id = str(sender.get("id") or "")
        sender_name = sender.get("username") or sender.get("name") or sender_id

        if not mid or not text or not sender_id:
            continue
        if _is_own_sender(sender, own_id, own_username):
            continue
        if mid in replied_set or mid in pending_mids:
            continue

        created = _parse_iso(latest.get("created_time"))
        if created and (now_utc - created).total_seconds() > WINDOW_HOURS * 3600:
            _remember_mid(c, mid)  # 24 saati geçmiş eski mesajı bir daha tarama
            continue

        # Son birkaç mesajı kısa bağlam olarak derle (eskiden yeniye)
        history = []
        for m in reversed(msgs[1:5]):
            mt = (m.get("message") or "").strip()
            if not mt:
                continue
            who = "Rotalink" if _is_own_sender(m.get("from"), own_id, own_username) else "Kullanıcı"
            history.append(f"{who}: {mt[:300]}")

        try:
            reply_text = generate_dm_reply(st, text, history_lines=history)
        except Exception as e:
            if not quiet:
                send(f"⚠️ DM cevap üretme hatası (@{sender_name}): {e}")
            continue

        if mode == "oto":
            try:
                send_ig_dm(sender_id, reply_text)
                _remember_mid(c, mid)
                c["stats"]["sent"] = c["stats"].get("sent", 0) + 1
                handled += 1
                send(
                    f"💬 Otomatik DM yanıtlandı (@{sender_name})\n"
                    f"👤 Soru: {text[:220]}\n"
                    f"🤖 Cevap: {reply_text[:400]}"
                )
            except Exception as e:
                send(f"⚠️ DM gönderilemedi (@{sender_name}): {e}")
        else:
            pid = str(c.get("next_pid", 1))
            c["next_pid"] = int(pid) + 1
            c["pending"][pid] = {
                "mid": mid,
                "sender_id": sender_id,
                "username": sender_name,
                "incoming": text[:500],
                "reply": reply_text,
            }
            handled += 1
            buttons = [
                [
                    {"text": "✅ Gönder", "callback_data": f"dm:send:{pid}"},
                    {"text": "❌ Atla", "callback_data": f"dm:skip:{pid}"},
                ]
            ]
            send(
                f"📩 Yeni Instagram DM (#{pid}) — @{sender_name}\n"
                f"👤 Mesaj:\n{text[:400]}\n\n"
                f"🤖 Önerilen Cevap:\n{reply_text}",
                buttons=buttons,
            )

    if not quiet and handled == 0:
        send("✅ Yeni bekleyen Instagram DM bulunamadı.")
    return handled


def show_panel(st):
    c = _cfg(st)
    mode_labels = {
        "oto": "🤖 Otomatik (anında cevaplar)",
        "onay": "👁 Onaylı (önce Telegram'da sorar)",
        "kapali": "⏸ Kapalı",
    }
    mode = c.get("mode", "onay")
    stats = c.get("stats") or {}
    notes = c.get("notes") or []
    pending_count = len(c.get("pending") or {})

    text = (
        "💬 INSTAGRAM DM ASİSTANI\n\n"
        f"• Durum: {mode_labels.get(mode, mode)}\n"
        f"• Gönderilen yanıt: {stats.get('sent', 0)} · Atlanan: {stats.get('skipped', 0)}\n"
        f"• Onay bekleyen: {pending_count}\n"
        f"• Ek eğitim notu: {len(notes)} adet\n"
        f"• Son kontrol: {stats.get('last_check') or 'henüz yapılmadı'}\n\n"
        "Bilgi bankası: bot/dm_bilgi.md + Telegram'dan eklediğin notlar."
    )
    buttons = [
        [
            {"text": "🤖 Otomatik yap", "callback_data": "dm:mode:oto"},
            {"text": "👁 Onaylı yap", "callback_data": "dm:mode:onay"},
            {"text": "⏸ Durdur", "callback_data": "dm:mode:kapali"},
        ],
        [
            {"text": "🔄 DM'leri kontrol et", "callback_data": "dm:check"},
            {"text": "🧪 Botu test et", "callback_data": "dm:test"},
        ],
        [
            {"text": "📚 Bilgi ekle (eğit)", "callback_data": "dm:egit"},
            {"text": "📋 Eğitim notları", "callback_data": "dm:notes"},
        ],
    ]
    return send(text, buttons=buttons)


def on_train_text(st, text):
    c = _cfg(st)
    note = text.strip()
    if not note:
        return send("⚠️ Boş not eklenmedi.")
    c.setdefault("notes", []).append(note)
    return send(
        f"✅ Eğitim notu eklendi (toplam {len(c['notes'])} not):\n• {note}\n\n"
        "Bot bundan sonraki tüm Instagram DM yanıtlarında bu bilgiyi kullanacak."
    )


def on_test_text(st, text):
    send("🧪 Instagram kullanıcısı gibi test ediyorum…")
    reply = generate_dm_reply(st, text)
    return send(
        f"👤 Test sorusu:\n{text[:300]}\n\n"
        f"🤖 Botun vereceği DM cevabı:\n{reply}\n\n"
        "Cevabı geliştirmek istersen 💬 Instagram DM → 📚 Bilgi ekle ile yeni kural yazabilirsin."
    )


def handle(st, payload):
    """Telegram callback yönlendiricisi (dm:<action>[:arg])."""
    c = _cfg(st)
    parts = payload.split(":", 1)
    cmd = parts[0]
    arg = parts[1] if len(parts) > 1 else ""

    if cmd == "panel":
        return show_panel(st)
    if cmd == "mode" and arg in ("oto", "onay", "kapali"):
        c["mode"] = arg
        return show_panel(st)
    if cmd == "check":
        send("🔄 Instagram DM kutusu kontrol ediliyor…")
        return check_inbox(st, quiet=False)
    if cmd == "test":
        st["await"] = "dm_test"
        return send(
            "🧪 Instagram'dan bir kullanıcı yazmış gibi örnek bir mesaj gönder\n"
            "(örn: «uygulama ücretsiz mi, iphone linki atar mısınız?»):"
        )
    if cmd == "egit":
        st["await"] = "dm_egit"
        return send(
            "📚 Bota öğretmek istediğin yeni bilgiyi veya kuralı yaz\n"
            "(örn: «Ramazan kampanyası boyunca PRO üyelik %30 indirimli» veya «Fiyat soranlara önce rotalink.tr/indir linkini ver»):"
        )
    if cmd == "notes":
        notes = c.get("notes") or []
        if not notes:
            return send("📋 Henüz Telegram'dan eklenmiş eğitim notu yok. Temel bilgi bankası (bot/dm_bilgi.md) aktif.")
        lines = "\n".join(f"{i + 1}. {n}" for i, n in enumerate(notes))
        return send(
            f"📋 Ek Eğitim Notları ({len(notes)}):\n{lines}",
            buttons=[[{"text": "🗑 Son notu sil", "callback_data": "dm:delnote"}]],
        )
    if cmd == "delnote":
        notes = c.get("notes") or []
        if notes:
            removed = notes.pop()
            return send(f"🗑 Silindi: {removed}")
        return send("Silinecek not yok.")
    if cmd == "send":
        item = (c.get("pending") or {}).pop(arg, None)
        if not item:
            return send("Bu DM taslağı zaten işlenmiş.")
        try:
            send_ig_dm(item["sender_id"], item["reply"])
            _remember_mid(c, item.get("mid"))
            c["stats"]["sent"] = c["stats"].get("sent", 0) + 1
            return send(f"✅ @{item['username']} kullanıcısına Instagram DM gönderildi.")
        except Exception as e:
            c["pending"][arg] = item  # başarısızsa tekrar denenebilsin
            return send(f"⚠️ DM gönderilemedi: {e}")
    if cmd == "skip":
        item = (c.get("pending") or {}).pop(arg, None)
        if not item:
            return send("Bu DM taslağı zaten işlenmiş.")
        _remember_mid(c, item.get("mid"))
        c["stats"]["skipped"] = c["stats"].get("skipped", 0) + 1
        return send(f"⏭ @{item['username']} mesajı atlandı.")
    return show_panel(st)
