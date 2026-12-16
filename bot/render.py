"""Tasarım planından (spec) 1080x1920 Rotalink görseli ve 10 sn Reels üretir."""
import html
import subprocess
import sys
from pathlib import Path

CSS = """
*{margin:0;padding:0;box-sizing:border-box}
body{width:1080px;height:1920px;overflow:hidden;font-family:Poppins,sans-serif;position:relative;
background:linear-gradient(180deg,#1b2456 0%,#5a3b78 30%,#e0705a 55%,#f6a64a 68%,#141a3c 100%)}
.bg{position:absolute;left:0;top:0;width:1080px;height:1920px}
.band{position:absolute;left:50%;transform:translateX(-50%) rotate(-4deg);font-family:Montserrat;font-weight:900;
white-space:nowrap;text-align:center;padding:10px 40px;border-radius:14px;box-shadow:0 10px 0 #151a3a}
.red{background:linear-gradient(90deg,#ef2b2b,#c8101a);color:#fff}
.yel{background:linear-gradient(90deg,#ffe23b,#fbc400);color:#151a3a}
#b1{top:60px;font-size:60px}
#b2{top:168px;font-size:94px;line-height:1.02;padding:14px 50px}
#b3{font-size:54px}
.pill{position:absolute;left:50%;transform:translateX(-50%);background:#141a3c;color:#fff;font-family:Montserrat;
font-weight:900;font-size:34px;padding:12px 34px;border-radius:40px;border:3px solid #29d3d6;white-space:nowrap}
.list{position:absolute;left:40px;right:40px}
.card{height:104px;background:#fff;border-radius:22px;margin-bottom:12px;display:flex;align-items:center;
padding:0 26px 0 18px;box-shadow:0 6px 0 rgba(21,26,58,.55)}
.num{width:70px;height:70px;background:linear-gradient(135deg,#ef2b2b,#c8101a);color:#fff;font-family:Montserrat;
font-weight:900;font-size:40px;display:flex;align-items:center;justify-content:center;border-radius:14px;
transform:rotate(-6deg);box-shadow:4px 4px 0 #fbc400;margin-right:20px;flex:none}
.t{flex:1;min-width:0;overflow:hidden}
.t b{display:block;font-family:Montserrat;font-weight:900;font-size:40px;color:#151a3a;white-space:nowrap;line-height:1.1}
.t span{display:block;font-size:26px;font-weight:600;color:#3a4060;white-space:nowrap}
.v{font-family:Montserrat;font-weight:900;font-size:42px;color:#0e8c8c;white-space:nowrap;margin-left:12px}
.vurgu{position:absolute;left:50%;transform:translateX(-50%) rotate(-2deg);background:linear-gradient(90deg,#ffe23b,#fbc400);
color:#151a3a;font-family:Montserrat;font-weight:900;font-size:36px;padding:6px 30px;border-radius:16px;
box-shadow:0 8px 0 #151a3a;white-space:nowrap}
.steps{position:absolute;left:50%;transform:translateX(-50%);top:1262px;background:#141a3c;color:#fff;
font-family:Montserrat;font-weight:900;font-size:31px;padding:12px 30px;border-radius:40px;white-space:nowrap;border:3px solid #fff}
.steps i{font-style:normal;color:#ffe23b}
#cta{top:1336px;font-size:50px}
.input{position:absolute;left:110px;right:110px;top:1428px;height:80px;background:#fff;border-radius:41px;display:flex;
align-items:center;padding:0 16px 0 24px;box-shadow:0 6px 0 #151a3a}
.input .w{flex:1;font-family:Montserrat;font-weight:900;font-size:42px;color:#151a3a;margin-left:16px}
.input .w:after{content:"|";color:#29d3d6;font-weight:400;margin-left:4px}
.send{width:58px;height:58px;border-radius:50%;background:#1fb0ac;display:flex;align-items:center;justify-content:center}
.dm{position:absolute;left:70px;right:70px;top:1522px;background:linear-gradient(135deg,#1fb0ac,#0e8c8c);border:5px solid #fff;
border-radius:30px;box-shadow:0 10px 0 #151a3a;transform:rotate(-2deg);color:#fff;font-family:Montserrat;font-weight:900;
font-size:42px;line-height:1.15;text-align:center;padding:20px 10px;white-space:nowrap}
.foot{position:absolute;left:0;right:0;bottom:0;height:190px;background:#0f1535;display:flex;flex-direction:column;
align-items:center;justify-content:center}
.foot .n{font-family:Montserrat;font-weight:900;font-size:72px;color:#fff}
.foot .n em{font-style:normal;color:#29d3d6}
.foot .p{margin-top:6px;background:#ffe23b;color:#151a3a;font-family:Montserrat;font-weight:900;font-size:26px;
padding:6px 26px;border-radius:30px}
"""

BG = """<svg class="bg" viewBox="0 0 1080 1920"><circle cx="800" cy="1000" r="150" fill="#ffd36b" opacity=".55"/>
<g fill="#2a2350" opacity=".55"><rect x="0" y="1050" width="120" height="250"/><rect x="130" y="980" width="90" height="320"/>
<rect x="900" y="1000" width="80" height="300"/><rect x="990" y="1060" width="90" height="240"/>
<path d="M400 1100 Q540 930 680 1100 Z"/><rect x="390" y="1095" width="300" height="200"/>
<rect x="250" y="900" width="60" height="400"/><rect x="770" y="940" width="70" height="360"/></g>
<g fill="#fff" opacity=".7"><circle cx="120" cy="560" r="3"/><circle cx="960" cy="420" r="2.5"/><circle cx="210" cy="380" r="2"/></g></svg>"""

