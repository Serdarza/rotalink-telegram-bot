"""İçerik üretmeden önce araştırma: rakip görselini okur, odak tesisleri bulur, resmi kaynak ve gezi bilgisini toplar.

Çıktı: yapay zekâya verilecek "araştırma dosyası" (metin), ekler (görsel/PDF), izin verilen fiyatlar ve kaynak URL'leri.
Hiçbir adım zorunlu değil: biri başarısız olursa diğerleriyle devam edilir.
"""
import html
import json
import re
from urllib.parse import quote

import requests

import tesisler

UA = {"User-Agent": "Mozilla/5.0 (RotalinkBot; +https://rotalink.tr)"}
MAX_IMG = 4_000_000
MAX_PDF = 4_000_000


# ---------------- rakip gönderisinin görselleri ----------------
def _download(url, limit):
    try:
        r = requests.get(url, timeout=40, headers=UA)
        if r.status_code != 200 or len(r.content) > limit:
            return None
        mime = (r.headers.get("content-type") or "").split(";")[0].strip()
        return mime, r.content
    except Exception as e:
        print("indirilemedi", url[:80], e)
        return None


def post_images(card, limit=4):
    urls = list(card.get("images") or [])
    for k in ("media_url", "thumbnail_url"):
        u = card.get(k)
        if u and u not in urls and not re.search(r"\.mp4(\?|$)", u):
            urls.append(u)
    out = []
    for u in urls[:limit]:
        got = _download(u, MAX_IMG)
        if got and got[0].startswith("image/"):
            out.append(got)
    return out


BRIEF_RULES = """Sen bir Instagram içerik analistisin. Sana bir rakip gönderisinin GÖRSELLERİ ve açıklaması veriliyor.
Görsellerdeki TÜM yazıları dikkatle oku (başlıklar, kartlar, fiyat etiketleri, küçük notlar, telefon, logo yazıları).
Sadece şu JSON'u döndür:
{
 "konu": "gönderinin asıl konusu, 1 cümle",
 "il": ["geçen il(ler)"], "ilce": ["geçen ilçe/semt/mevki"],
 "tesisler": ["görselde/metinde adı geçen konaklama tesisleri, yazıldığı gibi"],
 "tesis_turu": "kamu | belediye | özel | karışık | belirsiz",
 "yerler": ["adı geçen gezi yeri, milli park, kaplıca, kayak merkezi vb."],
 "ozellikler": ["öne çıkan somut özellikler: termal havuz, kahvaltı dahil, denize sıfır, kayak pistine yakın vb."],
 "rakamlar": ["görselde/metinde geçen fiyat, saat, mesafe vb. rakamlar ve neye ait oldukları"],
 "gorsel_yazilar": ["görseldeki yazılar, sırasıyla, kısaltmadan (en fazla 25 satır)"],
 "format": "görselin kurgusu: hook nasıl, kaç kart/slayt, hangi bilgi nerede, neden dikkat çekiyor (2-3 cümle)",
 "hedef_kitle": "kime hitap ediyor",
 "arama_terimleri": ["bu konuyu araştırmak için en iyi 3 kısa arama/ansiklopedi başlığı"]
}
Görselde göremediğin bir şeyi yazma; emin değilsen boş bırak."""


def analyze_post(card, llm, parse_json):
    """Rakip gönderisini (görsel + açıklama) okuyup yapılandırılmış özet çıkarır."""
    imgs = post_images(card)
    user = (f"Sayfa: @{card.get('sayfa')} · ❤️ {card.get('like_count')} · tür: {card.get('media_product_type')}\n"
            f"Görsel sayısı: {len(imgs)}\nAçıklama:\n{(card.get('caption') or '')[:2500]}")
    try:
        brief = parse_json(llm(BRIEF_RULES, user, max_tokens=3000, light=True, attachments=imgs or None,
                               json_mode=True))
    except Exception as e:
        print("görsel analizi yapılamadı:", e)
        if not imgs:
            return {}
        try:  # görselsiz ikinci deneme
            brief = parse_json(llm(BRIEF_RULES, user, max_tokens=3000, light=True, json_mode=True))
        except Exception:
            return {}
    brief = brief if isinstance(brief, dict) else {}
    brief["_gorsel_sayisi"] = len(imgs)
    return brief


