"""Yapay zekâ: fikir önerisi ve içerik (görsel planı + gönderi metni) üretimi.
GEMINI_API_KEY varsa Gemini (ücretsiz katman, Google Arama ile), yoksa Claude API kullanılır."""
import json
import re

import requests

from common import ANTHROPIC_KEY, ANTHROPIC_MODEL, GEMINI_KEY, GEMINI_MODEL

ROTALINK_DATA = "https://raw.githubusercontent.com/Serdarza/rotalink-data/main/fiyatlar.json"

BRAND = """Marka: Rotalink – Kamu Misafirhaneleri ve Ücretleri (Instagram: rotalink_tr). Uygulama 81 il ve KKTC'deki
öğretmenevi, polisevi, orduevi, sosyal tesis, kamp alanı vb. kamu misafirhanelerinin fiyat, konum ve iletişim
bilgilerini verir. Detaylı fiyatlar uygulamadadır. Dil: Türkçe. Kitle: tatil/konaklama arayan aileler, kamu
personeli ve sivil vatandaşlar."""


def _b64(data):
    import base64
    return base64.b64encode(data).decode()


def claude(system, user, web=False, max_tokens=4000, attachments=None):
    content = user
    if attachments:
        content = []
        for mime, data in attachments:
            typ = "document" if mime == "application/pdf" else "image"
            content.append({"type": typ, "source": {"type": "base64", "media_type": mime, "data": _b64(data)}})
        content.append({"type": "text", "text": user})
    body = {"model": ANTHROPIC_MODEL, "max_tokens": max_tokens, "system": system,
            "messages": [{"role": "user", "content": content}]}
    if web:
        body["tools"] = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 6}]
    r = requests.post("https://api.anthropic.com/v1/messages", json=body, timeout=600,
                      headers={"x-api-key": ANTHROPIC_KEY, "anthropic-version": "2023-06-01",
                               "content-type": "application/json"})
    js = r.json()
    if "error" in js:
        raise RuntimeError(js["error"].get("message", str(js["error"])))
    return "".join(b.get("text", "") for b in js.get("content", []) if b.get("type") == "text")


GEMINI = "https://generativelanguage.googleapis.com/v1beta"
_gemini_model = None
# Ücretsiz katmanda Google Arama kotası yok (her deneme boşa 1 istek harcar) → varsayılan KAPALI.
# Ücretli plana geçilirse GitHub değişkeni GEMINI_SEARCH=1 ile açılabilir.
import os as _os
_no_search = _os.environ.get("GEMINI_SEARCH") != "1"


def _pick_gemini_model():
    """GEMINI_MODEL çalışmazsa hesapta açık olan en uygun Flash modelini bulur."""
    r = requests.get(f"{GEMINI}/models", headers={"x-goog-api-key": GEMINI_KEY}, timeout=60).json()
    names = [m["name"].split("/", 1)[1] for m in r.get("models", [])
             if "generateContent" in m.get("supportedGenerationMethods", [])]
    for pref in ("flash-latest", "flash"):
        cands = [n for n in names if pref in n and "lite" not in n and "image" not in n and "tts" not in n
                 and "live" not in n and "audio" not in n]
        if cands:
            return sorted(cands)[-1]
    if names:
        return names[0]
    raise RuntimeError("Gemini anahtarıyla kullanılabilen model bulunamadı: " + str(r.get("error", ""))[:200])


