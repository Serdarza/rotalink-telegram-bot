"""Rotalink tesis verisi (github.com/Serdarza/rotalink-data) — içerikte geçebilecek TEK tesis kaynağı.

- master_database_updated.json: uygulamadaki tüm tesisler (isim, tip, il, adres, telefon)
- fiyatlar.json: resmi 2026 tarifeleri
- tesisler_adres.json: ilçe bilgisi
- sosyal_monitor/kaldirilanlar.json + bottaki kapalı listesi (Telegram: «kapalı: <tesis adı>») → asla kullanılmaz
"""
import json
import re

import requests

RAW = "https://raw.githubusercontent.com/Serdarza/rotalink-data/main/"
EXTRA_CLOSED = []  # poll.py state'ten doldurur

# Tesis adında geçmeyen ama isteklerde sık geçen yerler → il
YERLER = {
    "palandöken": "Erzurum", "erciyes": "Kayseri", "sarıkamış": "Kars", "uludağ": "Bursa", "kartalkaya": "Bolu",
    "abant": "Bolu", "gölcük": "Bolu", "kartepe": "Kocaeli", "davraz": "Isparta", "ilgaz": "Kastamonu",
    "kapadokya": "Nevşehir", "göreme": "Nevşehir", "ürgüp": "Nevşehir", "pamukkale": "Denizli",
    "salda": "Burdur", "nemrut": "Adıyaman", "sümela": "Trabzon", "uzungöl": "Trabzon", "ayder": "Rize",
    "efes": "İzmir", "çeşme": "İzmir", "bodrum": "Muğla", "marmaris": "Muğla", "fethiye": "Muğla",
    "ölüdeniz": "Muğla", "kaş": "Antalya", "alanya": "Antalya", "kemer": "Antalya", "side": "Antalya",
    "kızılcahamam": "Ankara", "termal": None, "safranbolu": "Karabük", "amasra": "Bartın",
    "akdamar": "Van", "ahlat": "Bitlis", "hasankeyf": "Batman", "zeugma": "Gaziantep", "göbeklitepe": "Şanlıurfa",
    "halfeti": "Şanlıurfa", "bozcaada": "Çanakkale", "gökçeada": "Çanakkale", "assos": "Çanakkale",
    "ayvalık": "Balıkesir", "cunda": "Balıkesir", "akyaka": "Muğla", "datça": "Muğla", "yalova": "Yalova",
    "palandoken": "Erzurum", "kaçkar": "Rize", "zigana": "Gümüşhane", "munzur": "Tunceli",
}
KEYWORDS = (r"öğretmen\s?evi|polisevi|orduevi|misafirhanesi|misafirhane|konukevi|konuk evi|hakimevi|hekimevi|"
            r"uygulama oteli|sosyal tesis(?:i|leri)?|kampı|diyanet evi|vilayetler evi")
STOP = {"en", "ve", "ile", "bu", "şu", "her", "yeni", "uygun", "ucuz", "yakın", "kamu", "sivil", "tarihi", "güzel",
        "büyük", "il", "ilçe", "the", "aso", "müdürlüğü", "akşam", "sanat", "okulu", "polis", "öğretmen", "ordu",
        "misafir", "konuk", "devlet", "evi", "ev"}

_cache = {}


def norm(s):
    s = str(s or "").replace("İ", "i").replace("I", "ı").lower()
    s = s.replace("öğretmen evi", "öğretmenevi").replace("konuk evi", "konukevi")
    s = re.sub(r"'[a-zçğıöşü]+", "", s)  # ek: Kayseri'deki → kayseri
    return re.sub(r"[^\wçğıöşü ]+", " ", s).split()


def _get(path):
    return requests.get(RAW + path, timeout=90).json()


