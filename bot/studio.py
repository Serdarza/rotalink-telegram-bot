"""Claude stüdyosu: üretim istekleri kuyruğu ve Claude'un hazırladığı taslakların (outbox) önizlemesi.

Akış: Telegram'da ✍️ → state.json "requests" → saatlik Claude görevi araştırır/üretir →
outbox/r<ID>.json + media/ dosyası → bot önizlemeyi atar → ✅ Paylaş / ⭐ En iyi saatte / ❌ İptal.
"""
import json

from common import ROOT, now_tr, send, send_file

OUTBOX = ROOT / "outbox"


def ask_kind(st, mid):
    card = (st.get("cards") or {}).get(mid)
    if not card:
        return send("Bu kartın bilgisi bulunamadı (çok eski olabilir). 🔎 ile listeyi yenile.")
    send(f"✍️ @{card['sayfa']} gönderisinden Rotalink içeriği. Gönderi mi, Reels mi?",
         buttons=[[{"text": "🖼 Gönderi (kaydırmalı)", "callback_data": f"gc:{mid}"},
                   {"text": "🎬 Reels (10 sn)", "callback_data": f"gr:{mid}"}],
                  [{"text": "🖼 Tek görsel", "callback_data": f"gi:{mid}"}]])


SAYILAR = (3, 4, 5, 6, 8, 10)


def ask_count(st, mid):
    send("🖼 Gönderi kaç görsel olsun? (1. kapak, son görsel yorum/DM çağrısı, aradakiler birer bilgi)",
         buttons=[[{"text": f"{n} görsel", "callback_data": f"gn{n}:{mid}"} for n in SAYILAR[:3]],
                  [{"text": f"{n} görsel", "callback_data": f"gn{n}:{mid}"} for n in SAYILAR[3:]]])


def create(st, kind, mid=None, text=None, revise_of=None):
    rid = str(st.get("next_req", 1))
    st["next_req"] = int(rid) + 1
    req = {"id": rid, "kind": kind, "status": "bekliyor", "created": now_tr().isoformat()}
    if mid:
        req["card"] = (st.get("cards") or {}).get(mid)
    if text:
        req["text"] = text
    if revise_of:
        d = st["drafts"].get(revise_of, {})
        req["revise_of"] = revise_of
        req["previous_spec"] = d.get("spec")
        req["previous_request"] = d.get("request")
    st.setdefault("requests", []).append(req)
    st["requests"] = [r for r in st["requests"] if r["status"] == "bekliyor"] + \
                     [r for r in st["requests"] if r["status"] != "bekliyor"][-30:]
    what = "Düzeltme" if revise_of else ("Reels" if kind == "reels" else "Görsel")
    send(f"✅ {what} isteği #{rid} sıraya alındı.\n"
         "🤖 Claude saatte bir kontrol ediyor: araştırıp hazırlayınca önizleme buraya gelecek (en geç ~1 saat).")


def show(st):
    reqs = [r for r in st.get("requests", []) if r["status"] == "bekliyor"]
    if not reqs:
        return send("📥 Bekleyen üretim isteği yok.\nBir kartın altındaki ✍️ butonuna bas ya da ✍️ İçerik iste.")
    lines = ["📥 CLAUDE'UN SIRASINDAKİ İSTEKLER"]
    for r in reqs:
        src = (f"@{r['card']['sayfa']} gönderisi" if r.get("card") else
               f"Düzeltme (taslak #{r['revise_of']})" if r.get("revise_of") else (r.get("text") or "")[:60])
        lines.append(f"#{r['id']} · {'🎬' if r['kind'] == 'reels' else '🖼'} · {src}")
    rows = [[{"text": f"❌ #{r['id']} iptal", "callback_data": f"rq:{r['id']}"}] for r in reqs]
    send("\n".join(lines), buttons=rows)


def cancel(st, rid):
    for r in st.get("requests", []):
        if r["id"] == rid and r["status"] == "bekliyor":
            r["status"] = "iptal"
            return send(f"🗑 İstek #{rid} iptal edildi.")
    send(f"#{rid} zaten işlenmiş ya da yok.")


def pending_outbox():
    return sorted(OUTBOX.glob("r*.json")) if OUTBOX.exists() else []


def import_outbox(st):
    """Claude'un bıraktığı taslakları önizleme olarak gönderir."""
    for f in pending_outbox():
        try:
            out = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:
            print("outbox okunamadı", f, e)
            continue
        rid = str(out.get("request_id", ""))
        req = next((r for r in st.get("requests", []) if r["id"] == rid), None)
        if req and req["status"] == "iptal":
            (ROOT / out.get("file", "_yok_")).unlink(missing_ok=True)
            f.unlink()
            continue
        if out.get("error"):
            send(f"⚠️ İstek #{rid} hazırlanamadı: {out['error']}")
            if req:
                req["status"] = "hata"
            f.unlink()
            continue
        media = ROOT / out["file"]
        if not media.exists():
            print("medya henüz yok", media)
            continue
        did = str(st.get("next_draft", 1))
        st["next_draft"] = int(did) + 1
        kind = "reels" if out.get("kind") == "reels" else "gorsel"
        buttons = [[{"text": "✅ Şimdi paylaş", "callback_data": f"pub:{did}"},
                    {"text": "⭐ En iyi saatte", "callback_data": f"dbest:{did}"}],
                   [{"text": "❌ İptal", "callback_data": f"del:{did}"}]]
        msg = send_file(media, f"🆕 Taslak #{did} (istek #{rid})\n✏️ Düzeltmek için bu mesaja YANIT yaz.",
                        "video" if kind == "reels" else "photo", buttons)
        spec = out.get("spec") or {}
        send("📝 Gönderi metni:\n\n" + (spec.get("gonderi_metni") or ""))
        notes, src = spec.get("emin_olunmayan") or [], spec.get("kaynaklar") or []
        if notes or src:
            send("ℹ️ Emin olunmayan: " + ("; ".join(notes) or "yok") + "\n📚 Kaynaklar:\n" + "\n".join(src[:6]))
        st.setdefault("drafts", {})[did] = {"kind": kind, "request": out.get("request_text", ""), "spec": spec,
                                           "file": out["file"], "msg_id": (msg or {}).get("message_id"),
                                           "status": "taslak", "request_id": rid}
        if req:
            req["status"] = "hazir"
            if req.get("revise_of") and req["revise_of"] in st["drafts"]:
                st["drafts"][req["revise_of"]]["status"] = "yenilendi"
        f.unlink()