def gemini(system, user, web=False, max_tokens=8000, _sources=None, model=None, attachments=None, json_mode=False):
    global _gemini_model, _no_search
    model = model or _gemini_model or GEMINI_MODEL
    web = web and not _no_search
    parts = [{"inline_data": {"mime_type": mime, "data": _b64(data)}} for mime, data in attachments or []]
    parts.append({"text": user})
    body = {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"maxOutputTokens": max_tokens, "temperature": 0.7}}
    if json_mode and not web:  # arama aracıyla JSON modu birlikte kullanılamıyor
        body["generationConfig"]["responseMimeType"] = "application/json"
    if web:
        body["tools"] = [{"google_search": {}}]
    # Ücretsiz katman: her Flash modeli günde ~20 istek, Flash Lite günde ~500 → sırayla dene, en son Lite
    yedek = [m for m in ("gemini-flash-latest", "gemini-3.6-flash", "gemini-3-flash-preview", "gemini-3.5-flash",
                         "gemini-flash-lite-latest") if m != model]
    for attempt in range(8):
        r = requests.post(f"{GEMINI}/models/{model}:generateContent", json=body, timeout=600,
                          headers={"x-goog-api-key": GEMINI_KEY, "content-type": "application/json"})
        js = r.json()
        err = js.get("error")
        if not err:
            break
        msg = err.get("message", str(err))
        if r.status_code == 404 and attempt == 0:  # model adı bu hesapta yok → uygun olanı bul
            model = _gemini_model = _pick_gemini_model()
            continue
        if web and (r.status_code == 429 or "search" in msg.lower() or "grounding" in msg.lower()
                    or "tool" in msg.lower()):
            _no_search = True
            body.pop("tools", None)  # arama kotası/desteği yoksa aramasız dene
            web = False
            continue
        if r.status_code in (500, 502, 503, 504) or "high demand" in msg.lower() or "overloaded" in msg.lower():
            # Google tarafında anlık yoğunluk: biraz bekle, sonra başka Flash modeline geç
            import time
            time.sleep(6 * (attempt + 1))
            if attempt >= 1 and yedek:
                model = yedek.pop(0)
                print("Gemini yoğun, yedek model:", model)
            if attempt < 7:
                continue
            raise RuntimeError("Gemini şu an çok yoğun (Google tarafı). 1-2 dk sonra tekrar dene.")
        if r.status_code == 404 and yedek and attempt > 0:
            model = yedek.pop(0)
            continue
        if r.status_code == 429 and yedek and ("quota" in msg.lower() or "exceeded" in msg.lower()):
            model = _gemini_model = yedek.pop(0)  # her modelin ücretsiz kotası ayrı → sıradakine geç
            print("Gemini kotası doldu, yedek model:", model)
            continue
        if r.status_code == 429 and attempt < 3:
            import time
            time.sleep(20 * (attempt + 1))
            continue
        if r.status_code == 429:
            raise RuntimeError("Gemini ücretsiz günlük kotası tüm modellerde doldu; birkaç saat sonra (en geç yarın) "
                           "tekrar dene.")
        raise RuntimeError("Gemini: " + msg[:300])
    cand = (js.get("candidates") or [{}])[0]
    text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []) if not p.get("thought"))
    if _sources is not None:
        for ch in (cand.get("groundingMetadata") or {}).get("groundingChunks", []):
            w = ch.get("web") or {}
            if w.get("uri"):
                _sources.append(w.get("title") or w["uri"])
    if not text:
        raise RuntimeError("Gemini boş cevap döndü (" + str(cand.get("finishReason")) + ")")
    return text


def llm(system, user, web=False, max_tokens=6000, sources=None, light=False, attachments=None, json_mode=False):
    if GEMINI_KEY:  # light: küçük işler ayrı kotası olan hafif modelle
        return gemini(system, user, web=web, max_tokens=max_tokens, _sources=sources,
                      model="gemini-flash-lite-latest" if light else None, attachments=attachments,
                      json_mode=json_mode)
    return claude(system, user, web=web, max_tokens=max_tokens, attachments=attachments)


def parse_json(text):
    text = re.sub(r"```(?:json)?", "", text)
    m = re.search(r"\{.*\}|\[.*\]", text, re.S)
    if not m:
        raise ValueError("Yapay zekâ JSON döndürmedi")
    return json.loads(m.group(0))


# ---------------- fikirler ----------------
def ideas_from_posts(posts):
    system = BRAND + "\nSen bir Instagram içerik stratejistisin. Kısa ve net yaz."
    user = ("Takip ettiğim sayfaların son 30 günde en çok beğeni alan gönderileri (JSON):\n"
            + json.dumps([{k: v for k, v in p.items() if k not in ("children", "media_url", "thumbnail_url", "images")}
                          for p in posts], ensure_ascii=False)[:15000]
            + "\n\nBunlardan Rotalink'e uyarlanabilecek 5 içerik fikri çıkar. Kopyalama yok, formatı/konuyu uyarla. "
              "Sadece JSON dizi döndür: [{\"baslik\": \"..\", \"neden\": \"hangi gönderi neden tuttu, 1 cümle\", "
              "\"tur\": \"gorsel\" veya \"reels\", \"uret_metni\": \"bu fikri üretmek için bota yazılacak tek cümle\"}]")
    return parse_json(llm(system, user))


