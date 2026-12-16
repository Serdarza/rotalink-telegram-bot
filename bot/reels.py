"""Çok sahneli, hareketli yazılı Rotalink Reels'i (1080x1920, 30 fps, MP4).

Aynı tasarım planından (spec) üretilir; görseldeki renk ve marka dili korunur:
  1) Hook sahnesi  : kırmızı bağlam bandı + sarı büyük hook + kırmızı fiyat bandı (zıplayarak gelir)
  2) Bilgi sahneleri: her kart tam ekran, büyük yazıyla tek tek (numara, başlık, açıklama, değer)
  3) Vurgu sahnesi : sarı şerit (telefon vb.), varsa
  4) Çağrı sahnesi : "YORUMLARA ROTALINK YAZ" + harf harf yazılan yorum kutusu + DM kutusu
Üstte ilerleme çubuğu, altta Rotalink imzası sabit durur. Kareler tarayıcıda (Playwright) animasyon
zamanı adım adım ilerletilerek çekilir, ffmpeg ile birleştirilir; Instagram uyumlu (H.264 + AAC sessiz ses).
"""
import html
import os
import subprocess
from pathlib import Path

FPS = 30
HOOK_S, CARD_S, VURGU_S, CTA_S = 3.4, 2.4, 2.0, 3.6

