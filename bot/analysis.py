"""Akıllı rakip analizi: gönderi geçmişi, "normalinin kaç katı" puanı, ivme ve konu fırsatları.

- record(st, comp): her taramada rakip gönderilerinin beğeni/yorum anlık görüntüsünü state["posts"]'a yazar.
- enrich(posts, followers): her gönderiye kat (sayfa medyanına göre), etkileşim oranı ve ivme ekler.
- topic_gaps(st, comp, own): rakipte tutan ama rotalink_tr'nin hiç işlemediği konular.
"""
import math
import re
import statistics
from datetime import datetime, timedelta, timezone

from common import fmt_n, parse_ts, send

KEEP_DAYS = 45
MAX_SNAPS = 40


def norm(s):
    return (s or "").replace("İ", "i").replace("I", "ı").lower()


def _age_h(m, now=None):
    now = now or datetime.now(timezone.utc)
    return (now - parse_ts(m["timestamp"])).total_seconds() / 3600


# ---------------- gönderi geçmişi ----------------
def record(st, comp):
    """comp: {kullanici: {"followers": n, "media": [...]}}. Anlık görüntü ekler, eskileri temizler."""
    now = datetime.now(timezone.utc)
    posts = st.setdefault("posts", {})
    stamp = now.strftime("%Y-%m-%dT%H:%M")
    for u, d in (comp or {}).items():
        for m in d.get("media", []):
            if m.get("like_count") is None or _age_h(m, now) > 24 * KEEP_DAYS:
                continue
            p = posts.setdefault(m["id"], {
                "sayfa": u, "ts": m["timestamp"], "permalink": m.get("permalink"),
                "tur": m.get("media_product_type") or m.get("media_type"),
                "caption": (m.get("caption") or "")[:600], "snaps": []})
            snaps = p["snaps"]
            if snaps and (now - datetime.strptime(snaps[-1][0], "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
                          ) < timedelta(minutes=50):
                snaps[-1] = [stamp, m["like_count"], m.get("comments_count") or 0]
            else:
                snaps.append([stamp, m["like_count"], m.get("comments_count") or 0])
            if len(snaps) > MAX_SNAPS:  # ilk ölçümü koru, aradakileri seyrelt
                del snaps[1:len(snaps) - MAX_SNAPS + 1]
    cutoff = (now - timedelta(days=KEEP_DAYS)).strftime("%Y-%m-%dT%H:%M:%S")
    for k in [k for k, p in posts.items() if p["ts"][:19] < cutoff]:
        posts.pop(k)


def velocity(st, mid):
    """Son ölçümler arasında saatlik beğeni artışı (yoksa None)."""
    snaps = ((st.get("posts") or {}).get(mid) or {}).get("snaps") or []
    if len(snaps) < 2:
        return None
    (t0, l0, _), (t1, l1, _) = snaps[-2], snaps[-1]
    h = (datetime.strptime(t1, "%Y-%m-%dT%H:%M") - datetime.strptime(t0, "%Y-%m-%dT%H:%M")).total_seconds() / 3600
    return (l1 - l0) / h if h >= 0.5 else None


# ---------------- puanlama ----------------
def page_median(media):
    base = [m["like_count"] for m in media if m.get("like_count") is not None and 48 <= _age_h(m) <= 24 * 30]
    if len(base) < 4:
        base = [m["like_count"] for m in media if m.get("like_count") is not None]
    return statistics.median(base) if base else 0


def enrich(st, u, d):
    """Sayfanın gönderilerine kat, etkileşim oranı ve ivme ekler; yeni liste döndürür."""
    media = [m for m in d.get("media", []) if m.get("like_count") is not None]
    med = page_median(media) or 1
    fol = d.get("followers") or 0
    out = []
    for m in media:
        likes, com = m["like_count"], m.get("comments_count") or 0
        out.append({**m, "sayfa": u, "takipci": fol,
                    "kat": likes / med,
                    "oran": (likes + com) / fol * 100 if fol else None,
                    "ivme": velocity(st, m["id"])})
    return out


# ---------------- konular ----------------
ILLER = """adana adıyaman afyon ağrı amasya ankara antalya artvin aydın balıkesir bilecik bingöl bitlis bolu burdur
bursa çanakkale çankırı çorum denizli diyarbakır edirne elazığ erzincan erzurum eskişehir gaziantep giresun
gümüşhane hakkari hatay ısparta mersin istanbul izmir kars kastamonu kayseri kırklareli kırşehir kocaeli konya
kütahya malatya manisa kahramanmaraş mardin muğla muş nevşehir niğde ordu rize sakarya samsun siirt sinop sivas
tekirdağ tokat trabzon tunceli şanlıurfa uşak van yozgat zonguldak aksaray bayburt karaman kırıkkale batman
şırnak bartın ardahan ığdır yalova karabük kilis osmaniye düzce""".split()

KONULAR = {
    "Öğretmenevi": r"öğretmen ?evi|ögretmenevi",
    "Orduevi / askeri tesis": r"orduev|askeri (?:tesis|kamp)|ask\. ?gaz",
    "Polisevi": r"polis ?evi|emniyet (?:tesis|misafirhane)",
    "Diyanet / din tesisi": r"diyanet",
    "Belediye tesisi": r"belediye",
    "DSİ / KGM / bakanlık tesisi": r"\bdsi\b|karayolları|bakanlığ",
    "Üniversite misafirhanesi": r"üniversite",
    "Termal / kaplıca": r"termal|kaplıca|ılıca",
    "Kamp / bungalov": r"bungalov|kamp(?:ing| alanı)?\b|çadır",
    "Yayla / doğa": r"yayla|orman|göl kenar|şelale",
    "Deniz / plaj": r"deniz|plaj|sahil|koy\b",
    "Kayak / kış": r"kayak|kış tatil|\bkar manzara|\bkarlı",
    "Tarihi yapı": r"tarih[iî] (?:bir )?(?:yapı|bina|konak|ev|han|doku|mekan)|\bkonak\b|konağ|köşk|\bsaray",
    "Ücretsiz": r"ücretsiz|bedava|parasız",
    "Kahvaltı dahil": r"kahvaltı dahil|kahvaltılı",
    "Her şey dahil / yemekli": r"her şey dahil|tam pansiyon|yarım pansiyon|yemek dahil",
    "Fiyat (X TL'ye konaklama)": r"\d[\d.]* ?(?:tl|₺)",
    "Sivil / herkese açık": r"sivil|herkes(?:e açık| kalabilir)|vatandaş",
    "Emekli / indirim": r"emekli|indirim|kampanya",
    "Tren / ulaşım rotası": r"\btren|ekspres|otobüs|\brota(?:sı)?\b",
    "Aile / çocuk": r"çocuk|aile",
    "Hafta sonu kaçamağı": r"hafta ?sonu|kaçamak",
}
_KONU_RE = {k: re.compile(v) for k, v in KONULAR.items()}
_IL_RE = re.compile(r"\b(" + "|".join(sorted(ILLER, key=len, reverse=True)) + r")")


def topics(caption):
    t = norm(caption)
    found = {k for k, r in _KONU_RE.items() if r.search(t)}
    found |= {"📍 " + ("İ" + il[1:] if il[0] == "i" else il[0].upper() + il[1:]) for il in _IL_RE.findall(t)}
    return found


def topic_gaps(st, comp, own_media, top=8):
    """Rakiplerde ortalamanın üstünde tutan, bizim son gönderilerimizde hiç geçmeyen konular."""
    own = set()
    for m in own_media or []:
        own |= topics(m.get("caption"))
    stats = {}
    for u, d in (comp or {}).items():
        for p in enrich(st, u, d):
            if _age_h(p) > 24 * 60:
                continue
            from cards import is_ad
            if is_ad(p.get("caption")):
                continue  # reklamlı gönderinin beğenisi ücretli destekle şişer, konu puanını bozmasın
            for t in topics(p.get("caption")):
                s = stats.setdefault(t, {"kats": [], "best": None, "pages": set()})
                s["kats"].append(p["kat"])
                s["pages"].add(u)
                if not s["best"] or p["kat"] > s["best"]["kat"]:
                    s["best"] = p
    rows = []
    for t, s in stats.items():
        avg = statistics.mean(s["kats"])
        if avg < 1.1 or (len(s["kats"]) < 2 and avg < 3):
            continue
        score = avg * math.log2(len(s["kats"]) + 1)
        rows.append({"konu": t, "ort_kat": avg, "adet": len(s["kats"]), "sayfalar": sorted(s["pages"]),
                     "best": s["best"], "bizde": t in own, "skor": score})
    rows.sort(key=lambda r: r["skor"], reverse=True)
    gaps, used = [], {}
    for r in rows:
        if r["bizde"]:
            continue
        bid = r["best"]["id"]
        if used.get(bid, 0) >= 2:  # aynı gönderi listeyi doldurmasın
            continue
        used[bid] = used.get(bid, 0) + 1
        gaps.append(r)
        if len(gaps) >= top:
            break
    done = [r for r in rows if r["bizde"]][:4]
    return gaps, done


def send_gaps(st, comp, own_media):
    from cards import register
    gaps, done = topic_gaps(st, comp, own_media)
    if not gaps:
        return send("🎯 Şu an rakiplerde tutan ama senin işlemediğin belirgin bir konu yok. 👏")
    lines = ["🎯 KONU FIRSATLARI",
             "Rakiplerde normalinin üstünde tutan, rotalink_tr'nin son gönderilerinde HİÇ geçmeyen konular:", ""]
    rows = []
    for i, g in enumerate(gaps, 1):
        b = g["best"]
        lines.append(f"{i}) {g['konu']} · ort. {g['ort_kat']:.1f}× · {g['adet']} gönderi "
                     f"({', '.join('@' + s for s in g['sayfalar'])})\n"
                     f"   En iyisi: ❤️ {fmt_n(b['like_count'])} ({b['kat']:.1f}×) — "
                     f"{' '.join((b.get('caption') or '').split())[:70]}")
        register(st, b)
        rows.append([{"text": f"📲 {i}. örnek", "url": b["permalink"]},
                     {"text": f"✍️ {i}. konuyu üret", "callback_data": f"gen:{b['id']}"}])
    if done:
        lines.append("\n✅ Zaten işlediğin tutan konular: " + ", ".join(f"{d['konu']} ({d['ort_kat']:.1f}×)" for d in done))
    lines.append("\nℹ️ ×: o sayfanın normal beğenisinin kaç katı. 1.0× = sıradan.")
    send("\n".join(lines), buttons=rows)