# ---------------- Rotalink verisi ----------------
SPEC_RULES = """Sadece şu JSON'u döndür:
{
 "tur": "gorsel" veya "reels",
 "ust": "kırmızı bağlam bandı, BÜYÜK HARF, en fazla 24 karakter (ör. ANKARA DİYANET EVİ'NDE)",
 "hook": ["sarı ana hook 1. satır (≤12 karakter)", "2. satır (≤12 karakter, opsiyonel)"],
 "alt": "kırmızı alt bant: tek fiyat veya karşıtlık, ≤24 karakter (ör. KİŞİ BAŞI 1.425 TL'DEN!)",
 "hap": "lacivert bölüm başlığı, emoji ile, ≤38 karakter",
 "kartlar": [{"baslik": "≤24 karakter", "alt": "emoji + ≤30 karakter", "deger": "≤8 karakter veya boş"}],
 "vurgu": "kartların altında sarı şerit, ör. 📞 REZERVASYON: 0312 ... (yoksa boş)",
 "dm_kutusu": ["📲 TÜM ODA FİYATLARI İÇİN", "UYGULAMA LİNKİ DM'DE!"],
 "gonderi_metni": "Instagram açıklaması",
 "kaynaklar": ["url"],
 "emin_olunmayan": ["doğrulanamayan bilgiler"]
}
Kurallar:
- 3 ile 4 kart (vurgu boşsa en fazla 5). Bilgiler kısa, somut, merak uyandıran; kart başlığı ≤22, alt ≤30 karakter.
- Görselde EN FAZLA 1 fiyat olur; detay fiyatlar Rotalink uygulamasında denir.
- Fiyat yazarsan KİME ait olduğunu belirt (ör. "SİVİL 1.600 TL'DEN"). Varsayılan olarak SİVİL fiyatı kullan; öğretmen
  ya da kamu fiyatını genel fiyat gibi gösterme. Kendin bölme/çarpma yapıp "kişi başı" fiyat türetme; veride ne
  yazıyorsa onu yaz. Emin değilsen fiyat yerine fiyatsız bir karşıtlık kullan.
- Rakam uydurma. Tesis, fiyat, telefon, adres için YALNIZCA verilen Rotalink tesis listesini kullan.
- İnternet araman yoksa YALNIZCA verilen Rotalink verisini ve istekteki rakip açıklamasını kullan. Bunlarda olmayan
  telefon, fiyat, saat, mesafe gibi bilgileri ASLA uydurma; görsele koyma, "emin_olunmayan"a yaz.
- Kişi/hedef gösterme yok; yanıltıcı ifade yok.
- Yorum anahtar kelimesi DAİMA "ROTALINK". DM'de sadece uygulama linki gider; DM'de bilgi vaat etme.
- gonderi_metni: hook ilk satır (görseldeki hook'u kelimesi kelimesine tekrarlama), 2-4 kısa emojili bilgi satırı,
  "👉 Takip et, yorumlara \\"ROTALINK\\" yaz, uygulama linkini DM'den gönderelim! 📩",
  "📌 Kaydet, gezmeyi seven arkadaşını etiketle!", son satırda TAM 5 kısa tek kelimelik popüler hashtag, #keşfet dahil."""