def load():
    if "db" in _cache:
        return _cache["db"]
    mdb = _get("master_database_updated.json")
    master = mdb["tesisler"]
    _cache["geziler"] = mdb.get("geziler") or []
    prices = {t["isim"]: t for t in _get("fiyatlar.json")["tesisler"]}
    ilce = {}
    try:
        for t in _get("tesisler_adres.json")["items"]:
            ilce[t["isim"]] = t.get("ilce")
    except Exception:
        pass
    extra = EXTRA_CLOSED
    if not extra:  # poll dışında (saatlik/günlük) çalışırken state'ten oku
        try:
            from common import load_state
            extra = load_state().get("kapali") or ["Kayseri Öğretmenevi"]
        except Exception:
            extra = ["Kayseri Öğretmenevi"]
    closed = {" ".join(norm(n)) for n in extra}
    try:
        closed |= {" ".join(norm(t["isim"])) for t in _get("sosyal_monitor/kaldirilanlar.json")}
    except Exception:
        pass
    rows, seen = [], set()
    for t in master + [p for n, p in prices.items() if n not in {m.get("isim") for m in master}]:
        name = t.get("isim") or ""
        key = " ".join(norm(name))
        if not name or key in seen:
            continue
        seen.add(key)
        if key in closed or re.search(r"kapal[ıi]|kapand|yıkıl|hizmet dışı", name.lower()):
            closed.add(key)
            continue
        p = prices.get(name, {})
        tar = p.get("tarife") or {}
        rows.append({"isim": name, "tip": t.get("tip"), "il": t.get("il"), "ilce": t.get("ilce") or ilce.get(name),
                     "adres": t.get("adres"), "telefon": t.get("telefon"),
                     "fiyat_sivil": p.get("fiyat_sivil"), "fiyat_kamu_personeli": p.get("fiyat_kamu_personeli"),
                     "fiyat_kurum_personeli": p.get("fiyat_kurum_personeli"), "fiyat_kaynak": p.get("kaynak"),
                     "giris": tar.get("giris_saati"), "notlar": (tar.get("notlar") or [])[:2],
                     "telefon2": t.get("telefon2"), "gecerlilik": p.get("gecerlilik"), "tarife": tar or None})
    vocab = {w for r in rows for w in norm(r["isim"]) if len(w) > 2} - STOP
    places = {}
    GENEL = {"merkez", "çarşı", "yeni", "kale", "sahil", "liman", "istasyon", "cumhuriyet", "atatürk", "zafer"}
    for r in rows:
        for x in (r["il"], r["ilce"]):
            k = " ".join(norm(x))
            if k and k not in GENEL:
                places[k] = r["il"]
    for k, v in YERLER.items():
        if v:
            places[k] = v
    vocab |= {w for p in places for w in p.split()}
    db = {"rows": rows, "closed": closed, "vocab": vocab, "places": places,
          "names": [set(norm(r["isim"])) for r in rows]}
    _cache["db"] = db
    return db


def iller_in(text):
    db = load()
    words = " " + " ".join(norm(text)) + " "
    return sorted({il for p, il in db["places"].items() if f" {p} " in words or (len(p) > 5 and f" {p}" in words)})


def context(text, iller=None, limit=90):
    """İstekle ilgili illerdeki AÇIK tesisler (JSON). Görselde yalnızca bunlar kullanılabilir."""
    db = load()
    iller = iller or iller_in(text)
    if not iller:
        return "", []
    words = set(norm(text))
    rows = [r for r in db["rows"] if r["il"] in iller]
    # istekte geçen tür/ilçe ile eşleşenler önce, fiyatı olanlar önce
    rows.sort(key=lambda r: (-len(words & set(norm(f"{r['tip']} {r['ilce']} {r['isim']}"))), not r["fiyat_sivil"]))
    out = [{k: v for k, v in r.items() if v and k in COMPACT} for r in rows[:limit]]
    return json.dumps(out, ensure_ascii=False), iller


COMPACT = ("isim", "tip", "il", "ilce", "adres", "telefon", "fiyat_sivil", "fiyat_kamu_personeli", "giris", "notlar")


def mentions(text):
    """Metinde geçen belirli tesis adlarını (yer/isim + tür) çıkarır."""
    db = load()
    found = []
    text = re.sub(r"#\S+", " ", str(text or ""))
    for line in re.split(r"[\n|•·,;:!?.()\-–—]+", str(text or "")):
        found += _mentions_line(" ".join(norm(line)), db)
    return list(dict.fromkeys(found))


