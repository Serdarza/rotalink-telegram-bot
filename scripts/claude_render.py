"""Claude görevinin kullandığı yardımcı: spec JSON → media/r<ID>.jpg|mp4 + outbox/r<ID>.json

Kullanım:
  python scripts/claude_render.py <istek_id> <gorsel|reels> <spec.json> [--preview]
  --preview: sadece PNG üretir (media/r<ID>_preview.png), outbox yazmaz — kontrol için.
  Hata bildirmek için: python scripts/claude_render.py <istek_id> error "açıklama"
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "bot"))
from render import png_to_jpg, render_png  # noqa: E402
from reels import render_reels  # noqa: E402

rid, kind = sys.argv[1], sys.argv[2]
out_json = ROOT / "outbox" / f"r{rid}.json"
out_json.parent.mkdir(exist_ok=True)
if kind == "error":
    out_json.write_text(json.dumps({"request_id": rid, "error": sys.argv[3]}, ensure_ascii=False), encoding="utf-8")
    print("hata bildirildi", out_json)
    sys.exit(0)

spec = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
media = ROOT / "media"
media.mkdir(exist_ok=True)
if "--preview" in sys.argv:
    print(render_png(spec, media / f"r{rid}_preview.png"))
    sys.exit(0)
if kind == "reels":  # çok sahneli, hareketli yazılı Reels
    final = render_reels(spec, media / f"r{rid}.mp4")
else:
    png = render_png(spec, media / f"r{rid}.png")
    final = png_to_jpg(png, media / f"r{rid}.jpg")
    png.unlink()
(media / f"r{rid}_preview.png").unlink(missing_ok=True)
out_json.write_text(json.dumps({"request_id": rid, "kind": "reels" if kind == "reels" else "gorsel",
                                "file": final.relative_to(ROOT).as_posix(), "spec": spec,
                                "request_text": spec.get("_istek", "")}, ensure_ascii=False, indent=1),
                    encoding="utf-8")
print("hazır:", final, out_json)
