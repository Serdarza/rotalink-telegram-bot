"""Tasarım planından (spec) Rotalink görseli üretir.

Boyutlar (Instagram): Reels 1080x1920 (9:16) · gönderi/tek görsel 1080x1350 (4:5).
"""

SIZES = {"reels": (1080, 1920), "post": (1080, 1350)}

import html
import subprocess
import sys
from pathlib import Path

FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"

# Instagram Reels arayüzü alttaki ~330px'i kapatır: içerik y≤1590'da biter, altta sadece marka durur.
# Renkler: açık limon sarısı (dikkat çeker), canlı kırmızı, lacivert, turkuaz
CSS = """
@font-face{font-family:RL;src:url('{mont}') format('truetype');font-weight:100 900}
@font-face{font-family:RP;src:url('{pop6}') format('truetype');font-weight:600}
@font-face{font-family:RP;src:url('{pop7}') format('truetype');font-weight:700}
*{margin:0;padding:0;box-sizing:border-box}
:root{--k:1;--hk:1;--sari1:#fffb8a;--sari2:#ffe81a;--lac:#121842;--kir1:#ff3b3b;--kir2:#d1121c;--tur:#22d3d6}
body{width:1080px;height:1920px;overflow:hidden;font-family:RP,Poppins,sans-serif;position:relative;
background:linear-gradient(180deg,#1b2456 0%,#4b3478 26%,#c9605d 52%,#f0a04a 66%,#141a3c 100%)}
.bg{position:absolute;left:0;top:0;width:1080px;height:1920px}
.page{position:absolute;left:0;right:0;top:0;bottom:330px;display:flex;flex-direction:column;align-items:center;
 padding:40px 36px 22px}
.band{font-family:RL;font-weight:900;white-space:nowrap;text-align:center;border-radius:18px;line-height:1.02;
 transform:rotate(-3deg);max-width:1010px}
.red{background:linear-gradient(90deg,var(--kir1),var(--kir2));color:#fff;box-shadow:0 9px 0 var(--lac)}
.yel{background:linear-gradient(95deg,var(--sari1),var(--sari2));color:var(--lac);
 box-shadow:0 10px 0 var(--lac),0 0 46px rgba(255,245,120,.55)}
#b1{font-size:58px;padding:12px 38px;position:relative;z-index:2}
#b2{font-size:calc(112px*var(--hk));padding:22px 52px 18px;margin-top:-6px}
#b3{font-size:60px;padding:12px 40px;margin-top:-4px;position:relative;z-index:2}
.pill{margin-top:28px;background:var(--lac);color:#fff;font-family:RL;font-weight:800;font-size:38px;
 padding:12px 38px;border-radius:50px;border:4px solid var(--tur);white-space:nowrap;max-width:1000px}
.list{width:100%;flex:1;display:flex;flex-direction:column;justify-content:safe center;gap:14px;margin-top:20px;min-height:0}
.card{flex:1 1 auto;max-height:190px;min-height:calc(100px*var(--k));background:#fff;border-radius:26px;display:flex;align-items:center;
 padding:0 30px 0 22px;box-shadow:0 7px 0 rgba(18,24,66,.6)}
.num{width:calc(88px*var(--k));height:calc(88px*var(--k));background:linear-gradient(135deg,var(--kir1),var(--kir2));color:#fff;font-family:RL;
 font-weight:900;font-size:calc(52px*var(--k));display:flex;align-items:center;justify-content:center;border-radius:18px;
 transform:rotate(-6deg);box-shadow:5px 5px 0 var(--sari2);margin-right:24px;flex:none}
.t{flex:1;min-width:0}
.t b{display:block;font-family:RL;font-weight:900;font-size:calc(50px*var(--k));color:var(--lac);white-space:nowrap;line-height:1.08}
.t span{display:block;margin-top:4px;font-size:calc(34px*var(--k));font-weight:600;color:#394066;white-space:nowrap;line-height:1.2}
.v{flex:none;margin-left:16px;background:linear-gradient(95deg,var(--sari1),var(--sari2));color:var(--lac);
 font-family:RL;font-weight:900;font-size:calc(50px*var(--k));padding:6px 20px;border-radius:16px;white-space:nowrap;
 box-shadow:0 5px 0 var(--lac)}
.vurgu{margin-top:22px;background:linear-gradient(95deg,var(--sari1),var(--sari2));color:var(--lac);font-family:RL;
 font-weight:900;font-size:44px;padding:12px 34px;border-radius:18px;white-space:nowrap;transform:rotate(-2deg);
 box-shadow:0 8px 0 var(--lac),0 0 36px rgba(255,245,120,.5);max-width:1010px}
.bottom{width:100%;display:flex;flex-direction:column;align-items:center;gap:22px;margin-top:28px}
#cta{font-size:58px;padding:16px 40px}
.input{width:860px;height:104px;background:#fff;border-radius:52px;display:flex;align-items:center;
 padding:0 18px 0 30px;box-shadow:0 7px 0 var(--lac)}
.input .w{flex:1;font-family:RL;font-weight:900;font-size:56px;color:var(--lac);margin-left:18px}
.input .w:after{content:"|";color:var(--tur);font-weight:400;margin-left:6px}
.send{width:74px;height:74px;border-radius:50%;background:#1fb0ac;display:flex;align-items:center;justify-content:center}
.dm{width:960px;background:linear-gradient(135deg,#1fb0ac,#0e8c8c);border:6px solid #fff;border-radius:34px;
 box-shadow:0 10px 0 var(--lac);transform:rotate(-1.5deg);color:#fff;font-family:RL;font-weight:900;font-size:50px;
 line-height:1.18;text-align:center;padding:22px 16px;white-space:nowrap}
.dm em{font-style:normal;color:var(--sari1)}
.foot{position:absolute;left:0;right:0;bottom:0;height:330px;background:linear-gradient(180deg,rgba(15,21,53,0) 0%,#0f1535 26%);
 display:flex;flex-direction:column;align-items:center;justify-content:flex-start;padding-top:96px}
.foot .n{font-family:RL;font-weight:900;font-size:74px;color:#fff;line-height:1}
.foot .n em{font-style:normal;color:var(--tur)}
.foot .p{margin-top:10px;background:var(--sari1);color:var(--lac);font-family:RL;font-weight:800;font-size:27px;
 padding:5px 26px;border-radius:30px}
"""