CSS = """
*{margin:0;padding:0;box-sizing:border-box}
body{width:1080px;height:1920px;overflow:hidden;font-family:Poppins,sans-serif;position:relative;background:#141a3c}
.sky{position:absolute;inset:-80px;background:linear-gradient(180deg,#1b2456 0%,#5a3b78 30%,#e0705a 55%,#f6a64a 68%,#141a3c 100%);
 animation:kb var(--T) linear both}
@keyframes kb{from{transform:scale(1)}to{transform:scale(1.12) translateY(-30px)}}
.bg{position:absolute;left:0;top:0;width:1080px;height:1920px;animation:kb var(--T) linear both}
.prog{position:absolute;left:0;top:0;height:12px;background:#ffe23b;z-index:9;animation:pg var(--T) linear both}
@keyframes pg{from{width:0}to{width:1080px}}
.scene{position:absolute;inset:0;opacity:0}
@keyframes fin{from{opacity:0}to{opacity:1}}
@keyframes fout{from{opacity:1}to{opacity:0}}
.band{position:absolute;left:50%;font-family:Montserrat;font-weight:900;white-space:nowrap;text-align:center;
 padding:12px 44px;border-radius:16px;box-shadow:0 12px 0 #151a3a;transform:translateX(-50%) rotate(-4deg)}
.red{background:linear-gradient(90deg,#ef2b2b,#c8101a);color:#fff}
.yel{background:linear-gradient(90deg,#ffe23b,#fbc400);color:#151a3a}
@keyframes drop{0%{transform:translateX(-50%) translateY(-260px) rotate(-4deg);opacity:0}
 70%{transform:translateX(-50%) translateY(18px) rotate(-4deg);opacity:1}100%{transform:translateX(-50%) rotate(-4deg);opacity:1}}
@keyframes pop{0%{transform:translateX(-50%) scale(.2) rotate(-12deg);opacity:0}
 65%{transform:translateX(-50%) scale(1.12) rotate(-3deg);opacity:1}100%{transform:translateX(-50%) scale(1) rotate(-4deg);opacity:1}}
@keyframes slideL{0%{transform:translateX(60%) rotate(-4deg);opacity:0}100%{transform:translateX(-50%) rotate(-4deg);opacity:1}}
@keyframes wob{0%,100%{transform:translateX(-50%) rotate(-4deg)}50%{transform:translateX(-50%) rotate(-1deg) scale(1.04)}}
.hook{top:560px;font-size:150px;line-height:1.02;padding:24px 60px}
.ust{top:380px;font-size:66px}
.alt{font-size:70px}
.pill{position:absolute;left:50%;top:250px;transform:translateX(-50%);background:#141a3c;color:#fff;font-family:Montserrat;
 font-weight:900;font-size:44px;padding:14px 40px;border-radius:50px;border:4px solid #29d3d6;white-space:nowrap}
.big{position:absolute;left:60px;right:60px;top:560px;background:#fff;border-radius:44px;padding:120px 50px 70px;
 text-align:center;box-shadow:0 16px 0 rgba(21,26,58,.6)}
@keyframes rise{0%{transform:translateY(500px) scale(.9);opacity:0}70%{transform:translateY(-20px);opacity:1}100%{transform:none;opacity:1}}
.num{position:absolute;left:50%;top:-90px;margin-left:-90px;width:180px;height:180px;border-radius:34px;
 background:linear-gradient(135deg,#ef2b2b,#c8101a);color:#fff;font-family:Montserrat;font-weight:900;font-size:110px;
 display:flex;align-items:center;justify-content:center;box-shadow:8px 8px 0 #fbc400;transform:rotate(-6deg)}
@keyframes spin{0%{transform:rotate(-200deg) scale(0)}100%{transform:rotate(-6deg) scale(1)}}
.big b{display:block;font-family:Montserrat;font-weight:900;font-size:92px;line-height:1.05;color:#151a3a}
.big span{display:block;margin-top:26px;font-size:54px;font-weight:600;color:#3a4060;line-height:1.2}
.val{display:inline-block;margin-top:40px;background:#0e8c8c;color:#fff;font-family:Montserrat;font-weight:900;font-size:96px;
 padding:10px 50px;border-radius:30px}
@keyframes zoomin{0%{transform:scale(0);opacity:0}70%{transform:scale(1.15);opacity:1}100%{transform:scale(1);opacity:1}}
.vurgu{top:820px;font-size:64px;padding:30px 50px;white-space:normal;width:960px;line-height:1.2}
.cta{top:470px;font-size:76px}
.input{position:absolute;left:90px;right:90px;top:760px;height:150px;background:#fff;border-radius:75px;display:flex;
 align-items:center;padding:0 26px 0 40px;box-shadow:0 10px 0 #151a3a}
.input .w{flex:1;font-family:Montserrat;font-weight:900;font-size:84px;color:#151a3a;margin-left:24px;white-space:nowrap}
.input .w i{font-style:normal;opacity:0}
@keyframes ch{to{opacity:1}}
.send{width:104px;height:104px;border-radius:50%;background:#1fb0ac;display:flex;align-items:center;justify-content:center}
.dm{position:absolute;left:70px;right:70px;top:990px;background:linear-gradient(135deg,#1fb0ac,#0e8c8c);border:6px solid #fff;
 border-radius:40px;box-shadow:0 12px 0 #151a3a;color:#fff;font-family:Montserrat;font-weight:900;font-size:66px;
 line-height:1.18;text-align:center;padding:36px 10px;white-space:nowrap;transform:rotate(-2deg)}
@keyframes dmpop{0%{transform:rotate(-2deg) scale(0);opacity:0}70%{transform:rotate(-2deg) scale(1.08);opacity:1}100%{transform:rotate(-2deg) scale(1);opacity:1}}
.steps{position:absolute;left:50%;top:1290px;transform:translateX(-50%);background:#141a3c;color:#fff;font-family:Montserrat;
 font-weight:900;font-size:40px;padding:16px 36px;border-radius:50px;white-space:nowrap;border:4px solid #fff}
.steps i{font-style:normal;color:#ffe23b}
.foot{position:absolute;left:0;right:0;bottom:0;height:210px;background:#0f1535;display:flex;flex-direction:column;
 align-items:center;justify-content:center;z-index:8}
.foot .n{font-family:Montserrat;font-weight:900;font-size:80px;color:#fff}
.foot .n em{font-style:normal;color:#29d3d6}
.foot .p{margin-top:6px;background:#ffe23b;color:#151a3a;font-family:Montserrat;font-weight:900;font-size:28px;
 padding:6px 28px;border-radius:30px}
"""