# ---------------- dış kaynaklar ----------------
def _clean_html(text):
    text = re.sub(r"(?is)<(script|style|noscript|svg|header|footer|nav)[^>]*>.*?</\1>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def official_source(url):
    """Tesisin resmi sayfası: HTML ise metin, PDF ise ek (Gemini/Claude PDF'i kendisi okur)."""
    if not url or not url.startswith("http"):
        return None
    got = _download(url, MAX_PDF)
    if not got:
        return None
    mime, data = got
    if mime == "application/pdf" or url.lower().split("?")[0].endswith(".pdf"):
        return {"url": url, "pdf": data}
    if mime.startswith("image/"):
        return {"url": url, "image": (mime, data)}
    try:
        text = _clean_html(data.decode("utf-8", "ignore"))
    except Exception:
        return None
    return {"url": url, "text": text[:3500]} if len(text) > 200 else None


def wiki(title):
    """Türkçe Vikipedi özeti (gezi yeri/ilçe bilgisi için)."""
    try:
        s = requests.get("https://tr.wikipedia.org/w/api.php", headers=UA, timeout=20, params={
            "action": "query", "list": "search", "srsearch": title, "format": "json", "srlimit": 1}).json()
        hits = s.get("query", {}).get("search") or []
        if not hits:
            return None
        t = hits[0]["title"]
        r = requests.get("https://tr.wikipedia.org/api/rest_v1/page/summary/" + quote(t.replace(" ", "_")),
                         headers=UA, timeout=20).json()
        ex = r.get("extract")
        if not ex:
            return None
        return {"baslik": t, "ozet": ex[:900],
                "url": (r.get("content_urls") or {}).get("desktop", {}).get("page")
                or "https://tr.wikipedia.org/wiki/" + quote(t.replace(" ", "_"))}
    except Exception as e:
        print("vikipedi:", e)
        return None


YER_GENEL = set("""milli parkı park gölü göl kalesi kale müzesi müze camii cami şelalesi şelale mağarası kanyonu
tabiat alanı mesire piknik plajı plaj koyu dağı yaylası yayla köprüsü kilisesi mevkii tepesi sosyal tesisleri bahçesi
evi merkezi kayak termal kaplıca kaplıcaları hamamı çarşısı kulesi sarayı adası barajı ormanı vadisi aile""".split())


IL_TOK = set()


def yer_eslesme(text, iller):
    """Metinde ayırt edici adı geçen Rotalink gezi yerleri."""
    db = tesisler.load()
    if not IL_TOK:
        IL_TOK.update(w for r in db["rows"] for w in tesisler.norm(r["il"]))
    words = set(tesisler.norm(text))
    hits = []
    for g in tesisler._cache.get("geziler", []):
        if iller and g.get("il") not in iller:
            continue
        toks = ({w for w in tesisler.norm(g.get("isim")) if len(w) > 3} - YER_GENEL - tesisler.STOP
                - IL_TOK)
        if toks and toks <= words and any(len(w) >= 5 for w in toks):
            hits.append(g)
    return hits[:5]


# ---------------- araştırma dosyası ----------------
def gather(request_text, brief=None, iller=None, max_pdf=2):
    """Odak tesisleri seçer ve hakkındaki doğrulanmış bilgiyi toplar."""
    brief = brief or {}
    probe = request_text + " " + json.dumps(brief, ensure_ascii=False)
    iller = list(dict.fromkeys((iller or []) + [i for i in brief.get("il") or [] if isinstance(i, str)]))
    if not iller:
        iller = tesisler.iller_in(probe)
    db = tesisler.load()
    known_il = {r["il"] for r in db["rows"]}
    iller = [i for i in iller if i in known_il][:6] or tesisler.iller_in(probe)
    if not iller:
        hits = yer_eslesme(probe, [])
        if len({g["il"] for g in hits}) == 1:
            iller = [hits[0]["il"]]
    ilceler = [x for x in brief.get("ilce") or [] if isinstance(x, str)]
    # istekte geçen ilçe adları da (ör. «Kızılcahamam»)
    words = " " + " ".join(tesisler.norm(probe)) + " "
    for p, il in db["places"].items():
        if il in iller and p != " ".join(tesisler.norm(il)) and f" {p} " in words:
            ilceler.append(p)
    # istekte geçen gezi yeri (ör. «Soğuksu» → Soğuksu Milli Parkı, Ankara/Kızılcahamam)
    for g in yer_eslesme(probe, iller):
        iller = iller or [g["il"]]
        if g["il"] in iller and g.get("adres"):
            ilceler.append(g["adres"].split(",")[0])
    if not iller:
        return {"iller": [], "odak": [], "ekler": [], "kaynaklar": [], "metin": "", "fiyatlar": set()}
    konu = " ".join([brief.get("konu") or ""] + [str(x) for x in brief.get("ozellikler") or []] + [request_text])
    odak = tesisler.focus(probe, iller, ilceler, brief.get("tesisler") or [], konu) if iller else []

    out = {"iller": iller, "odak": odak, "ekler": [], "kaynaklar": [], "notlar": []}
    blocks = []
    if odak:
        blocks.append("ODAK TESİSLER (içerik BUNLARIN üzerine kurulacak; bilgi yalnızca buradan):\n"
                      + "\n\n".join(tesisler.dossier(r) for r in odak))
    # resmi kaynak sayfaları
    seen = set()
    for r in odak:
        url = r.get("fiyat_kaynak")
        if not url or url in seen:
            continue
        seen.add(url)
        src = official_source(url)
        if not src:
            continue
        out["kaynaklar"].append(url)
        if src.get("text"):
            blocks.append(f"RESMİ SAYFA ({r['isim']}) {url}:\n{src['text']}")
        elif src.get("pdf") and sum(1 for m, _ in out["ekler"] if m == "application/pdf") < max_pdf:
            out["ekler"].append(("application/pdf", src["pdf"]))
            blocks.append(f"RESMİ TARİFE PDF'i ekte ({r['isim']}): {url}")
        elif src.get("image"):
            out["ekler"].append(src["image"])
            blocks.append(f"RESMİ TARİFE GÖRSELİ ekte ({r['isim']}): {url}")
    # yakındaki gezi yerleri (Rotalink verisi)
    if iller:
        il0 = (odak[0]["il"] if odak else iller[0])
        ilce0 = (tesisler.ilce_of(odak[0]) if odak else None) or (ilceler[0] if ilceler else None)
        gz = tesisler.geziler_near(il0, ilce0)
        if gz:
            blocks.append("YAKINDAKİ GEZİ YERLERİ (Rotalink verisi):\n" + "\n".join(
                f"- {g['isim']} ({g.get('adres')}): {g.get('aciklama')}" for g in gz))
    # ansiklopedi: rakipte geçen yerler / arama terimleri
    terms = [x for x in (brief.get("yerler") or []) + (brief.get("arama_terimleri") or []) if isinstance(x, str)]
    for t in list(dict.fromkeys(terms))[:2]:
        w = wiki(t)
        if w and w["url"] not in out["kaynaklar"]:
            out["kaynaklar"].append(w["url"])
            blocks.append(f"ANSİKLOPEDİ — {w['baslik']} ({w['url']}):\n{w['ozet']}")
    out["metin"] = "\n\n".join(blocks)
    il_rows = [r for r in db["rows"] if r["il"] in iller]
    out["fiyatlar"] = tesisler.prices_of(il_rows)
    out["manset_fiyatlar"] = tesisler.prices_of(il_rows, adult_only=True)
    return out


# ---------------- kalite kontrolü ----------------
PRICE_RE = re.compile(r"(\d{1,3}(?:[.\s]\d{3})+|\d+)(?:,(\d{1,2}))?\s*(?:TL|₺)", re.I)
GENERIC = re.compile(r"konforlu|huzur|keyfi|bütçe dostu|harika|eşsiz|muhteşem|unutulmaz|kaliteli hizmet|"
                     r"temiz oda|güvencesi|atmosfer", re.I)


def visible_text(spec):
    parts = [spec.get(k) for k in ("ust", "alt", "hap", "vurgu", "kapak_not")] + list(spec.get("hook") or [])
    for c in (spec.get("kartlar") or []) + (spec.get("slaytlar") or []):
        parts += [c.get("baslik"), c.get("alt"), c.get("metin"), c.get("deger")]
    return "\n".join(str(p) for p in parts if p)


def prices_in(text):
    out = []
    for m in PRICE_RE.finditer(text or ""):
        v = float(re.sub(r"[.\s]", "", m.group(1)) + ("." + m.group(2) if m.group(2) else ""))
        out.append(round(v, 2))
    return out


NUM_RE = re.compile(r"\d+(?:[.,]\d+)*")


def borrowed_numbers(vis, rakip, dosya):
    """Görselde geçen ama yalnızca rakibin metninde olan (bizim verimizde olmayan) rakamlar."""
    ours = set(NUM_RE.findall(dosya or ""))
    theirs = set(NUM_RE.findall(rakip or ""))
    return sorted({n for n in NUM_RE.findall(vis) if n in theirs and n not in ours and len(n.strip("0")) > 0})


def problems(spec, allowed, headline=None, rakip="", dosya=""):
    """Üretilen tasarımdaki somut hatalar (yapay zekâya düzeltmesi için geri bildirilir)."""
    errs = []
    vis = visible_text(spec)
    borrowed = borrowed_numbers(vis, rakip, dosya) if rakip else []
    if borrowed:
        errs.append("Şu rakamlar rakibin gönderisinden alınmış, bizim tesis verimizde yok (rakibin tesisi için "
                    "geçerli, bizimki için değil): " + ", ".join(borrowed) + ". Kaldır ya da dosyadaki bir bilgiyle değiştir.")
    ps = set(prices_in(vis))
    if len(ps) > 1:
        errs.append(f"Görselde {len(ps)} farklı fiyat var; EN FAZLA 1 fiyat olmalı.")
    bad = [p for p in set(prices_in(vis + "\n" + (spec.get("gonderi_metni") or ""))) if allowed and p not in allowed]
    if bad:
        errs.append("Şu fiyatlar tesis verisinde yok (uydurma ya da hesaplanmış): "
                    + ", ".join(tesisler.tl(b) for b in bad) + ". Yalnızca verideki rakamları kullan.")
    elif ps and not allowed:
        errs.append("Fiyat yazdın ama odak tesisin doğrulanmış fiyatı yok; fiyatı kaldır.")
    elif headline and ps - headline:
        errs.append("Görseldeki fiyat (" + ", ".join(tesisler.tl(p) for p in ps - headline) + ") çocuk/ek yatak/yemek "
                    "gibi bir satıra ait; manşette yetişkin oda fiyatı (tesis dosyasındaki MANŞET FİYAT) kullan.")
    cards = (spec.get("kartlar") or []) + (spec.get("slaytlar") or [])
    vague = [c.get("baslik") for c in cards
             if GENERIC.search(f"{c.get('baslik')} {c.get('alt')} {c.get('metin')}")
             and not re.search(r"\d", f"{c.get('baslik')} {c.get('alt')} {c.get('metin')} {c.get('deger')}")]
    if vague:
        errs.append("Şu kartlar genel/boş laf içeriyor, somut bilgi (fiyat satırı, saat, dahil olanlar, telefon, "
                    "mesafe, yakındaki yer) ile değiştir: " + ", ".join(str(v) for v in vague))
    return errs
