"""Analizler: viral alarmı, rakip haftalık raporu, kendi günlük performans, en iyi saat."""
import re
import statistics
from collections import Counter, defaultdict
from datetime import timedelta

from common import (discover, fmt_n, media_insights, now_tr,
                    own_media, own_profile, parse_ts, send, TR)

GUNLER = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]
STOP = set("""ve ile için bir bu da de en çok mi mı mu mü ya ki gibi olan olarak daha her
ama veya ise şu o çok var yok kadar sonra önce olan için icin the and bu da ne nasıl nerede
sizi siz biz bizi sen seni ben beni yorum yaz yorumlara takip et kaydet etiketle dm link linki
reklam iş birliği keşfet kesfet yoruma yazabilirsiniz kaydedip alıyor inceleyebilirsiniz bilgileri
almak bilgi detaylı detaylar paylaş paylaşın takipte kalın unutma unutmayın""".split())


def _age_h(m):
    return (now_tr() - parse_ts(m["timestamp"])).total_seconds() / 3600


def _fetch_competitors(st):
    data, errors = {}, []
    for u in st.get("pages", []):
        try:
            followers, media = discover(u, limit=50)
            data[u] = {"followers": followers, "media": media}
        except Exception as e:
            errors.append(f"@{u}: {e}")
            print("HATA", u, e)
    return data, errors


# ---------------- geçmiş (takipçi grafiği için) ----------------
def snapshot(st, comp=None):
    """Günde bir takipçi sayılarını kaydeder."""
    day = now_tr().strftime("%Y-%m-%d")
    hist = st.setdefault("history", {})
    rec = hist.setdefault(day, {})
    try:
        rec["own"] = own_profile().get("followers_count")
    except Exception as e:
        print("HATA own", e)
    for u, d in (comp or {}).items():
        rec.setdefault("comp", {})[u] = d["followers"]
    for k in sorted(hist)[:-120]:  # son 120 gün
        hist.pop(k)


def _followers_delta(st, key, days, user=None):
    hist = st.get("history", {})
    days_sorted = sorted(hist)
    if len(days_sorted) < 2:
        return None

    def val(d):
        r = hist[d]
        return r.get("own") if key == "own" else (r.get("comp") or {}).get(user)
    last = val(days_sorted[-1])
    cutoff = (now_tr() - timedelta(days=days)).strftime("%Y-%m-%d")
    past_days = [d for d in days_sorted[:-1] if d <= cutoff] or days_sorted[:1]
    first = val(past_days[-1])
    if last is None or first is None:
        return None
    return last - first


# ---------------- 1) viral alarmı ----------------
def check_viral(st, quiet=True):
    import analysis
    comp, errors = _fetch_competitors(st)
    analysis.record(st, comp)
    seen = set(st.get("viral_seen", []))
    alerts = []
    for u, d in comp.items():
        media = [m for m in d["media"] if m.get("like_count") is not None]
        base = [m["like_count"] for m in media if 48 <= _age_h(m) <= 24 * 30]
        if len(base) < 5:
            continue
        med = statistics.median(base)
        for m in media:
            age = _age_h(m)
            if age > 72 or m["id"] in seen:
                continue
            if m["like_count"] >= max(3 * med, 150):
                fol = d.get("followers") or 0
                alerts.append({**m, "sayfa": u, "kat": m["like_count"] / med if med else 0,
                               "oran": (m["like_count"] + (m.get("comments_count") or 0)) / fol * 100 if fol else None,
                               "ivme": analysis.velocity(st, m["id"])})
                seen.add(m["id"])
    st["viral_seen"] = list(seen)[-400:]
    if alerts:
        from cards import send_card
        send(f"🚨 TREND YAKALANDI! {len(alerts)} gönderi normalinin 3 katından fazla tuttu. "
             "Soğumadan Rotalink versiyonunu paylaş — ✍️ butonuna bas:")
        for a in alerts:
            send_card(a, prefix="🔥 VİRAL", st=st)
    elif not quiet:
        send("✅ Şu an rakiplerde normalin 3 katını aşan viral gönderi yok.")
    if errors and not quiet:
        send("⚠️ Okunamayan: " + "; ".join(errors))
    return comp