BG = """<svg class="bg" viewBox="0 0 1080 1920"><circle cx="800" cy="1000" r="150" fill="#ffd36b" opacity=".45"/>
<g fill="#2a2350" opacity=".5"><rect x="0" y="1250" width="120" height="460"/><rect x="130" y="1180" width="90" height="530"/>
<rect x="900" y="1200" width="80" height="510"/><rect x="990" y="1260" width="90" height="450"/>
<path d="M400 1300 Q540 1130 680 1300 Z"/><rect x="390" y="1295" width="300" height="420"/>
<rect x="250" y="1100" width="60" height="610"/><rect x="770" y="1140" width="70" height="570"/></g></svg>"""

FIT_JS = """
function fit(el,maxW,min){let s=parseFloat(getComputedStyle(el).fontSize);
 while(el.scrollWidth>maxW&&s>min){s-=2;el.style.fontSize=s+'px';}}
document.querySelectorAll('.band:not(.vurgu),.pill,.dm,.steps,.input .w').forEach(e=>fit(e,e.classList.contains('w')?700:1020,24));
document.querySelectorAll('.big b,.big span').forEach(e=>{e.style.whiteSpace='nowrap';fit(e,860,30);
 if(e.scrollWidth>860){e.style.whiteSpace='normal';}});
"""


def esc(x):
    return html.escape(str(x or ""))


def _anim(name, dur, delay, ease="cubic-bezier(.2,.9,.3,1.2)"):
    return f"{name} {dur}s {ease} {delay:.2f}s both"


def _scene(start, length, inner, last=False):
    a = f"fin .25s ease-out {start:.2f}s both"
    if not last:
        a += f", fout .25s ease-in {start + length - .25:.2f}s forwards"
    return f'<div class="scene" style="animation:{a}">{inner}</div>'


