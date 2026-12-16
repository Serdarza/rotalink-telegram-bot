"""Kaydırmalı (carousel) Instagram gönderisi: 1080x1350 (4:5) slaytlar.

Slayt 1: kapak (bağlam + büyük hook + fiyat/karşıtlık + "KAYDIR")
Slayt 2..N-1: her biri TEK bilgi (numara, emoji, başlık, açıklama, değer)
Slayt N: kapanış (YORUMLARA "ROTALINK" YAZ + DM kutusu + Rotalink)
"""
import html
import os
from pathlib import Path

FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"
W, H = 1080, 1350

CSS = """
@font-face{font-family:RL;src:url('{mont}') format('truetype');font-weight:100 900}
@font-face{font-family:RP;src:url('{pop6}') format('truetype');font-weight:600}
@font-face{font-family:RP;src:url('{pop7}') format('truetype');font-weight:700}
*{margin:0;padding:0;box-sizing:border-box}
:root{--k:1;--sari1:#fffb8a;--sari2:#ffe81a;--lac:#121842;--kir1:#ff3b3b;--kir2:#d1121c;--tur:#22d3d6}
body{width:1080px;height:1350px;overflow:hidden;font-family:RP,sans-serif;position:relative;
 background:linear-gradient(165deg,#1b2456 0%,#4b3478 34%,#c9605d 70%,#f0a04a 100%)}
.bg{position:absolute;inset:0}
.top{position:absolute;left:44px;right:44px;top:40px;display:flex;justify-content:space-between;align-items:center;z-index:3}
.brand{font-family:RL;font-weight:900;font-size:40px;color:#fff}
.brand em{font-style:normal;color:var(--tur)}
.no{background:rgba(18,24,66,.85);color:#fff;font-family:RL;font-weight:800;font-size:30px;padding:8px 22px;border-radius:30px;
 border:3px solid rgba(255,255,255,.5)}
.page{position:absolute;left:0;right:0;top:120px;bottom:110px;display:flex;flex-direction:column;align-items:center;
 justify-content:center;padding:0 44px;gap:26px}
.band{font-family:RL;font-weight:900;white-space:nowrap;text-align:center;border-radius:18px;line-height:1.02;
 transform:rotate(-3deg);max-width:990px}
.red{background:linear-gradient(90deg,var(--kir1),var(--kir2));color:#fff;box-shadow:0 9px 0 var(--lac)}
.yel{background:linear-gradient(95deg,var(--sari1),var(--sari2));color:var(--lac);
 box-shadow:0 10px 0 var(--lac),0 0 46px rgba(255,245,120,.55)}
.ust{font-size:60px;padding:12px 38px;position:relative;z-index:2}
.hook{font-size:calc(132px*var(--k));padding:26px 54px 20px;margin-top:-18px}
.alt{font-size:62px;padding:12px 40px;margin-top:-18px;position:relative;z-index:2}
.not{background:var(--lac);color:#fff;font-family:RL;font-weight:800;font-size:38px;padding:14px 36px;border-radius:50px;
 border:4px solid var(--tur);white-space:nowrap;max-width:990px}
.swipe{position:absolute;right:44px;bottom:34px;background:linear-gradient(95deg,var(--sari1),var(--sari2));color:var(--lac);
 font-family:RL;font-weight:900;font-size:34px;padding:10px 26px;border-radius:40px;box-shadow:0 6px 0 var(--lac);z-index:3}
.foot{position:absolute;left:44px;bottom:42px;color:#fff;font-family:RL;font-weight:800;font-size:26px;opacity:.9;z-index:3}
.konu{background:var(--lac);color:#fff;font-family:RL;font-weight:800;font-size:34px;padding:12px 32px;border-radius:50px;
 border:4px solid var(--tur);white-space:nowrap;max-width:990px}
.card{width:100%;background:#fff;border-radius:40px;padding:110px 56px 56px;position:relative;text-align:center;
 box-shadow:0 14px 0 rgba(18,24,66,.6);margin-top:88px}
.num{position:absolute;left:50%;top:-80px;margin-left:-80px;width:160px;height:160px;border-radius:32px;
 background:linear-gradient(135deg,var(--kir1),var(--kir2));color:#fff;font-family:RL;font-weight:900;font-size:96px;
 display:flex;align-items:center;justify-content:center;transform:rotate(-6deg);box-shadow:8px 8px 0 var(--sari2)}
.emo{font-size:calc(96px*var(--k));line-height:1;margin-bottom:18px}
.card b{display:block;font-family:RL;font-weight:900;font-size:calc(76px*var(--k));color:var(--lac);line-height:1.08}
.card p{margin-top:26px;font-size:calc(46px*var(--k));font-weight:600;color:#394066;line-height:1.3}
.val{display:inline-block;margin-top:34px;background:linear-gradient(95deg,var(--sari1),var(--sari2));color:var(--lac);
 font-family:RL;font-weight:900;font-size:calc(84px*var(--k));padding:8px 44px;border-radius:24px;box-shadow:0 7px 0 var(--lac)}
.kaydet{background:var(--lac);color:#fff;font-family:RL;font-weight:800;font-size:40px;padding:14px 36px;border-radius:50px;
 border:4px solid var(--tur);white-space:nowrap}
.cta{font-size:56px;padding:16px 36px}
.input{width:900px;height:120px;background:#fff;border-radius:60px;display:flex;align-items:center;padding:0 20px 0 34px;
 box-shadow:0 8px 0 var(--lac)}
.input .w{flex:1;font-family:RL;font-weight:900;font-size:64px;color:var(--lac);margin-left:20px}
.input .w:after{content:"|";color:var(--tur);font-weight:400;margin-left:6px}
.send{width:86px;height:86px;border-radius:50%;background:#1fb0ac;display:flex;align-items:center;justify-content:center}
.dm{width:960px;background:linear-gradient(135deg,#1fb0ac,#0e8c8c);border:6px solid #fff;border-radius:36px;
 box-shadow:0 10px 0 var(--lac);transform:rotate(-1.5deg);color:#fff;font-family:RL;font-weight:900;font-size:56px;
 line-height:1.18;text-align:center;padding:28px 16px;white-space:nowrap}
.dm em{font-style:normal;color:var(--sari1)}
.big{font-family:RL;font-weight:900;font-size:110px;color:#fff;line-height:1;margin-top:10px}
.big em{font-style:normal;color:var(--tur)}
.slogan{background:var(--sari1);color:var(--lac);font-family:RL;font-weight:800;font-size:30px;padding:6px 26px;border-radius:30px}
"""