def _mentions_line(low, db):
    found = []
    for m in re.finditer(KEYWORDS, low):
        before = low[:m.start()].split()
        name = []
        for w in reversed(before[-4:]):
            if re.fullmatch(KEYWORDS, w):
                break
            if w in db["vocab"] and w not in STOP:
                name.insert(0, w)
            else:
                break
        if name:
            found.append(" ".join(name + norm(m.group(0))))
    return found


def invalid(spec):
    """Görsel/metinde geçen ama Rotalink verisinde OLMAYAN ya da kapalı tesis adları."""
    db = load()
    parts = [spec.get(k) for k in ("ust", "alt", "hap", "vurgu", "kapak_not", "gonderi_metni")]
    parts += spec.get("hook") or []
    for c in (spec.get("kartlar") or []) + (spec.get("slaytlar") or []):
        parts += [c.get("baslik"), c.get("alt"), c.get("metin")]
    bad = []
    for m in mentions("\n".join(str(p or "") for p in parts)):
        toks = set(m.split())
        if m in db["closed"] or not any(toks <= n for n in db["names"]):
            bad.append(m)
    return bad


RULE = """TESİS KURALI (çok önemli): Bir tesisin adını yazacaksan YALNIZCA verilen "Rotalink tesis listesi"ndeki
isimleri kullan (birebir ya da kısaltarak). Listede olmayan, kapanmış, yıkılmış ya da tahmin ettiğin bir tesis adını
ASLA yazma; hafızandaki tesis bilgisine güvenme. Liste boşsa tesis adı vermeden genel bilgi ver."""


# ---------------- tesis dosyası (odak tesisler için ayrıntılı, doğrulanabilir bilgi) ----------------
SIVIL_KAT = re.compile(r"sivil|misafir|dışında|disinda|diğer|diger|kurum dışı|kurum_disi|vatandaş|genel|konaklama|oda ücreti|fiyat",
                       re.I)
KAMU_KAT = re.compile(r"kamu|personel|mensup|öğretmen|ogretmen|meb|teşkilat|teskilat|üye|uye|emekli|öğrenci|görev", re.I)
YETISKIN_DISI = re.compile(r"çocuk|cocuk|bebek|ek yatak|kahvaltı|kahvalti|yemek|öğle|akşam|otopark|havlu|indirim|görev|"
                           r"gösterge|derece|cetvel|yaş|ilave|ekstra|paylaşımlı|mensup \+|personel", re.I)


def _sivil_ids(tar, tablo=None):
    kats = (tablo or {}).get("kategoriler") or tar.get("kategoriler") or []
    out = []
    for k in kats:
        ad = f"{k.get('id', '')} {k.get('ad', '')}"
        if re.search(r"dışında|disinda|kurum dışı|kurum_disi|diğer|diger", ad, re.I) or \
                (SIVIL_KAT.search(ad) and not KAMU_KAT.search(ad)):
            out.append(k.get("id"))
    return out


def tl(n):
    n = float(n)
    s = f"{n:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return (s[:-3] if s.endswith(",00") else s) + " TL"


def manset(row):
    """Görselde kullanılabilecek EN DÜŞÜK yetişkin SİVİL fiyat ve hangi satıra ait olduğu (yoksa None)."""
    tar = row.get("tarife") or {}
    best = None
    for tb in tar.get("tablolar") or []:
        if YETISKIN_DISI.search(tb.get("baslik") or ""):
            continue
        ids = _sivil_ids(tar, tb)
        for sat in tb.get("satirlar") or []:
            if YETISKIN_DISI.search(f"{sat.get('ad', '')} {sat.get('aciklama', '')}"):
                continue
            for i in ids:
                v = (sat.get("fiyatlar") or {}).get(i)
                if isinstance(v, (int, float)) and v > 0 and (best is None or v < best["deger"]):
                    birim = sat.get("birim") or tb.get("birim") or tar.get("birim") or ""
                    best = {"deger": v, "yazi": tl(v), "satir": sat.get("ad"), "tablo": tb.get("baslik"),
                            "kategori": i, "birim": birim}
    return best