RESEARCH_RULES = """ARAŞTIRMA DOSYASI KURALLARI (çok önemli):
- İçeriği "ODAK TESİSLER" üzerine kur. Kartların/slaytların her biri o tesislere ait SOMUT bir bilgi taşısın:
  tarife başlığı (ör. "Termal Oteli"), oda tipi ve fiyat satırı, giriş-çıkış saati, fiyata dahil olanlar, kurallar,
  indirimler, telefon, ilçe/adres, yakındaki gezi yeri ve özelliği. "Konforlu oda", "huzur", "keyif",
  "bütçe dostu" gibi genel laflar YASAK.
- Rakip gönderisindeki tesis Rotalink verisinde yoksa (özel/belediye oteli) onun adını yazma; aynı ilçe/bölgedeki
  ODAK kamu tesisleriyle aynı ihtiyaca (termal, kayak, deniz, kahvaltı…) cevap veren özgün bir içerik kur.
- Başlıkta bir ilçe yazıyorsan kartlarda yalnızca o ilçedeki tesisleri kullan.
- Görseldeki tek fiyat için tesis dosyasındaki "MANŞET FİYAT"ı kullan ve kime/hangi odaya ait olduğunu belli et
  (ör. "SİVİL 1.600 TL'DEN"). Çocuk, ek yatak, paylaşımlı oda fiyatını manşet yapma. Hesaplama yapma.
- Resmi sayfa/PDF/ansiklopedi bilgisini kullanabilirsin; kullandığın her kaynağın URL'sini "kaynaklar"a yaz.
- Rakibin başlığını, cümlelerini, kart düzenini kopyalama; rakibin görselde neyi neden öne çıkardığından ilham al.
- Rakibin gönderisindeki rakamlar (mesafe, süre, fiyat, kapasite) RAKİBİN tesisine aittir; bizim tesisler için kullanma.
- Başlıkta "termal/kaplıca/kayak" gibi bir özellik vaat ediyorsan manşet fiyat da o özelliği taşıyan tesise ait olsun."""


def _public(spec):
    return {k: v for k, v in (spec or {}).items() if not k.startswith("_")}


def generate_with_facilities(system, request_text, user, previous, max_tokens, card=None):
    """Araştırma dosyası (rakip görsel analizi + odak tesisler + resmi kaynak + gezi yerleri) ile üretir,
    sonra tesis adı / fiyat / genel laf kontrolü yapıp gerekirse düzelttirir."""
    import research
    import tesisler
    meta = dict((previous or {}).get("_arastirma") or {})
    brief = meta.get("brief")
    if card and brief is None:
        brief = research.analyze_post(card, llm, parse_json)
    probe = request_text + " " + json.dumps(_public(previous), ensure_ascii=False)
    try:
        iller = tesisler.iller_in(probe + " " + json.dumps(brief or {}, ensure_ascii=False))
        if not iller and not (brief or {}).get("il"):
            iller = sorted({g["il"] for g in research.yer_eslesme(probe, [])})[:1]  # «Soğuksu» → Ankara
        if not iller and not (brief or {}).get("il"):  # istekte il adı yok → hangi illerle ilgili olduğunu sor
            raw = llm("Sadece JSON dizi döndür: isteğin ilgili olduğu Türkiye il adları (en fazla 6), ör. [\"Erzurum\"]. "
                      "Genel bir istekse en uygun 3-6 ili seç.", request_text, max_tokens=300, light=True)
            iller = [i for i in json.loads(re.search(r"\[.*\]", raw, re.S).group(0)) if isinstance(i, str)][:6]
        res = research.gather(probe, brief, iller)
        ctx, iller = tesisler.context(probe, res["iller"]) if res["iller"] else ("", [])
    except Exception as e:
        print("araştırma/tesis verisi alınamadı:", e)
        res, ctx, iller = {"metin": "", "ekler": [], "kaynaklar": [], "fiyatlar": set(), "odak": []}, "", []
    rakip = ((card or {}).get("caption") or "") + " " + " ".join(str(x) for x in (brief or {}).get("rakamlar") or []) \
        + " " + " ".join(str(x) for x in (brief or {}).get("gorsel_yazilar") or [])
    system += "\n" + tesisler.RULE + "\n" + RESEARCH_RULES
    if brief:
        user += ("\nRAKİP GÖNDERİSİNİN ANALİZİ (görseller okunarak çıkarıldı; bilgi kaynağı DEĞİL, sadece konu/ilham):\n"
                 + json.dumps({k: v for k, v in brief.items() if not k.startswith("_")}, ensure_ascii=False) + "\n")
    if res.get("metin"):
        user += "\n=== ARAŞTIRMA DOSYASI ===\n" + res["metin"] + "\n=== DOSYA SONU ===\n"
    if ctx:
        user += (f"\nRotalink tesis listesi ({', '.join(iller)}; yalnızca AÇIK tesisler; fiyatlar resmi 2026 tarifesi). "
                 f"Tesis adı, adres, telefon ve fiyatı SADECE buradan ya da araştırma dosyasından al:\n{ctx}\n")
    else:
        user += "\nRotalink tesis listesi: BOŞ. Bu yüzden hiçbir tesis adı yazma.\n"
    found, feedback = [], []
    spec = None
    for attempt in range(3):
        extra = ""
        if feedback:
            extra = ("\n\nÖNCEKİ CEVABIN REDDEDİLDİ, şunları düzelt:\n- " + "\n- ".join(feedback)
                     + "\nÖnceki cevabın:\n" + json.dumps(_public(spec), ensure_ascii=False)[:6000])
        spec = parse_json(llm(system, user + extra, web=True, max_tokens=max_tokens, sources=found,
                              attachments=res.get("ekler") or None))
        feedback = []
        try:
            bad = tesisler.invalid(spec)
            if bad:
                feedback.append("Şu tesisler Rotalink listesinde yok ya da kapalı/yıkık: " + ", ".join(bad)
                                + ". Bunları hiçbir yerde kullanma; yalnızca listedeki tesisleri kullan.")
        except Exception as e:
            print("tesis kontrolü yapılamadı:", e)
        feedback += research.problems(spec, res.get("fiyatlar") or set(), res.get("manset_fiyatlar"),
                                      rakip=rakip, dosya=(res.get("metin") or "") + ctx)
        if not feedback:
            break
        print("Düzeltme isteniyor:", feedback)
    if feedback and any("Rotalink listesinde yok" in f for f in feedback):
        raise RuntimeError("Yapay zekâ Rotalink verisinde olmayan ya da kapalı tesis yazmakta ısrar etti. "
                           "İsteği il/ilçe adıyla tekrar yaz.")
    if feedback:  # küçük kusurlar: taslağı yine gönder ama kullanıcıyı uyar
        spec.setdefault("emin_olunmayan", []).extend("Otomatik kontrol: " + f for f in feedback)
    src = list(dict.fromkeys((spec.get("kaynaklar") or []) + res.get("kaynaklar", []) +
                             [r["fiyat_kaynak"] for r in res.get("odak", []) if r.get("fiyat_kaynak")]))
    spec["kaynaklar"] = [s for s in src if isinstance(s, str) and s.startswith("http")][:8] or spec.get("kaynaklar")
    spec["_arastirma"] = {"brief": brief or {}, "odak": [r["isim"] for r in res.get("odak", [])]}
    return spec, found


