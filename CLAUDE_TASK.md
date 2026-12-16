# Claude üretim görevi (saatlik)

Bu dosya, Serdarza'nın Claude zamanlanmış görevinin her çalışmada izlediği talimattır.
Amaç: Telegram botundaki **bekleyen üretim isteklerini** Rotalink için özgün Instagram içeriğine dönüştürmek.
**Instagram'a asla kendin paylaşma**, sadece taslak bırak. Paylaşımı kullanıcı Telegram'daki ✅ butonuyla yapar.

## 1. Hazırlık
- Repo: `Serdarza/rotalink-telegram-bot` (push erişimiyle ekle). Klon yoksa `/home/claude/rotalink-telegram-bot`'a
  klonla, varsa `git pull --rebase`.
- `state/state.json` → `requests` içinde `status == "bekliyor"` olanları al.
  `outbox/r<ID>.json` dosyası zaten varsa o isteği atla (bot henüz içe almamış).
- **Bekleyen istek yoksa hemen bitir** (araştırma, render, commit yapma). Tek satır: "Bekleyen istek yok."
- Bekleyen isteklerin hepsini işle (en fazla 10, en eskiden başla). Her isteği bitirir bitirmez hemen commit + push + poll tetikle; böylece ilk taslak diğerlerini beklemeden Telegram'a düşer.

## 2. İsteği anla
- `card` varsa: rakip gönderisi. `caption` içinden konu, tesis/il, fiyat, özellikleri çıkar.
  Rakibin metnini/ tasarımını KOPYALAMA; aynı konuyu Rotalink verisi ve kendi kurgunla özgün anlat.
  Gönderi `#Reklam` ise tesis özel işletme olabilir: Rotalink kamu misafirhaneleri markasıdır; aynı il/bölgedeki
  uygun **kamu tesisleriyle** benzer bir içerik kur (ör. "Karadeniz'de kahvaltı dahil kamu tesisleri").
- `text` varsa: kullanıcının kendi konusu. Başında "reels" varsa tür zaten `kind` alanında.
- `revise_of` varsa: düzeltme. `previous_spec`'i al, sadece `text`'teki isteği uygula, gerisini koru.

## 3. Araştır (rakam uydurma)
- Önce Rotalink verisi: `https://raw.githubusercontent.com/Serdarza/rotalink-data/main/fiyatlar.json`
  (`tesisler` listesi; il + isim; `fiyat_sivil`, `fiyat_kamu_personeli`, `tarife`, `kaynak`, `gecerlilik`).
  Ayrıca `tesisler_adres.json`. Repo'yu klonlamadan bu raw dosyaları indirip filtrele.
- Eksik bilgi için web araması; resmi kaynak öncelikli. Kaynak URL'lerini `kaynaklar`'a yaz.
- En az 1 kritik bilgiyi kaynağından doğrula. Doğrulanamayanı görsele koyma, `emin_olunmayan`'a yaz.
- Eski yıl fiyatı kullanma; fiyatın geçerlilik tarihini not et.

## 4. Tasarım planı (spec JSON)
`/tmp/spec_r<ID>.json` dosyasına yaz:
```json
{
 "_istek": "isteğin kısa özeti",
 "ust": "kırmızı bağlam bandı, BÜYÜK HARF, ≤24 karakter (ör. ANKARA DİYANET EVİ'NDE)",
 "hook": ["sarı ana hook satır 1 ≤12 kr", "satır 2 ≤12 kr (opsiyonel)"],
 "alt": "kırmızı alt bant: TEK fiyat veya karşıtlık, ≤24 kr (ör. KİŞİ BAŞI 1.425 TL'DEN!)",
 "hap": "lacivert bölüm başlığı, emoji ile, ≤38 kr",
 "kartlar": [{"baslik": "≤24 kr", "alt": "emoji + ≤30 kr", "deger": "≤8 kr veya boş"}],
 "vurgu": "sarı şerit, ör. 📞 REZERVASYON: 0312 ... (yoksa boş)",
 "dm_kutusu": ["📲 TÜM FİYATLAR İÇİN", "UYGULAMA LİNKİ DM'DE!"],
 "gonderi_metni": "Instagram açıklaması",
 "kaynaklar": ["url"],
 "emin_olunmayan": ["..."]
}
```
Kurallar (kullanıcının standartları):
- 3–5 kart; bilgiler kısa, somut, büyük ve okunaklı; merak uyandıran.
- Görselde **en fazla 1 fiyat**; detay fiyatlar "Rotalink uygulamasında".
- Yorum anahtar kelimesi **daima ROTALINK** (şablon zaten yazıyor). DM'de **sadece uygulama linki** gider;
  DM'de bilgi vaat etme, pratik bilgiler (telefon, giriş-çıkış, ödeme) görselde olsun.
- Kullanıcı istemedikçe belirli yerleri ekleme/çıkarma talebine uy (ör. "Anıtkabir'i yazma").
- `gonderi_metni`: 1. satır emojili merak hook'u (görseldeki hook'u kelimesi kelimesine tekrarlama),
  2–4 kısa emojili bilgi satırı, `👉 Takip et, yorumlara "ROTALINK" yaz, uygulama linkini DM'den gönderelim! 📩`,
  `📌 Kaydet, gezmeyi seven arkadaşını etiketle!`, son satırda TAM 5 kısa, tek kelimelik popüler hashtag
  (#keşfet daima dahil). DM'deki bilgiyi metinde verme.

## 5. Üret ve kontrol et
```bash
cd /home/claude/rotalink-telegram-bot
python scripts/claude_render.py <ID> gorsel /tmp/spec_r<ID>.json --preview   # önce önizleme
```
`media/r<ID>_preview.png`'yi Read ile aç; taşma, küçülmüş/okunmaz yazı, çakışma varsa spec'i kısaltıp tekrarla.
Sonra son hali:
```bash
python scripts/claude_render.py <ID> <gorsel|reels> /tmp/spec_r<ID>.json
```
Reels: aynı spec'ten çok sahneli hareketli video üretilir (hook → her kart ayrı sahne → vurgu → ROTALINK çağrısı, ~12-20 sn).
Reels'te kart `baslik` ≤22, `alt` ≤30 karakter olsun; her kart tam ekran okunur.
Araştırma başarısızsa: `python scripts/claude_render.py <ID> error "kısa açıklama"`.

## 6. Teslim
```bash
git add media/r<ID>.* outbox/r<ID>.json
git commit -m "claude: istek #<ID> taslağı"
git pull --rebase && git push
gh api -X POST repos/Serdarza/rotalink-telegram-bot/actions/workflows/poll.yml/dispatches -f ref=main
```
- `state/state.json`'a **dokunma** (bot yönetir). Secrets'a dokunma. Instagram'a paylaşma.
- Push çakışırsa pull --rebase ile tekrar dene (en fazla 3 kez).
- Bitirince kısa özet: hangi istek, ne üretildi, emin olunmayanlar.
