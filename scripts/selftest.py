"""Tüm butonları gerçek Instagram/Gemini verisiyle dener; Telegram'a hiçbir şey göndermez, durumu kaydetmez.

Kullanım (GitHub Actions, selftest.yml): python scripts/selftest.py [--uret]
--uret: bir rakip kartından gerçek içerik üretimi de dener (Gemini + çizim).
"""
import copy
import json
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "bot"))

import common  # noqa: E402

OUT = []


def fake_send(text="", *a, **k):
    OUT.append(("send", str(text)[:160], bool(k.get("buttons"))))
    return {"message_id": 1}


def fake_tg(method, data=None, files=None, timeout=60):
    OUT.append((method, str((data or {}).get("text", (data or {}).get("caption", "")))[:160], "reply_markup" in (data or {})))
    return {"message_id": 1} if method != "getUpdates" else []


def fake_file(path, caption, kind="photo", buttons=None):  # noqa: E302
    OUT.append(("file:" + kind, f"{Path(path).name} {Path(path).stat().st_size // 1024} KB", bool(buttons)))
    return {"message_id": 1}


import analysis, cards, extras, insights, poll, queue_pub, scan, studio, wa_link  # noqa: E402,E401
import ai  # noqa: E402

for _n in ("make_spec", "make_carousel_spec"):
    def _wrap(f):
        def g(*a, **k):
            spec = f(*a, **k)
            print("ÜRETİLEN SPEC:", json.dumps({k2: spec.get(k2) for k2 in ("ust", "hook", "alt", "kartlar", "slaytlar")},
                                               ensure_ascii=False))
            return spec
        return g
    setattr(poll, _n, _wrap(getattr(ai, _n)))

for m in (common, analysis, cards, extras, insights, poll, queue_pub, scan, studio, wa_link):
    for name, fn in (("send", fake_send), ("tg", fake_tg), ("send_file", fake_file)):
        if hasattr(m, name):
            setattr(m, name, fn)
for m in (common, poll, scan, insights, analysis):
    if hasattr(m, "save_state"):
        m.save_state = lambda st: None
poll.checkpoint = lambda msg: None

st0 = common.load_state()
results = []


def run(label, fn):
    OUT.clear()
    st = copy.deepcopy(st0)
    try:
        fn(st)
        ok = not any("⚠️" in o[1] and "hata" in o[1].lower() for o in OUT)
        results.append((label, "✅" if ok else "⚠️", OUT[:]))
    except Exception as e:
        traceback.print_exc()
        results.append((label, "❌ " + str(e)[:200], OUT[:]))
    return st


B = poll.B
for key in ["oneri", "son24", "perf", "rapor", "firsat", "iste", "fiyat", "takvim", "liste", "ekle", "sil"]:
    run(B[key], lambda st, k=key: poll.handle_text(st, B[k], None))
run("/start (menü)", lambda st: poll.handle_text(st, "/start", None))

card_id = next(iter((st0.get("cards") or {})), None)
if card_id:
    run("✍️ Rotalink için üret (kart)", lambda st: poll.handle_callback(st, {"id": "x", "data": f"gen:{card_id}"}))
    if "--uret" in sys.argv:
        for data in [d for d in sys.argv if d.startswith("--cb=")]:
            cb = data[5:].replace("ID", card_id)
            run(f"callback {cb}", lambda st, c=cb: poll.handle_callback(st, {"id": "x", "data": c}))

for arg in [a for a in sys.argv if a.startswith("--text=")]:
    txt = arg[7:]
    run(f"metin: {txt[:50]}", lambda st, x=txt: poll.handle_text(st, x, None))

if "--mail-diag" in sys.argv:  # yalnız giriş dener, mail göndermez
    import mailer
    print("MAIL DIAG şifre biçimi:", mailer.pass_info(), "| kullanıcı:", mailer.USER)
    try:
        s = mailer._smtp()
        print("MAIL DIAG: Gmail girişi BAŞARILI")
        s.quit()
    except Exception as e:
        print("MAIL DIAG HATA:", e)

print("\n================ SONUÇ ================")
for label, status, out in results:
    print(f"{status}  {label}")
    for o in out[:6]:
        print("      ·", o[0], "|", o[1].replace("\n", " ")[:120], "| butonlu" if o[2] else "")
bad = [r for r in results if not r[1].startswith("✅")]
print(f"\n{len(results) - len(bad)}/{len(results)} buton sorunsuz.")
sys.exit(1 if any(r[1].startswith("❌") for r in results) else 0)