# ---------------- son 24 saat ----------------
def last_24h(st, hours=24):
    """Takip edilen sayfaların son 24 saatte paylaştığı gönderiler, yeniden eskiye; her biri ✍️ butonlu kart."""
    import analysis
    from cards import send_card
    comp, errors = _fetch_competitors(st)
    analysis.record(st, comp)
    posts, counts = [], {}
    for u, d in comp.items():
        enriched = {m["id"]: m for m in analysis.enrich(st, u, d)}  # beğeni gizliyse kat/oran olmadan
        recent = [m for m in d["media"] if _age_h(m) <= hours]
        counts[u] = len(recent)
        if not recent and d["media"]:
            last = min(_age_h(m) for m in d["media"])
            counts[u] = f"0 gönderi (sonuncusu {int(last)} saat önce)"
        posts += [{**m, **enriched.get(m["id"], {}), "sayfa": u} for m in recent]
    posts.sort(key=lambda m: m["timestamp"], reverse=True)
    summary = [f"🕐 SON {hours} SAATTE {len(posts)} YENİ GÖNDERİ"]
    summary += [f"• @{u}: {n}" + (" gönderi" if isinstance(n, int) else "") for u, n in counts.items()]
    if posts:
        summary.append("\n👇 Yeniden eskiye. Beğendiğinin altındaki ✍️ Rotalink için üret'e bas.")
    send("\n".join(summary))
    for p in posts[:20]:
        age = _age_h(p)
        send_card(p, prefix=f"🕐 {int(age * 60)} dk önce" if age < 1 else f"🕐 {int(age)} saat önce", st=st)
    if len(posts) > 20:
        send(f"…ve {len(posts) - 20} gönderi daha (en yeni 20'si gösterildi).")
    if errors:
        send("⚠️ Okunamayan: " + "; ".join(errors))
    return comp


# ---------------- en iyi saat ----------------
def best_hours(st, comp=None, own=None):
    """Kendi erişim + rakip beğeni verisinden en iyi 3 paylaşım saati (TR)."""
    score = defaultdict(list)
    for m in (own or [])[:40]:
        r = m.get("_ins", {}).get("reach")
        if r:
            score[parse_ts(m["timestamp"]).astimezone(TR).hour].append(r)
    own_rank = {h: statistics.mean(v) for h, v in score.items() if len(v) >= 2}
    comp_score = defaultdict(list)
    for d in (comp or {}).values():
        likes = [m["like_count"] for m in d["media"] if m.get("like_count") is not None]
        if not likes:
            continue
        med = statistics.median(likes) or 1
        for m in d["media"]:
            if m.get("like_count") is not None:
                comp_score[parse_ts(m["timestamp"]).astimezone(TR).hour].append(m["like_count"] / med)
    comp_rank = {h: statistics.mean(v) for h, v in comp_score.items() if len(v) >= 2}
    total = Counter()
    for rank in (own_rank, comp_rank):
        if rank:
            mx = max(rank.values())
            for h, v in rank.items():
                total[h] += v / mx
    hours = [h for h, _ in total.most_common(3)] or [12, 19, 21]
    st["best_hours"] = sorted(hours)
    return st["best_hours"]


# ---------------- 2+3) haftalık rakip raporu ----------------
def _keywords(media):
    if not media:
        return []
    likes = sorted(m["like_count"] for m in media)
    q = likes[int(len(likes) * 0.75)]
    cnt = Counter()
    for m in media:
        if m["like_count"] >= q:
            words = re.findall(r"[a-zçğıöşü0-9]+", (m.get("caption") or "").lower().replace("İ", "i"))
            cnt.update(w for w in set(words) if len(w) > 3 and w not in STOP and not w.isdigit())
    return [w for w, c in cnt.most_common(8) if c >= 2]


