# Rotalink Telegram İçerik Botu

> **Şu anki mod:** Bot rakip sayfaları tarar ve en çok beğeni alanları Telegram'a atar. İçerik üretimi Claude
> sohbetinde (abonelikle) yapılır. `ANTHROPIC_API_KEY` eklenirse aşağıdaki Telegram'dan üretim özellikleri de açılır.

Telegram'dan yazdığın konuyu Rotalink stilinde 9:16 görsel veya 10 sn Reels olarak hazırlar, önizlemeyi atar,
**✅ Paylaş** deyince rotalink_tr'ye Instagram Graph API ile paylaşır. Her gün takip ettiğin sayfaların son 30 günde
en çok beğeni alan gönderilerini tarayıp fikir önerir. Tamamen GitHub Actions üzerinde, ücretsiz çalışır.

## Kullanım (Telegram)
| Yaz | Ne olur |
| --- | --- |
| `Ankara'da sivilin kalabileceği bir tesis` | Görsel hazırlar |
| `reels İzmir'de denize yakın öğretmenevi` | 10 sn Reels hazırlar |
| `3` / `3 reels` | Son fikir listesindeki 3. fikri üretir |
| Önizlemeye **yanıt** olarak `Anıtkabir'i çıkar` | O taslağı düzeltir |
| `/oneri` | Sayfaları hemen tarar |
| `/sayfalar`, `/ekle kullaniciadi`, `/sil kullaniciadi` | Takip listesi |

⏱ GitHub zamanlanmış işleri en sık 5 dakikada bir çalıştırır ve çoğu zaman gecikir: cevap **5–15 dk** sürebilir.
Yorum anahtar kelimesi her görselde **ROTALINK**; DM'de sadece uygulama linki gider.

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

## Nasıl çalışır
- `poll.yml` (~5 dk'da bir): yeni mesaj yoksa saniyeler içinde biter. Varsa kurulum yapıp işler.
- `scan.yml` (her gün 08:37): sayfaları tarar, fikirleri gönderir.
- Fiyatlar önce **Serdarza/rotalink-data** veritabanından, yoksa web aramasından alınır; görselde en fazla 1 fiyat olur.
- Medya `media/` klasörüne yazılır (Instagram buradan okur), paylaşım/iptal sonrası silinir. Repo bu yüzden
  **public** olmalı; şifreler yalnızca GitHub Secrets'tadır.
- Müzik API ile eklenemez; Reels sessiz yüklenir, istersen paylaşımdan sonra uygulamadan müzik ekleyebilirsin.
