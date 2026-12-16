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
    master = _get("master_database_updated.json")["tesisler"]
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
                     "giris": tar.get("giris_saati"), "notlar": (tar.get("notlar") or [])[:2]})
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
    out = [{k: v for k, v in r.items() if v} for r in rows[:limit]]
    return json.dumps(out, ensure_ascii=False), iller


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