def _tarife_text(tar, max_rows=40):
    lines, n = [], 0
    if tar.get("baslik"):
        lines.append(f"Tarife: {tar['baslik']}" + (f" ({tar['donem']})" if tar.get("donem") else ""))
    if tar.get("birim"):
        lines.append(f"Birim: {tar['birim']}")
    kats = {k.get("id"): k.get("ad") for k in tar.get("kategoriler") or []}
    for tb in tar.get("tablolar") or []:
        tk = {**kats, **{k.get("id"): k.get("ad") for k in tb.get("kategoriler") or []}}
        lines.append(f"- {tb.get('baslik') or 'Tablo'}" + (f" [{tb['birim']}]" if tb.get("birim") else ""))
        for sat in tb.get("satirlar") or []:
            if n >= max_rows:
                break
            n += 1
            f = "; ".join(f"{tk.get(k, k)}: {tl(v)}" for k, v in (sat.get("fiyatlar") or {}).items()
                          if isinstance(v, (int, float)))
            lines.append(f"   · {sat.get('ad')}: {f}" + (f" ({sat['aciklama']})" if sat.get("aciklama") else ""))
    for key, label in (("dahil", "Fiyata dahil"), ("kurallar", "Kurallar"), ("indirimler", "İndirimler"),
                       ("ek_ucretler", "Ek ücretler"), ("notlar", "Notlar")):
        v = tar.get(key)
        if v:
            items = v if isinstance(v, list) else [v]
            lines.append(f"{label}: " + " | ".join(str(x if not isinstance(x, dict) else
                                                        json.dumps(x, ensure_ascii=False)) for x in items[:6]))
    for key, label in (("giris_saati", "Giriş saati"), ("cikis_saati", "Çıkış saati")):
        if tar.get(key):
            lines.append(f"{label}: {tar[key]}")
    return "\n".join(lines)


def dossier(row):
    """Bir tesisin tüm doğrulanmış bilgisi (yapay zekâya verilecek metin)."""
    m = manset(row)
    parts = [f"### {row['isim']} — {row.get('tip') or ''} · {row.get('il')}" + (f"/{row['ilce']}" if row.get("ilce") else ""),
             f"Adres: {row.get('adres') or '-'}",
             "Telefon: " + " / ".join(x for x in (row.get("telefon"), row.get("telefon2")) if x)]
    if m:
        parts.append(f"MANŞET FİYAT (görselde kullanılabilecek tek fiyat): SİVİL {m['yazi']} — "
                     f"{m['tablo'] or ''} / {m['satir']} ({m['birim'] or 'gecelik'})")
    if row.get("tarife"):
        parts.append(_tarife_text(row["tarife"]))
    if row.get("gecerlilik"):
        parts.append(f"Geçerlilik: {row['gecerlilik']}")
    if row.get("fiyat_kaynak"):
        parts.append(f"Resmi kaynak: {row['fiyat_kaynak']}")
    return "\n".join(p for p in parts if p)