BG = """<svg class="bg" viewBox="0 0 1080 1920" preserveAspectRatio="xMidYMax slice"><circle cx="820" cy="1010" r="160" fill="#ffd36b" opacity=".45"/>
<g fill="#2a2350" opacity=".5"><rect x="0" y="1060" width="120" height="700"/><rect x="130" y="990" width="90" height="770"/>
<rect x="900" y="1010" width="80" height="750"/><rect x="990" y="1070" width="90" height="690"/>
<path d="M400 1110 Q540 940 680 1110 Z"/><rect x="390" y="1105" width="300" height="655"/>
<rect x="250" y="910" width="60" height="850"/><rect x="770" y="950" width="70" height="810"/></g>
<g fill="#fff" opacity=".7"><circle cx="120" cy="560" r="3"/><circle cx="960" cy="420" r="2.5"/><circle cx="210" cy="380" r="2"/></g></svg>"""

# Taşan yazıyı sığana kadar küçültür (satır kırmaz); kartlar sayfaya sığmazsa yazıları küçültür.
FIT_JS = """
document.fonts.ready.then(()=>{
const R=document.documentElement.style, page=document.querySelector('.page');
const L=document.querySelector('.list');
const G=parseFloat(getComputedStyle(L).rowGap)||0;
const need=()=>[...L.children].reduce((a,c)=>a+c.getBoundingClientRect().height,0)+G*Math.max(L.children.length-1,0);
const over=()=>page.scrollHeight>page.clientHeight+2||need()>L.clientHeight+3;
// 1) Yükseklik: kartları (sonra hook'u) sayfaya sığana kadar orantılı küçült
let k=1, hk=1;
while(over()&&hk>0.84){hk-=0.03;R.setProperty('--hk',hk);}
while(over()&&k>0.62){k-=0.03;R.setProperty('--k',k);}
while(over()&&hk>0.7){hk-=0.03;R.setProperty('--hk',hk);}
// 2) Genişlik: taşan tek satırlık yazıları sığana kadar küçült (satır kırmaz)
function fit(el,maxW,min){let s=parseFloat(getComputedStyle(el).fontSize);
 while(el.scrollWidth>maxW&&s>min){s-=1;el.style.fontSize=s+'px';}}
document.querySelectorAll('.band,.pill,.vurgu,.dm').forEach(e=>fit(e,1000,22));
document.querySelectorAll('.t').forEach(t=>{t.querySelectorAll('b,span').forEach(e=>{
 let s=parseFloat(getComputedStyle(e).fontSize);while(e.scrollWidth>t.clientWidth&&s>20){s-=1;e.style.fontSize=s+'px';}});});
document.body.dataset.ok=1;});
"""


def esc(x):
    return html.escape(str(x or ""))


