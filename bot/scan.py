"""Takip edilen sayfaları tarar, son 30 günün en çok beğeni alanlarından fikir önerir."""
import datetime as dt

from ai import ideas_from_posts
from cards import comment_keyword, is_ad, send_card
from common import ANTHROPIC_KEY, discover, fmt_n, load_state, save_state, send


def scan(st, n=10):
    pages = st.get("pages") or []
    if not pages:
        send("📭 Takip listesi boş. Sayfa eklemek için: /ekle kullaniciadi")
        return
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=30)
    top, errors = [], []
    for u in pages:
        try:
            followers, media = discover(u)
        except Exception as e:
            errors.append(f"@{u}: {e}")
            print("HATA", u, e)
            continue
        print("OK", u, "gönderi:", len(media), "takipçi:", followers)
        recent = []
        for m in media:
            ts = dt.datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
            if ts >= since and m.get("like_count") is not None:
                recent.append(m)
        recent.sort(key=lambda m: m["like_count"], reverse=True)
        for m in recent[:5]:
            top.append({**m, "sayfa": u, "takipci": followers, "begeni": m["like_count"],
                        "yorum": m.get("comments_count"), "tur": m.get("media_product_type") or m.get("media_type"),
                        "aciklama": (m.get("caption") or "")[:400], "link": m["permalink"]})
    top.sort(key=lambda x: x["begeni"], reverse=True)
    top = top[:12]
    if not top:
        send("⚠️ Son 30 günde beğeni sayısı okunabilen gönderi bulunamadı.\n" + "\n".join(errors))
        return

    shown = top[:n]
    ads = sum(1 for p in shown if is_ad(p.get("caption")))
    kws = sorted({k for p in shown if (k := comment_keyword(p.get("caption")))})
    summary = [f"🔥 RAKİPLERİN SON 30 GÜNDE EN ÇOK BEĞENİLEN {len(shown)} GÖNDERİSİ",
               f"🏷 Reklamlı (ücretli iş birliği): {ads} / {len(shown)}"]
    if kws:
        summary.append("🔑 Kullandıkları yorum kelimeleri: " + ", ".join(kws))
    summary.append("\n👇 Her kartta kapak, tam açıklama ve link var. Beğendiğini Claude'a İLET, özgün Rotalink halini hazırlasın.")
    send("\n".join(summary))
    for i, p in enumerate(shown, 1):
        send_card(p, rank=i)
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
