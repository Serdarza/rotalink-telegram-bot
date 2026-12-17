# Rotalink Telegram İçerik Botu

> **Şu anki mod:** Bot rakip sayfaları tarar ve en çok beğeni alanları Telegram'a atar. İçerik üretimi Claude
> sohbetinde (abonelikle) yapılır. `ANTHROPIC_API_KEY` eklenirse aşağıdaki Telegram'dan üretim özellikleri de açılır.

Telegram'dan yazdığın konuyu Rotalink stilinde 9:16 görsel veya 10 sn Reels olarak hazırlar, önizlemeyi atar,
**✅ Paylaş** deyince rotalink_tr'ye Instagram Graph API ile paylaşır. Her gün takip ettiğin sayfaların son 30 günde
en çok beğeni alan gönderilerini tarayıp fikir önerir. Tamamen GitHub Actions üzerinde, ücretsiz çalışır.

## Kullanım (Telegram menüsü)
| Buton | Ne yapar | Otomatik |
| --- | --- | --- |
| 🔎 En çok beğenilenler | Rakiplerin son 30 günde en çok beğeni alan gönderileri | Her sabah 08:37 |
| 🕐 Son 24 saat | Takip edilen sayfaların son 24 saatteki tüm gönderileri (yeniden eskiye, ✍️ butonlu) | — |
| (otomatik) Viral alarm | Normalinin 3 katı tutan rakip gönderisi | Saatlik (07-23) |
| 📈 Haftalık rapor | Rakiplerin en iyi gün/saat/format/kelimeleri, takipçi artışı | Her Pazartesi |
| 📊 Performansım | rotalink_tr gönderilerinin izlenme/erişim/kaydetme/paylaşım + en iyi saatler | Her sabah |
| 💰 Fiyat değişiklikleri | rotalink-data'da tarifesi değişen tesisler | Her sabah |
| ⏰ Özel günler | Tatil/bayram öncesi 30-14-5 gün kala içerik önerisi (`bot/takvim.json`) | Her sabah |
| 📋 ➕ ➖ | Takip listesi | — |

İçerik üretimi Claude sohbetinde yapılır; `ANTHROPIC_API_KEY` eklenirse Telegram'dan üretim de açılır.
Claude, hazırladığı görseli `media/qN.jpg` + `state/state.json` → `queue` kaydıyla doğrudan kuyruğa ekleyebilir.

## Kurulum (bir kerelik)

### 1. Telegram botu
1. Telegram'da **@BotFather** → `/newbot` → isim ver → verdiği **token**'ı al.
2. Repo → Settings → Secrets and variables → Actions → **New repository secret**: `TELEGRAM_BOT_TOKEN`.
3. Botuna herhangi bir mesaj yaz, Actions sekmesinden **"Telegram mesajlarını işle" → Run workflow** de.
   Bot sana **Chat ID**'ni yazar → bunu `TELEGRAM_CHAT_ID` secret'ı olarak ekle. (Bot yalnızca bu sohbeti dinler.)

### 2. Instagram Graph API
Şart: rotalink_tr **işletme hesabı** ve bir **Facebook Sayfası**na bağlı olmalı.
1. developers.facebook.com → **Uygulama oluştur** → tür: *Business* (Diğer).
2. Ürünlere **Instagram Graph API** (Facebook Girişi ile) ekle.
3. **Graph API Explorer**'da uygulamanı seç, şu izinlerle **User Token** al:
   `instagram_basic, instagram_content_publish, pages_show_list, pages_read_engagement, business_management`
4. Token'ı **Access Token Debugger**'da *Extend* ile 60 günlüğe çevir, sonra Explorer'da
   `me/accounts` sorgula → sayfanın `access_token`'ı **süresiz** sayfa token'ıdır → secret: `IG_ACCESS_TOKEN`.
5. Explorer'da `{sayfa-id}?fields=instagram_business_account` → çıkan id → secret: `IG_USER_ID`.

> Rakip tarama "Business Discovery" ile yapılır: **sadece işletme/içerik üretici hesaplar** okunabilir,
> beğenisini gizleyen gönderiler atlanır.

### 3. Yapay zekâ (içerik ve fikir üretimi)
console.anthropic.com → API Keys → secret: `ANTHROPIC_API_KEY`. (Kullanım başına ücretlidir; bir görsel
birkaç kuruş ile birkaç TL arası tutar — web araması kullanıldığında artar.)

### 4. İsteğe bağlı
Settings → Variables → `ROTALINK_APP_LINK` (varsayılan https://rotalink.tr).

## Tetikleme: Cloudflare Worker
GitHub'ın zamanlayıcısı güvenilir olmadığı için workflow'lar `cloudflare/worker.js` ile tetiklenir (Cron `* * * * *`):
Telegram'da bekleyen mesaj varsa `poll.yml` hemen, 10 dakikada bir `poll.yml`, her saat :17'de `hourly.yml`,
08:37'de `daily.yml`. Worker ayarları: `TG_TOKEN` (secret), `GH_TOKEN` (secret, fine-grained, bu repo, Actions: Read and write),
`REPO` = `Serdarza/rotalink-telegram-bot`.

## Nasıl çalışır
- `poll.yml` (~5 dk'da bir): yeni mesaj yoksa saniyeler içinde biter. Varsa kurulum yapıp işler.
- `scan.yml` (her gün 08:37): sayfaları tarar, fikirleri gönderir.
- Fiyatlar önce **Serdarza/rotalink-data** veritabanından, yoksa web aramasından alınır; görselde en fazla 1 fiyat olur.
- Üretim öncesi araştırma (`bot/research.py`): rakip gönderisinin görselleri (kaydırmalıların tüm kareleri) yapay
  zekâya okutulur; içerik **odak tesisler** üzerine kurulur (adı geçen tesis, yoksa aynı ilçedeki ve aynı ihtiyaca —
  termal, kayak… — uyan kamu tesisleri). Her odak tesisin tam tarifesi, dahil olanlar, kurallar, telefonları, resmi
  kaynak sayfası/PDF'i, yakındaki gezi yerleri ve Vikipedi özeti eklenir. Çıktı kontrol edilir: veride olmayan fiyat,
  görselde 1'den fazla fiyat, çocuk/ek yatak fiyatını manşet yapma ve "konforlu, huzur" gibi boş kartlar reddedilip
  düzelttirilir.
- Medya `media/` klasörüne yazılır (Instagram buradan okur), paylaşım/iptal sonrası silinir. Repo bu yüzden
  **public** olmalı; şifreler yalnızca GitHub Secrets'tadır.
- Müzik API ile eklenemez; Reels sessiz yüklenir, istersen paylaşımdan sonra uygulamadan müzik ekleyebilirsin.


## İçerik üretimi: Gemini (ücretsiz)
1. https://aistudio.google.com/apikey → **Create API key** → anahtarı kopyala.
2. GitHub → Settings → Secrets and variables → Actions → **New repository secret**: `GEMINI_API_KEY`.
3. Telegram'da kartın altındaki ✍️ **Rotalink için üret** ya da ✍️ **İçerik iste** → önizleme 1-3 dk'da gelir → ✅ Paylaş.
Model varsayılanı `gemini-flash-latest`; değiştirmek için Variables'a `GEMINI_MODEL` ekle. Reels = aynı görsel, 10 sn sabit video.