def make_spec(request_text, kind, previous=None, card=None):
    system = BRAND + "\nSen Rotalink'in sosyal medya tasarımcısı ve araştırmacısısın.\n" + SPEC_RULES
    user = f"İstek: {request_text}\nİstenen tür: {kind}\n"
    if previous:
        user += ("\nBu önceki tasarımı isteğe göre düzelt, istenmeyen yerleri aynen koru:\n"
                 + json.dumps(_public(previous), ensure_ascii=False))
    spec, found = generate_with_facilities(system, request_text, user, previous, 8000, card)
    spec["tur"] = kind
    spec["gonderi_metni"] = fix_hashtags(spec.get("gonderi_metni", ""))
    if found and not spec.get("kaynaklar"):
        spec["kaynaklar"] = list(dict.fromkeys(found))[:6]
    return spec


# ---------------- kaydırmalı gönderi (carousel) ----------------
POPULER = ["#keşfet", "#tatil", "#seyahat", "#gezi", "#otel", "#türkiye"]


def fix_hashtags(text, n=5):
    """Açıklamadaki etiketleri temizleyip TAM n kısa popüler etiket koyar; #keşfet her zaman ilk sırada."""
    tags = re.findall(r"#[\wçğıöşüÇĞİÖŞÜ]+", text or "")
    body = re.sub(r"(?:\s*#[\wçğıöşüÇĞİÖŞÜ]+)+\s*$", "", (text or "").rstrip()).rstrip()
    body = re.sub(r"\n?^\s*(?:#[\wçğıöşüÇĞİÖŞÜ]+\s*)+$", "", body, flags=re.M).rstrip()
    out = ["#keşfet"]
    for t in tags + POPULER:
        t = t.lower().replace("İ", "i")
        if t in ("#kesfet", "#explore") or len(t) > 13 or t in out:
            continue
        out.append(t)
        if len(out) == n:
            break
    return body + "\n\n" + " ".join(out)


