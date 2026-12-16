"""Claude API: fikir önerisi ve içerik (görsel planı + gönderi metni) üretimi."""
import json
import re

import requests

from common import ANTHROPIC_KEY, ANTHROPIC_MODEL

ROTALINK_DATA = "https://raw.githubusercontent.com/Serdarza/rotalink-data/main/fiyatlar.json"

BRAND = """Marka: Rotalink – Kamu Misafirhaneleri ve Ücretleri (Instagram: rotalink_tr). Uygulama 81 il ve KKTC'deki
öğretmenevi, polisevi, orduevi, sosyal tesis, kamp alanı vb. kamu misafirhanelerinin fiyat, konum ve iletişim
bilgilerini verir. Detaylı fiyatlar uygulamadadır. Dil: Türkçe. Kitle: tatil/konaklama arayan aileler, kamu
personeli ve sivil vatandaşlar."""


def claude(system, user, web=False, max_tokens=4000):
    body = {"model": ANTHROPIC_MODEL, "max_tokens": max_tokens, "system": system,
            "messages": [{"role": "user", "content": user}]}
    if web:
        body["tools"] = [{"type": "web_search_20250305", "name": "web_search", "max_uses": 6}]
    r = requests.post("https://api.anthropic.com/v1/messages", json=body, timeout=600,
                      headers={"x-api-key": ANTHROPIC_KEY, "anthropic-version": "2023-06-01",
                               "content-type": "application/json"})
    js = r.json()
    if "error" in js:
        raise RuntimeError(js["error"].get("message", str(js["error"])))
    return "".join(b.get("text", "") for b in js.get("content", []) if b.get("type") == "text")


def parse_json(text):
    m = re.search(r"\{.*\}|\[.*\]", text, re.S)
    if not m:
        raise ValueError("Yapay zekâ JSON döndürmedi")
    return json.loads(m.group(0))


# ---------------- fikirler ----------------
def ideas_from_posts(posts):
    system = BRAND + "\nSen bir Instagram içerik stratejistisin. Kısa ve net yaz."
    user = ("Takip ettiğim sayfaların son 30 günde en çok beğeni alan gönderileri (JSON):\n"
            + json.dumps(posts, ensure_ascii=False)[:15000]
            + "\n\nBunlardan Rotalink'e uyarlanabilecek 5 içerik fikri çıkar. Kopyalama yok, formatı/konuyu uyarla. "
              "Sadece JSON dizi döndür: [{\"baslik\": \"..\", \"neden\": \"hangi gönderi neden tuttu, 1 cümle\", "
              "\"tur\": \"gorsel\" veya \"reels\", \"uret_metni\": \"bu fikri üretmek için bota yazılacak tek cümle\"}]")
    return parse_json(claude(system, user))


# ---------------- Rotalink verisi ----------------
def rotalink_context(request_text):
    """İstekte geçen il(ler)in tesislerini Rotalink veritabanından getirir."""
    try:
        data = requests.get(ROTALINK_DATA, timeout=60).json()["tesisler"]
    except Exception:
        return ""
    low = request_text.replace("İ", "i").replace("I", "ı").lower()
    iller = {t.get("il", "") for t in data}
    found = [il for il in iller if il and il.replace("İ", "i").replace("I", "ı").lower() in low]
    rows = []
    for t in data:
        if t.get("il") in found:
            rows.append({k: t.get(k) for k in ("il", "isim", "fiyat_sivil", "fiyat_kamu_personeli",
                                                "fiyat_kurum_personeli", "kaynak", "gecerlilik")})
            tar = t.get("tarife") or {}
            rows[-1]["notlar"] = (tar.get("notlar") or [])[:3]
            rows[-1]["giris"] = tar.get("giris_saati")
    return json.dumps(rows[:60], ensure_ascii=False) if rows else ""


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
- 3 ile 5 kart. Bilgiler kısa, somut, merak uyandıran.
- Görselde EN FAZLA 1 fiyat olur; detay fiyatlar Rotalink uygulamasında denir.
- Rakam uydurma. Önce verilen Rotalink verisini kullan, yoksa resmi kaynaklarda ara; bulunamayanı yazma.
- Kişi/hedef gösterme yok; yanıltıcı ifade yok.
- Yorum anahtar kelimesi DAİMA "ROTALINK". DM'de sadece uygulama linki gider; DM'de bilgi vaat etme.
- gonderi_metni: hook ilk satır (görseldeki hook'u kelimesi kelimesine tekrarlama), 2-4 kısa emojili bilgi satırı,
  "👉 Takip et, yorumlara \\"ROTALINK\\" yaz, uygulama linkini DM'den gönderelim! 📩",
  "📌 Kaydet, gezmeyi seven arkadaşını etiketle!", son satırda TAM 5 kısa tek kelimelik popüler hashtag, #keşfet dahil."""


def make_spec(request_text, kind, previous=None):
    system = BRAND + "\nSen Rotalink'in sosyal medya tasarımcısı ve araştırmacısısın.\n" + SPEC_RULES
    ctx = rotalink_context(request_text + " " + json.dumps(previous or {}, ensure_ascii=False))
    user = f"İstek: {request_text}\nİstenen tür: {kind}\n"
    if ctx:
        user += f"\nRotalink veritabanı (güncel 2026 fiyatlar, öncelikli kaynak):\n{ctx}\n"
    if previous:
        user += ("\nBu önceki tasarımı isteğe göre düzelt, istenmeyen yerleri aynen koru:\n"
                 + json.dumps(previous, ensure_ascii=False))
    spec = parse_json(claude(system, user, web=True, max_tokens=6000))
    spec["tur"] = kind
    return spec