def build_html(spec):
    hook = [h for h in (spec.get("hook") or [])[:2] if h]
    cards = (spec.get("kartlar") or [])[:5]
    vurgu = spec.get("vurgu") or ""
    dm = (spec.get("dm_kutusu") or ["📲 TÜM FİYATLAR İÇİN", "UYGULAMA LİNKİ DM'DE!"])[:2]
    t, parts = 0.0, []

    # 1) Hook
    hook_h = 160 * max(len(hook), 1)
    inner = (f'<div class="band red ust" style="animation:{_anim("drop", .6, t + .05)}">{esc(spec.get("ust"))}</div>'
             f'<div class="band yel hook" style="animation:{_anim("pop", .55, t + .35)}, wob 1.4s ease-in-out {t + 1.1:.2f}s 2">'
             f'{"<br>".join(esc(h) for h in hook)}</div>')
    if spec.get("alt"):
        inner += (f'<div class="band red alt" style="top:{560 + hook_h + 110}px;animation:{_anim("slideL", .5, t + 1.05, "ease-out")}">'
                  f'{esc(spec.get("alt"))}</div>')
    parts.append(_scene(t, HOOK_S, inner))
    t += HOOK_S

    # 2) Kartlar
    hap = esc(spec.get("hap") or "📌 BİLMENİZ GEREKENLER")
    for i, c in enumerate(cards, 1):
        val = f'<div class="val" style="animation:{_anim("zoomin", .45, t + .75)}">{esc(c.get("deger"))}</div>' if c.get("deger") else ""
        inner = (f'<div class="pill">{hap}</div>'
                 f'<div class="big" style="animation:{_anim("rise", .55, t + .05)}">'
                 f'<div class="num" style="animation:{_anim("spin", .5, t + .3, "ease-out")}">{i}</div>'
                 f'<b>{esc(c.get("baslik"))}</b><span>{esc(c.get("alt"))}</span>{val}</div>')
        parts.append(_scene(t, CARD_S, inner))
        t += CARD_S

    # 3) Vurgu
    if vurgu:
        parts.append(_scene(t, VURGU_S, f'<div class="band yel vurgu" style="animation:{_anim("pop", .55, t + .1)}">{esc(vurgu)}</div>'))
        t += VURGU_S

    # 4) Çağrı
    letters = "".join(f'<i style="animation:ch .01s linear {t + .9 + k * .09:.2f}s forwards">{ch}</i>'
                      for k, ch in enumerate("ROTALINK"))
    inner = (f'<div class="band yel cta" style="animation:{_anim("drop", .6, t + .05)}, wob 1.2s ease-in-out {t + 1.6:.2f}s 2">'
             '💬 YORUMLARA "ROTALINK" YAZ!</div>'
             f'<div class="input" style="animation:{_anim("rise", .5, t + .4)}">'
             '<svg width="80" height="80" viewBox="0 0 24 24"><path fill="#29d3d6" d="M4 3h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-5 4v-4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/></svg>'
             f'<div class="w">{letters}</div><div class="send"><svg width="54" height="54" viewBox="0 0 24 24">'
             '<path fill="#fff" d="M2 21l21-9L2 3v7l15 2-15 2z"/></svg></div></div>'
             f'<div class="dm" style="animation:{_anim("dmpop", .5, t + 1.9)}">{"<br>".join(esc(d) for d in dm)}</div>'
             f'<div class="steps" style="animation:fin .4s ease-out {t + 2.4:.2f}s both">① <i>TAKİP ET</i> ➜ ② YORUM YAP ➜ ③ DM\'DEN GELSİN</div>')
    parts.append(_scene(t, CTA_S, inner, last=True))
    t += CTA_S

    doc = f"""<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8"><style>{CSS}</style></head>
<body style="--T:{t:.2f}s"><div class="sky"></div>{BG}<div class="prog"></div>{"".join(parts)}
<div class="foot"><div class="n">Rota<em>link</em></div><div class="p">KAMU MİSAFİRHANELERİ VE ÜCRETLERİ</div></div>
<script>{FIT_JS}</script></body></html>"""
    return doc, t


def render_reels(spec, out_mp4, fps=FPS):
    """spec → MP4. Süre kart sayısına göre ~11-20 sn."""
    from playwright.sync_api import sync_playwright
    out_mp4 = Path(out_mp4)
    doc, total = build_html(spec)
    html_path = out_mp4.with_suffix(".reels.html")
    html_path.write_text(doc, encoding="utf-8")
    frames = int(total * fps)
    ff = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(fps), "-c:v", "mjpeg", "-i", "-",
         "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", f"{total:.2f}",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(fps),
         "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", "-shortest", str(out_mp4)],
        stdin=subprocess.PIPE)
    try:
        with sync_playwright() as p:
            exe = os.environ.get("CHROME_PATH") or ("/usr/bin/google-chrome" if Path("/usr/bin/google-chrome").exists() else None)
            b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
            pg = b.new_page(viewport={"width": 1080, "height": 1920})
            pg.goto(html_path.resolve().as_uri())
            pg.wait_for_timeout(800)
            pg.evaluate("document.getAnimations().forEach(a=>a.pause())")
            for f in range(frames):
                pg.evaluate(f"document.getAnimations().forEach(a=>{{a.currentTime={f * 1000 / fps:.1f}}})")
                ff.stdin.write(pg.screenshot(type="jpeg", quality=90))
            b.close()
    finally:
        ff.stdin.close()
        ff.wait()
        html_path.unlink(missing_ok=True)
    if ff.returncode:
        raise RuntimeError("ffmpeg Reels'i birleştiremedi")
    return out_mp4


if __name__ == "__main__":  # yerel deneme: python reels.py spec.json out.mp4
    import json
    import sys
    print(render_reels(json.load(open(sys.argv[1], encoding="utf-8")), sys.argv[2]))