BG = """<svg class="bg" viewBox="0 0 1080 1350"><circle cx="840" cy="930" r="170" fill="#ffd36b" opacity=".35"/>
<g fill="#2a2350" opacity=".35"><rect x="0" y="1020" width="120" height="330"/><rect x="130" y="960" width="90" height="390"/>
<rect x="900" y="980" width="80" height="370"/><rect x="990" y="1040" width="90" height="310"/>
<path d="M400 1060 Q540 900 680 1060 Z"/><rect x="390" y="1055" width="300" height="295"/></g>
<g fill="#fff" opacity=".7"><circle cx="120" cy="300" r="3"/><circle cx="960" cy="260" r="2.5"/><circle cx="210" cy="200" r="2"/></g></svg>"""

FIT_JS = """
document.fonts.ready.then(()=>{
const R=document.documentElement.style, page=document.querySelector('.page');
const over=()=>page.scrollHeight>page.clientHeight+2;
let k=1; while(over()&&k>0.6){k-=0.03;R.setProperty('--k',k);}
function fit(el,maxW,min){let s=parseFloat(getComputedStyle(el).fontSize);
 while(el.scrollWidth>maxW&&s>min){s-=1;el.style.fontSize=s+'px';}}
document.querySelectorAll('.band,.not,.konu,.dm,.kaydet').forEach(e=>fit(e,990,22));
document.body.dataset.ok=1;});
"""


def esc(x):
    return html.escape(str(x or ""))