# Gönderi (4:5): Instagram alt arayüzü yok → alt boşluk küçük, yorum kutusu yok, yazılar biraz daha sıkı
POST_CSS = """
body{height:1350px}.bg{height:1350px}
.page{bottom:118px;padding-top:30px}
.foot{height:118px;padding-top:14px;background:linear-gradient(180deg,rgba(15,21,53,0) 0%,#0f1535 40%)}
.foot .n{font-size:58px}
#b2{font-size:calc(96px*var(--hk))}
.input{display:none}
.bottom{gap:16px;margin-top:18px}
.pill{margin-top:20px}
.list{margin-top:14px;gap:12px}
"""


def build_html(spec, size="reels"):
    hook = [h for h in (spec.get("hook") or [])[:2] if h]
    cards = (spec.get("kartlar") or [])[:5]
    vurgu = spec.get("vurgu") or ""
    card_html = ""
    for i, c in enumerate(cards, 1):
        v = f'<div class="v">{esc(c.get("deger"))}</div>' if c.get("deger") else ""
        card_html += (f'<div class="card"><div class="num">{i}</div><div class="t">'
                      f'<b>{esc(c.get("baslik"))}</b><span>{esc(c.get("alt"))}</span></div>{v}</div>')
    dm = (spec.get("dm_kutusu") or ["📲 TÜM FİYATLAR İÇİN", "UYGULAMA LİNKİ DM'DE!"])[:2]
    dm_html = esc(dm[0]) + ("<br><em>" + esc(dm[1]) + "</em>" if len(dm) > 1 else "")
    css = (CSS.replace("{mont}", (FONTS / "Montserrat.ttf").as_uri())
           .replace("{pop6}", (FONTS / "Poppins-SemiBold.ttf").as_uri())
           .replace("{pop7}", (FONTS / "Poppins-Bold.ttf").as_uri()))
    return f"""<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8"><style>{css}{POST_CSS if size == "post" else ""}</style></head><body>{BG}
<div class="page">
 <div class="band red" id="b1">{esc(spec.get("ust"))}</div>
 <div class="band yel" id="b2">{"<br>".join(esc(h) for h in hook)}</div>
 {f'<div class="band red" id="b3">{esc(spec.get("alt"))}</div>' if spec.get("alt") else ""}
 <div class="pill">{esc(spec.get("hap") or "📌 BİLMENİZ GEREKENLER")}</div>
 <div class="list">{card_html}</div>
 {f'<div class="vurgu">{esc(vurgu)}</div>' if vurgu else ""}
 <div class="bottom">
  <div class="band yel" id="cta">💬 YORUMLARA "ROTALINK" YAZ!</div>
  <div class="input"><svg width="64" height="64" viewBox="0 0 24 24"><path fill="#22d3d6" d="M4 3h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-5 4v-4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/></svg>
   <div class="w">ROTALINK</div><div class="send"><svg width="40" height="40" viewBox="0 0 24 24"><path fill="#fff" d="M2 21l21-9L2 3v7l15 2-15 2z"/></svg></div></div>
  <div class="dm">{dm_html}</div>
 </div>
</div>
<div class="foot"><div class="n">Rota<em>link</em></div><div class="p">KAMU MİSAFİRHANELERİ VE ÜCRETLERİ</div></div>
<script>{FIT_JS}</script></body></html>"""


def render_png(spec, out_png, size="reels"):
    w, h = SIZES[size]
    from playwright.sync_api import sync_playwright
    out_png = Path(out_png)
    html_path = out_png.with_suffix(".html")
    html_path.write_text(build_html(spec, size), encoding="utf-8")
    with sync_playwright() as p:
        import os
        exe = os.environ.get("CHROME_PATH") or ("/usr/bin/google-chrome" if Path("/usr/bin/google-chrome").exists() else None)
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        pg = b.new_page(viewport={"width": w, "height": h})
        pg.goto(html_path.resolve().as_uri())
        pg.wait_for_timeout(300)
        pg.wait_for_function("document.body.dataset.ok=='1'", timeout=15000)
        pg.wait_for_timeout(150)
        pg.screenshot(path=str(out_png))
        b.close()
    html_path.unlink()
    return out_png


def png_to_jpg(png, jpg):
    from PIL import Image
    Image.open(png).convert("RGB").save(jpg, "JPEG", quality=92)
    return jpg


def png_to_reels(png, mp4, seconds=10):
    """Sabit görselden 10 sn dikey Reels (hareket yok; sessiz ses kanalıyla, Instagram uyumlu)."""
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", "30", "-i", str(png),
                    "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", str(seconds),
                    "-vf", "scale=1080:1920,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
                    "-tune", "stillimage", "-crf", "18", "-r", "30", "-c:a", "aac", "-b:a", "128k",
                    "-movflags", "+faststart", "-shortest", str(mp4)], check=True)
    return mp4


if __name__ == "__main__":  # yerel deneme: python render.py spec.json out.png
    import json
    render_png(json.load(open(sys.argv[1], encoding="utf-8")), sys.argv[2])