def weekly_report(st, comp=None):
    comp = comp or _fetch_competitors(st)[0]
    lines = ["📈 HAFTALIK RAKİP RAPORU", ""]
    for u, d in comp.items():
        media = [m for m in d["media"] if m.get("like_count") is not None and _age_h(m) <= 24 * 30]
        week = [m for m in media if _age_h(m) <= 24 * 7]
        if not media:
            lines.append(f"@{u}: son 30 günde veri yok\n")
            continue
        by_fmt = defaultdict(list)
        by_day = defaultdict(list)
        by_hour = defaultdict(list)
        for m in media:
            t = parse_ts(m["timestamp"]).astimezone(TR)
            by_fmt[m.get("media_product_type") or m.get("media_type")].append(m["like_count"])
            by_day[t.weekday()].append(m["like_count"])
            by_hour[t.hour].append(m["like_count"])
        fmt = max(by_fmt, key=lambda k: statistics.mean(by_fmt[k]))
        day = max((k for k in by_day if len(by_day[k]) >= 2), key=lambda k: statistics.mean(by_day[k]), default=None)
        hour = max((k for k in by_hour if len(by_hour[k]) >= 2), key=lambda k: statistics.mean(by_hour[k]), default=None)
        delta = _followers_delta(st, "comp", 7, u)
        lines += [
            f"👤 @{u} · {fmt_n(d['followers'])} takipçi" + (f" ({'+' if delta >= 0 else ''}{fmt_n(delta)} bu hafta)" if delta is not None else ""),
            f"🗓 Bu hafta {len(week)} gönderi · 30 gün ort. ❤️ {fmt_n(statistics.mean(m['like_count'] for m in media))}",
            f"🎬 En iyi format: {fmt} (ort. ❤️ {fmt_n(statistics.mean(by_fmt[fmt]))})",
            (f"📅 En iyi gün: {GUNLER[day]}" if day is not None else "📅 En iyi gün: veri az")
            + (f" · ⏰ En iyi saat: {hour:02d}:00" if hour is not None else ""),
            "🔑 Tutan kelimeler: " + (", ".join(_keywords(media)) or "—"),
            "",
        ]
    own_delta = _followers_delta(st, "own", 7)
    if own_delta is not None:
        lines.append(f"📊 rotalink_tr bu hafta: {'+' if own_delta >= 0 else ''}{fmt_n(own_delta)} takipçi")
    if st.get("best_hours"):
        lines.append("⏰ Senin için önerilen saatler: " + ", ".join(f"{h:02d}:00" for h in st["best_hours"]))
    send("\n".join(lines))
    try:
        import analysis
        analysis.send_gaps(st, comp, own_media(100))
    except Exception as e:
        print("konu fırsatları hatası", e)


# ---------------- kendi günlük performans ----------------
def own_daily(st, hours=48, comp=None):
    try:
        media = own_media(40)
    except Exception as e:
        return send(f"⚠️ rotalink_tr verisi alınamadı: {e}")
    for m in media[:25]:
        m["_ins"] = media_insights(m["id"])
    recent = [m for m in media if _age_h(m) <= hours]
    lines = [f"📊 rotalink_tr · son {hours} saat"]
    delta = _followers_delta(st, "own", 1)
    try:
        prof = own_profile()
        lines[0] += f"\n👥 {fmt_n(prof['followers_count'])} takipçi" + (
            f" ({'+' if delta >= 0 else ''}{fmt_n(delta)} dün)" if delta is not None else "")
    except Exception:
        pass
    if not recent:
        lines.append("\nBu sürede gönderi yok. 📌 Bugün en az 1 paylaşım yap!")
    for m in sorted(recent, key=lambda x: x["_ins"].get("reach", 0), reverse=True):
        i = m["_ins"]
        konu = " ".join((m.get("caption") or "").split())[:60]
        lines.append(f"\n🎬 {konu}\n👁 {fmt_n(i.get('views'))} izlenme · 📡 {fmt_n(i.get('reach'))} erişim\n"
                     f"❤️ {fmt_n(m.get('like_count'))} · 💬 {fmt_n(m.get('comments_count'))} · 🔖 {fmt_n(i.get('saved'))} · ↗️ {fmt_n(i.get('shares'))}\n"
                     f"🔗 {m['permalink']}")
    hours_ = best_hours(st, comp, media)
    lines.append("\n⏰ Önerilen paylaşım saatleri: " + ", ".join(f"{h:02d}:00" for h in hours_))
    send("\n".join(lines))