def _doc(body, i, n, swipe=True):
    css = (CSS.replace("{mont}", (FONTS / "Montserrat.ttf").as_uri())
           .replace("{pop6}", (FONTS / "Poppins-SemiBold.ttf").as_uri())
           .replace("{pop7}", (FONTS / "Poppins-Bold.ttf").as_uri()))
    return (f'<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8"><style>{css}</style></head><body>{BG}'
            f'<div class="top"><div class="brand">Rota<em>link</em></div><div class="no">{i}/{n}</div></div>'
            f'<div class="page">{body}</div>'
            + ('<div class="swipe">KAYDIR ➜</div><div class="foot">@rotalink_tr</div>' if swipe else "")
            + f"<script>{FIT_JS}</script></body></html>")


def build_slides(spec):
    info = spec.get("slaytlar") or []
    n = len(info) + 2
    hook = [h for h in (spec.get("hook") or [])[:2] if h]
    out = []
    cover = (f'<div class="band red ust">{esc(spec.get("ust"))}</div>'
             f'<div class="band yel hook">{"<br>".join(esc(h) for h in hook)}</div>'
             + (f'<div class="band red alt">{esc(spec.get("alt"))}</div>' if spec.get("alt") else "")
             + (f'<div class="not">{esc(spec.get("kapak_not"))}</div>' if spec.get("kapak_not") else ""))
    out.append(_doc(cover, 1, n))
    for i, s in enumerate(info, 2):
        val = f'<div class="val">{esc(s.get("deger"))}</div>' if s.get("deger") else ""
        body = (f'<div class="konu">{esc(spec.get("ust"))}</div>'
                f'<div class="card"><div class="num">{i - 1}</div>'
                + (f'<div class="emo">{esc(s.get("emoji"))}</div>' if s.get("emoji") else "")
                + f'<b>{esc(s.get("baslik"))}</b><p>{esc(s.get("metin"))}</p>{val}</div>')
        out.append(_doc(body, i, n))
    dm = (spec.get("dm_kutusu") or ["📲 TÜM FİYATLAR İÇİN", "UYGULAMA LİNKİ DM'DE!"])[:2]
    end = ('<div class="kaydet">📌 KAYDET, LAZIM OLUR!</div>'
           '<div class="band yel cta">💬 YORUMLARA "ROTALINK" YAZ!</div>'
           '<div class="input"><svg width="72" height="72" viewBox="0 0 24 24"><path fill="#22d3d6" d="M4 3h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-5 4v-4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/></svg>'
           '<div class="w">ROTALINK</div><div class="send"><svg width="46" height="46" viewBox="0 0 24 24"><path fill="#fff" d="M2 21l21-9L2 3v7l15 2-15 2z"/></svg></div></div>'
           f'<div class="dm">{esc(dm[0])}' + (f"<br><em>{esc(dm[1])}</em>" if len(dm) > 1 else "") + "</div>"
           '<div class="big">Rota<em>link</em></div><div class="slogan">KAMU MİSAFİRHANELERİ VE ÜCRETLERİ</div>')
    out.append(_doc(end, n, n, swipe=False))
    return out


def render_carousel(spec, out_dir, prefix):
    """Slaytları JPEG olarak yazar, dosya yollarını sırayla döndürür."""
    from playwright.sync_api import sync_playwright
    from PIL import Image
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    with sync_playwright() as p:
        exe = os.environ.get("CHROME_PATH") or ("/usr/bin/google-chrome" if Path("/usr/bin/google-chrome").exists() else None)
        b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        pg = b.new_page(viewport={"width": W, "height": H})
        for i, doc in enumerate(build_slides(spec), 1):
            hp = out_dir / f"{prefix}_{i}.html"
            hp.write_text(doc, encoding="utf-8")
            pg.goto(hp.resolve().as_uri())
            pg.wait_for_function("document.body.dataset.ok=='1'", timeout=15000)
            pg.wait_for_timeout(120)
            png = out_dir / f"{prefix}_{i}.png"
            pg.screenshot(path=str(png))
            hp.unlink()
            jpg = out_dir / f"{prefix}_{i}.jpg"
            Image.open(png).convert("RGB").save(jpg, "JPEG", quality=92)
            png.unlink()
            paths.append(jpg)
        b.close()
    return paths
