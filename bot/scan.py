"""Takip edilen sayfaları tarar, son 30 günün en çok beğeni alanlarından fikir önerir."""
import datetime as dt

import analysis

from ai import ideas_from_posts
from cards import comment_keyword, is_ad, send_card
from common import ANTHROPIC_KEY, discover, fmt_n, load_state, parse_ts, save_state, send


def scan(st, n=10):
    pages = st.get("pages") or []
    if not pages:
        send("📭 Takip listesi boş. Sayfa eklemek için: /ekle kullaniciadi")
        return
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=30)
    top, errors, comp = [], [], {}
    for u in pages:
        try:
            followers, media = discover(u)
        except Exception as e:
            errors.append(f"@{u}: {e}")
            print("HATA", u, e)
            continue
        print("OK", u, "gönderi:", len(media), "takipçi:", followers)
        comp[u] = {"followers": followers, "media": media}
    analysis.record(st, comp)
    for u, d in comp.items():
        recent = [m for m in analysis.enrich(st, u, d) if parse_ts(m["timestamp"]) >= since]
        # Sıralama: o sayfanın normaline göre kaç kat tuttuğu (büyük sayfa her zaman öne geçmesin)
        recent.sort(key=lambda m: m["kat"], reverse=True)
        for m in recent[:6]:
            top.append({**m, "begeni": m["like_count"], "yorum": m.get("comments_count"),
                        "tur": m.get("media_product_type") or m.get("media_type"),
                        "aciklama": (m.get("caption") or "")[:400], "link": m["permalink"]})
    top.sort(key=lambda x: x["kat"], reverse=True)
    top = top[:12]
    if not top:
        send("⚠️ Son 30 günde beğeni sayısı okunabilen gönderi bulunamadı.\n" + "\n".join(errors))
        return

    shown = top[:n]
    ads = sum(1 for p in shown if is_ad(p.get("caption")))
    kws = sorted({k for p in shown if (k := comment_keyword(p.get("caption")))})
    summary = [f"🔥 RAKİPLERDE SON 30 GÜNDE EN ÇOK TUTAN {len(shown)} GÖNDERİ",
               "📐 Sıralama: sayfanın normal beğenisinin kaç katı aldığı (×)",
               f"🏷 Reklamlı (ücretli iş birliği): {ads} / {len(shown)}"]
    if kws:
        summary.append("🔑 Kullandıkları yorum kelimeleri: " + ", ".join(kws))
    summary.append("\n👇 Her kartta tam açıklama ve link var. Beğendiğinin altındaki ✍️ Rotalink için üret'e bas.")
    send("\n".join(summary))
    for i, p in enumerate(shown, 1):
        send_card(p, rank=i, st=st)
    if not ANTHROPIC_KEY:
        if errors:
            send("⚠️ Okunamayan sayfalar (kişisel hesap veya kullanıcı adı hatalı olabilir):\n" + "\n".join(errors))
        return
    ideas = ideas_from_posts(top)
    st["ideas"] = ideas

    lines = ["💡 Rotalink için fikirler:"]
    for i, idea in enumerate(ideas, 1):
        lines.append(f"\n{i}) {idea['baslik']} [{idea.get('tur', 'gorsel')}]\n   ↳ {idea.get('neden', '')}")
    lines.append("\nÜretmek için numarayı yaz: ör. «3» veya «3 reels». Kendi fikrin için direkt yaz.")
    send("\n".join(lines))
    if errors:
        send("⚠️ Okunamayan sayfalar (kişisel hesap veya kullanıcı adı hatalı olabilir):\n" + "\n".join(errors))


if __name__ == "__main__":
    state = load_state()
    scan(state)
    save_state(state)