def carousel_rules(n):
    k = max(n - 2, 1)
    return f"""Sadece şu JSON'u döndür (kaydırmalı Instagram gönderisi, {n} görsel: kapak + {k} bilgi slaytı + kapanış):
{{
 "ust": "kırmızı bağlam bandı, BÜYÜK HARF, ≤24 karakter (ör. KIZILCAHAMAM'DA)",
 "hook": ["sarı ana hook 1. satır ≤12 karakter", "2. satır ≤12 karakter (opsiyonel)"],
 "alt": "kırmızı alt bant: tek fiyat (KİME ait olduğunu yaz, ör. SİVİL 1.600 TL'DEN!) veya karşıtlık, ≤24 karakter",
 "kapak_not": "kapakta merak cümlesi ≤32 karakter (ör. Kaydır, hepsini anlattık 👉)",
 "slaytlar": [TAM {k} adet {{"emoji": "tek emoji", "baslik": "≤28 karakter", "metin": "1-2 kısa cümle, ≤110 karakter, somut bilgi", "deger": "≤9 karakter veya boş"}}],
 "dm_kutusu": ["📲 TÜM ODA FİYATLARI İÇİN", "UYGULAMA LİNKİ DM'DE!"],
 "gonderi_metni": "açıklamalı Instagram metni (kurallar aşağıda)",
 "kaynaklar": ["url"],
 "emin_olunmayan": ["doğrulanamayan bilgiler"]
}}
Kurallar:
- Her bilgi slaytı TEK bir bilgi anlatır; slaytlar birbirini tekrar etmez; en ilginç bilgi ilk slaytta.
- Görsellerde EN FAZLA 1 fiyat geçer (kapakta veya bir slaytta); kime ait olduğunu yaz, varsayılan SİVİL. Kendin
  bölme/çarpma yapıp "kişi başı" fiyat türetme. Detay fiyatlar Rotalink uygulamasında denir.
- Rakam uydurma. Verilen Rotalink verisini kullan; internet araman yoksa YALNIZCA verilen veriyi ve istekteki rakip
  açıklamasını kullan. Bunlarda olmayan telefon, fiyat, saat, mesafe bilgilerini yazma, "emin_olunmayan"a yaz.
- Yorum anahtar kelimesi DAİMA "ROTALINK". DM'de sadece uygulama linki gider.
- gonderi_metni (açıklamalı, okunaklı):
  1. satır: emojili merak hook'u (kapaktaki hook'u kelimesi kelimesine tekrarlama)
  boş satır, sonra her bilgi slaytı için bir satır: "1️⃣ ...", "2️⃣ ..." (kısa açıklama)
  boş satır, "👉 Takip et, yorumlara \\"ROTALINK\\" yaz, uygulama linkini DM'den gönderelim! 📩"
  "📌 Kaydet, gezmeyi seven arkadaşını etiketle!"
  son satır: TAM 5 hashtag, kısa, tek kelime, en popüler: #keşfet mutlaka; ör. #keşfet #tatil #seyahat #gezi #otel
  (konuya uygun kısa bir il etiketi kullanabilirsin, ör. #ankara). Uzun/birleşik etiket yok."""


def make_carousel_spec(request_text, n, previous=None, card=None):
    system = BRAND + "\nSen Rotalink'in sosyal medya tasarımcısı ve araştırmacısısın.\n" + carousel_rules(n)
    user = f"İstek: {request_text}\nKaydırmalı gönderi, toplam {n} görsel.\n"
    if previous:
        user += ("\nBu önceki tasarımı isteğe göre düzelt, istenmeyen yerleri aynen koru:\n"
                 + json.dumps(_public(previous), ensure_ascii=False))
    spec, found = generate_with_facilities(system, request_text, user, previous, 9000, card)
    k = max(n - 2, 1)
    spec["slaytlar"] = (spec.get("slaytlar") or [])[:k]
    if not spec["slaytlar"]:
        raise RuntimeError("Yapay zekâ bilgi slaytı üretmedi")
    spec["tur"] = "carousel"
    spec["gonderi_metni"] = fix_hashtags(spec.get("gonderi_metni", ""))
    if found and not spec.get("kaynaklar"):
        spec["kaynaklar"] = list(dict.fromkeys(found))[:6]
    return spec
