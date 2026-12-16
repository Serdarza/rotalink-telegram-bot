"""Fiyat değişikliği alarmı ve tatil/özel gün hatırlatıcısı."""
import datetime as dt
import hashlib
import json
from pathlib import Path

import requests

from common import ROOT, now_tr, send

ROTALINK_DATA = "https://raw.githubusercontent.com/Serdarza/rotalink-data/main/fiyatlar.json"
HASH_FILE = ROOT / "state" / "fiyat_hash.json"
TAKVIM = Path(__file__).with_name("takvim.json")
PRICE_KEYS = ("fiyat_sivil", "fiyat_kamu_personeli", "fiyat_kurum_personeli", "tarife")


# ---------------- 8) fiyat değişikliği alarmı ----------------
def price_changes(manual=False):
    try:
        data = requests.get(ROTALINK_DATA, timeout=120).json()["tesisler"]
    except Exception as e:
        return send(f"⚠️ Fiyat verisi alınamadı: {e}") if manual else None
    old = json.loads(HASH_FILE.read_text()) if HASH_FILE.exists() else {}
    new, changed, added = {}, [], []
    by_key = {}
    for t in data:
        key = f"{t.get('il')}|{t.get('isim')}"
        h = hashlib.sha1(json.dumps({k: t.get(k) for k in PRICE_KEYS}, ensure_ascii=False,
                                    sort_keys=True).encode()).hexdigest()[:12]
        new[key] = h
        by_key[key] = t
        if key in old and old[key] != h:
            changed.append(key)
        elif old and key not in old and t.get("fiyat_sivil"):
            added.append(key)
    HASH_FILE.write_text(json.dumps(new, ensure_ascii=False))
    if not old:
        if manual:
            send(f"💰 Fiyat takibi başladı: {len(new)} tesis izleniyor. Değişiklik olunca haber vereceğim.")
        return
    if not changed and not added:
        if manual:
            send("💰 Son kontrolden beri fiyatı değişen tesis yok.")
        return
    lines = ["💰 FİYAT GÜNCELLEMESİ = İÇERİK FIRSATI", ""]
    for key in (changed + added)[:15]:
        t = by_key[key]
        etiket = "🆕 Yeni tarife" if key in added else "🔄 Güncellendi"
        lines.append(f"{etiket}: {t.get('isim')} ({t.get('il')})\n   Sivil: {t.get('fiyat_sivil') or '—'} · "
                     f"Kamu: {t.get('fiyat_kamu_personeli') or '—'}\n   {t.get('gecerlilik') or ''}".rstrip())
    extra = len(changed) + len(added) - 15
    if extra > 0:
        lines.append(f"\n…ve {extra} tesis daha.")
    lines.append("\n👉 Claude'a «X tesisinin yeni fiyatları için görsel hazırla» de.")
    send("\n".join(lines))


# ---------------- 9) tatil / özel gün hatırlatıcı ----------------
REMIND_DAYS = (30, 14, 5)


def reminders(st, manual=False):
    events = json.loads(TAKVIM.read_text(encoding="utf-8"))
    today = now_tr().date()
    sent = set(st.get("reminders_sent", []))
    out = []
    upcoming = []
    for e in events:
        d = dt.date.fromisoformat(e["tarih"])
        left = (d - today).days
        if left < 0:
            continue
        upcoming.append((left, e))
        for r in REMIND_DAYS:
            key = f"{e['ad']}|{e['tarih']}|{r}"
            if left <= r and key not in sent:
                sent.update(f"{e['ad']}|{e['tarih']}|{x}" for x in REMIND_DAYS if x >= left)
                kesin = "" if e.get("kesin") else " (tarih teyit edilmeli)"
                out.append(f"🗓 {e['ad']}: {left} gün kaldı · {d.strftime('%d.%m.%Y')}{kesin}\n"
                           f"💡 İçerik önerisi: {e['oneri']}")
                break
    st["reminders_sent"] = sorted(sent)[-300:]
    if out:
        send("⏰ ÖZEL GÜN HATIRLATICI — şimdi paylaşırsan aramalarda öne çıkarsın:\n\n" + "\n\n".join(out))
    elif manual:
        upcoming.sort(key=lambda x: x[0])
        lines = ["🗓 Yaklaşan özel günler:"]
        for left, e in upcoming[:6]:
            lines.append(f"• {e['ad']} — {left} gün ({e['tarih']})\n  💡 {e['oneri']}")
        send("\n".join(lines))