# Taşan yazıyı sığana kadar küçültür (satır kırmaz).
FIT_JS = """
function fit(el,maxW,min){let s=parseFloat(getComputedStyle(el).fontSize);
 while(el.scrollWidth>maxW&&s>min){s-=1;el.style.fontSize=s+'px';}}
document.querySelectorAll('.band,.pill,.vurgu,.steps,.dm').forEach(e=>fit(e,1040,20));
document.querySelectorAll('.t').forEach(t=>{t.querySelectorAll('b,span').forEach(e=>{
 let s=parseFloat(getComputedStyle(e).fontSize);while(e.scrollWidth>t.clientWidth&&s>18){s-=1;e.style.fontSize=s+'px';}});});
"""


def esc(x):
    return html.escape(str(x or ""))


def build_html(spec):
    hook = [h for h in (spec.get("hook") or [])[:2] if h]
    cards = (spec.get("kartlar") or [])[:5]
    n = len(cards)
    b3_top = 168 + 28 + 96 * max(len(hook), 1) + 17
    pill_top = b3_top + 113
    list_top = pill_top + 82
    gap = 116 if n >= 5 else 128
    list_end = list_top + n * gap
    vurgu = spec.get("vurgu") or ""
    card_html = ""
    for i, c in enumerate(cards, 1):
        v = f'<div class="v">{esc(c.get("deger"))}</div>' if c.get("deger") else ""
        card_html += (f'<div class="card" style="height:{gap-12}px"><div class="num">{i}</div><div class="t">'
                      f'<b>{esc(c.get("baslik"))}</b><span>{esc(c.get("alt"))}</span></div>{v}</div>')
    dm = spec.get("dm_kutusu") or ["📲 TÜM FİYATLAR İÇİN", "UYGULAMA LİNKİ DM'DE!"]
    return f"""<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8"><style>{CSS}</style></head><body>{BG}
<div class="band red" id="b1">{esc(spec.get("ust"))}</div>
<div class="band yel" id="b2">{"<br>".join(esc(h) for h in hook)}</div>
<div class="band red" id="b3" style="top:{b3_top}px">{esc(spec.get("alt"))}</div>
<div class="pill" style="top:{pill_top}px">{esc(spec.get("hap") or "📌 BİLMENİZ GEREKENLER")}</div>
<div class="list" style="top:{list_top}px">{card_html}</div>
{f'<div class="vurgu" style="top:{min(list_end + 4, 1192)}px">{esc(vurgu)}</div>' if vurgu else ""}
<div class="steps">① <i>TAKİP ET</i> ➜ ② YORUM YAP ➜ ③ DM'DEN GELSİN</div>
<div class="band yel" id="cta">💬 YORUMLARA "ROTALINK" YAZ!</div>
<div class="input"><svg width="52" height="52" viewBox="0 0 24 24"><path fill="#29d3d6" d="M4 3h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-5 4v-4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/></svg>
<div class="w">ROTALINK</div><div class="send"><svg width="30" height="30" viewBox="0 0 24 24"><path fill="#fff" d="M2 21l21-9L2 3v7l15 2-15 2z"/></svg></div></div>
<div class="dm">{"<br>".join(esc(d) for d in dm[:2])}</div>
<div class="foot"><div class="n">Rota<em>link</em></div><div class="p">KAMU MİSAFİRHANELERİ VE ÜCRETLERİ</div></div>
<script>{FIT_JS}</script></body></html>"""


def render_png(spec, out_png):
    from playwright.sync_api import sync_playwright
    out_png = Path(out_png)
    html_path = out_png.with_suffix(".html")
    html_path.write_text(build_html(spec), encoding="utf-8")
    with sync_playwright() as p:
        import os
        exe = os.environ.get("CHROME_PATH") or ("/usr/bin/google-chrome" if Path("/usr/bin/google-chrome").exists() else None)
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        pg = b.new_page(viewport={"width": 1080, "height": 1920})
        pg.goto(html_path.resolve().as_uri())
        pg.wait_for_timeout(700)
        pg.screenshot(path=str(out_png))
        b.close()
    html_path.unlink()
    return out_png


def png_to_jpg(png, jpg):
    from PIL import Image
    Image.open(png).convert("RGB").save(jpg, "JPEG", quality=92)
    return jpg


def png_to_reels(png, mp4, seconds=10):
    """Görselden hafif yakınlaşan 10 sn dikey video (sessiz ses kanalıyla, Instagram uyumlu)."""
    frames = seconds * 30
    vf = (f"scale=2160:3840,zoompan=z='1+0.06*on/{frames}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
          f":d={frames}:s=1080x1920:fps=30,format=yuv420p")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", str(png),
                    "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", str(seconds), "-vf", vf,
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "128k",
                    "-movflags", "+faststart", "-shortest", str(mp4)], check=True)
    return mp4


if __name__ == "__main__":  # yerel deneme: python render.py spec.json out.png
    import json
    render_png(json.load(open(sys.argv[1], encoding="utf-8")), sys.argv[2])