def prices_of(rows, adult_only=False):
    """Bu tesislerin verisinde geçen tüm TL değerleri (görsel/metindeki fiyat bunlardan biri olmalı).
    adult_only: çocuk/ek yatak/yemek vb. satırlar hariç (görseldeki manşet fiyat için)."""
    out = set()
    for r in rows:
        for tb in (r.get("tarife") or {}).get("tablolar") or []:
            if adult_only and YETISKIN_DISI.search(tb.get("baslik") or ""):
                continue
            for sat in tb.get("satirlar") or []:
                if adult_only and YETISKIN_DISI.search(f"{sat.get('ad', '')} {sat.get('aciklama', '')}"):
                    continue
                for v in (sat.get("fiyatlar") or {}).values():
                    if isinstance(v, (int, float)):
                        out.add(round(float(v), 2))
        for k in () if adult_only and r.get("tarife") else ("fiyat_sivil", "fiyat_kamu_personeli", "fiyat_kurum_personeli"):
            for x in re.findall(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?", str(r.get(k) or "")):
                out.add(round(float(x.replace(".", "").replace(",", ".")), 2))
    return out


def ilce_of(row):
    if row.get("ilce"):
        return row["ilce"]
    m = re.search(r"([A-ZÇĞİÖŞÜa-zçğıöşü]+)\s*/\s*[A-ZÇĞİÖŞÜ]{3,}", row.get("adres") or "")
    return m.group(1) if m else None


def _tok(s):
    return {w for w in norm(s) if len(w) > 2} - STOP


def focus(text, iller, ilceler=(), isimler=(), konu="", limit=4):
    """İstekle en ilgili tesisler: önce adı geçenler, sonra aynı ilçedekiler, sonra konuya (termal, kayak…) uyanlar."""
    db = load()
    words = _tok(text) | _tok(" ".join(isimler)) | _tok(konu)
    konu_t = _tok(konu) - GENEL_TUR - {w for il in iller or [] for w in norm(il)}
    all_words = " ".join(norm(f"{text} {konu}"))
    ilce_set = {" ".join(norm(x)) for x in ilceler if x}
    scored = []
    for r in db["rows"]:
        if iller and r["il"] not in iller:
            continue
        name_t = _tok(r["isim"]) - _tok(r["il"]) - GENEL_TUR
        score = 0
        for nm in isimler:
            nt = _tok(nm)
            if nt and nt <= _tok(r["isim"]):
                score += 100
        if name_t and name_t <= words:
            score += 40
        ri = " ".join(norm(ilce_of(r) or ""))
        adr = " ".join(norm(r.get("adres") or ""))
        if ilce_set and (ri in ilce_set or any(f" {x} " in f" {adr} " or f" {x} " in f" {' '.join(norm(r['isim']))} "
                                               for x in ilce_set)):
            score += 30
        blob = _tok(f"{r.get('tip')} {(r.get('tarife') or {}).get('baslik', '')} {r['isim']}") - GENEL_TUR - _tok(r["il"])
        score += 12 * sum(1 for b in blob if any(_kok(b, k) for k in konu_t))
        tip = " ".join(norm(f"{r.get('tip')} {r['isim']}"))
        score += 8 * sum(1 for tr in TURLER if tr in tip and tr in all_words)
        if score:
            score += 3 if manset(r) else 0
            scored.append((score, r))
    scored.sort(key=lambda x: -x[0])
    if not scored:  # özel bir eşleşme yok → ildeki fiyatı doğrulanmış, en uygun tesisler
        pr = [(manset(r), r) for r in db["rows"] if r["il"] in (iller or [])]
        pr = sorted([x for x in pr if x[0]], key=lambda x: x[0]["deger"])
        return [r for _, r in pr[:min(limit, 3)]]
    top = scored[0][0]
    return [r for sc, r in scored[:limit] if sc >= max(10, top * 0.4)]


GENEL_TUR = {"otel", "oteli", "misafirhanesi", "misafirhane", "tesisi", "tesisleri", "konukevi", "evi", "sosyal",
             "eğitim", "uygulama", "kamu", "konaklama", "fiyat", "fiyatları", "fiyatı", "oda", "listesi", "yılı",
             "tarife", "tarifesi", "ücret", "ücretleri", "2026", "çizelgesi", "öğretmenevi", "polisevi", "orduevi",
             "hakimevi", "hekimevi", "misafirhanesi", "diyanet", "gençlik", "kişilik", "kişi"}
TURLER = ("öğretmenevi", "polisevi", "orduevi", "hakimevi", "hekimevi", "diyanet", "uygulama", "kamp", "üniversite",
          "jandarma", "karayolları", "dsi")


def _kok(a, b):
    """Türkçe ekleri tolere eden kaba eşleşme: termal ~ termali, kaplıca ~ kaplıcalı."""
    n = min(len(a), len(b))
    return n >= 5 and a[:max(5, n - 1)] == b[:max(5, n - 1)]


def geziler_near(il, ilce=None, limit=6):
    load()
    gz = [g for g in _cache.get("geziler", []) if g.get("il") == il]
    if ilce:
        k = " ".join(norm(ilce))
        near = [g for g in gz if k and k in " ".join(norm(f"{g.get('adres')} {g.get('isim')}"))]
        gz = near or gz
    return gz[:limit]
