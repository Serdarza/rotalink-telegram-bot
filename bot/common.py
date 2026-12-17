"""Ortak ayarlar, durum dosyası, Telegram ve Instagram Graph API yardımcıları."""
import json
import os
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
STATE_FILE = ROOT / "state" / "state.json"
MEDIA_DIR = ROOT / "media"

TG_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TG_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
IG_TOKEN = os.environ.get("IG_ACCESS_TOKEN", "")
IG_USER_ID = os.environ.get("IG_USER_ID", "")
GRAPH_VERSION = os.environ.get("GRAPH_VERSION", "v25.0")
ANTHROPIC_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL") or "gemini-flash-latest"
AI_KEY = GEMINI_KEY or ANTHROPIC_KEY  # içerik üretimi için herhangi biri yeterli (önce Gemini)
APP_LINK = os.environ.get("ROTALINK_APP_LINK") or "https://rotalink.tr"
REPO = os.environ.get("GITHUB_REPOSITORY", "Serdarza/rotalink-telegram-bot")
BRANCH = os.environ.get("GITHUB_REF_NAME", "main")

GRAPH = f"https://graph.facebook.com/{GRAPH_VERSION}"


# ---------------- durum ----------------
def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"offset": 0, "pages": [], "ideas": [], "drafts": {}, "next_draft": 1}


def save_state(st):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


# ---------------- Telegram ----------------
def _retry(fn, tries=4):
    """Geçici bağlantı kopmalarında (Connection reset vb.) birkaç kez yeniden dener."""
    for i in range(tries):
        try:
            return fn()
        except (requests.ConnectionError, requests.Timeout) as e:
            if i == tries - 1:
                raise
            print("bağlantı hatası, tekrar deneniyor:", e)
            time.sleep(2 * (i + 1))


def tg(method, data=None, files=None, timeout=60):
    def call():
        if files:
            for f in files.values():
                f.seek(0)
        return requests.post(f"https://api.telegram.org/bot{TG_TOKEN}/{method}",
                             data=data, files=files, timeout=timeout)
    r = _retry(call)
    js = r.json()
    if not js.get("ok"):
        print("Telegram hata:", method, js)
    return js.get("result")


def send(text, chat_id=None, buttons=None, reply_to=None):
    data = {"chat_id": chat_id or TG_CHAT_ID, "text": text[:4000],
            "disable_web_page_preview": "true"}
    if buttons:
        data["reply_markup"] = json.dumps({"inline_keyboard": buttons})
    if reply_to:
        data["reply_to_message_id"] = reply_to
    return tg("sendMessage", data)


def send_file(path, caption, kind="photo", buttons=None):
    data = {"chat_id": TG_CHAT_ID, "caption": caption[:1000]}
    if buttons:
        data["reply_markup"] = json.dumps({"inline_keyboard": buttons})
    method = "sendPhoto" if kind == "photo" else "sendVideo"
    with open(path, "rb") as f:
        return tg(method, data, files={kind: f}, timeout=180)


# ---------------- Instagram Graph API ----------------
def graph_get(path, params):
    params = {**params, "access_token": IG_TOKEN}
    r = _retry(lambda: requests.get(f"{GRAPH}/{path}", params=params, timeout=60))
    js = r.json()
    if "error" in js:
        raise RuntimeError(js["error"].get("message", str(js["error"])))
    return js


def graph_post(path, params):
    params = {**params, "access_token": IG_TOKEN}
    r = _retry(lambda: requests.post(f"{GRAPH}/{path}", data=params, timeout=120))
    js = r.json()
    if "error" in js:
        raise RuntimeError(js["error"].get("message", str(js["error"])))
    return js


def discover(username, limit=50):
    """Herkese açık işletme/içerik üretici hesabının son gönderileri (Business Discovery)."""
    base = "caption,like_count,comments_count,timestamp,permalink,media_type,media_product_type,thumbnail_url,media_url"
    def q(extra):
        return graph_get(IG_USER_ID, {"fields": f"business_discovery.username({username})"
                                                f"{{username,followers_count,media.limit({limit}){{{base}{extra}}}}}"})
    try:  # kaydırmalı gönderilerin tüm görselleri (desteklenmezse eski alanlarla devam)
        js = q(",children{media_url,media_type}")
    except RuntimeError as e:
        print("children alınamadı:", e)
        js = q("")
    bd = js["business_discovery"]
    return bd.get("followers_count"), bd.get("media", {}).get("data", [])


def graph_pages(path, params, max_items=500):
    """Sayfalı uç noktaları (yorumlar, medya) max_items'a kadar toplar."""
    out, js = [], graph_get(path, params)
    while True:
        out += js.get("data", [])
        nxt = js.get("paging", {}).get("next")
        if not nxt or len(out) >= max_items:
            return out[:max_items]
        js = requests.get(nxt, timeout=60).json()
        if "error" in js:
            return out


def own_profile():
    return graph_get(IG_USER_ID, {"fields": "username,followers_count,media_count"})


def own_media(limit=50):
    return graph_get(f"{IG_USER_ID}/media", {
        "fields": "id,caption,timestamp,media_product_type,like_count,comments_count,permalink",
        "limit": limit}).get("data", [])


def media_insights(media_id):
    """Gönderi istatistikleri; desteklenmeyen metrikler sessizce atlanır."""
    try:
        js = graph_get(f"{media_id}/insights",
                       {"metric": "reach,views,saved,shares,total_interactions"})
        return {x["name"]: x["values"][0]["value"] for x in js.get("data", [])}
    except Exception:
        return {}


def media_comments(media_id, max_items=1000):
    try:
        return graph_pages(f"{media_id}/comments", {"fields": "text,timestamp", "limit": 100}, max_items)
    except Exception:
        return []


def keyword_count(comments, keywords=("ROTALINK",)):
    keys = {k.upper() for k in keywords}
    n = 0
    for c in comments:
        txt = (c.get("text") or "").upper().replace("İ", "I")
        if any(k.replace("İ", "I") in txt for k in keys):
            n += 1
    return n


# ---------------- zaman ----------------
import datetime as _dt
TR = _dt.timezone(_dt.timedelta(hours=3))


def now_tr():
    return _dt.datetime.now(TR)


def parse_ts(ts):
    return _dt.datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S%z")


def fmt_n(n):
    return f"{int(n or 0):,}".replace(",", ".")


def publish(media_url, caption, kind):
    """kind: 'image' (JPEG) veya 'reels' (MP4). Paylaşılan gönderinin linkini döndürür."""
    if kind == "reels":
        c = graph_post(f"{IG_USER_ID}/media", {"media_type": "REELS", "video_url": media_url,
                                               "caption": caption, "share_to_feed": "true"})
    else:
        c = graph_post(f"{IG_USER_ID}/media", {"image_url": media_url, "caption": caption})
    cid = c["id"]
    for _ in range(60):  # en fazla ~5 dk
        s = graph_get(cid, {"fields": "status_code"}).get("status_code")
        if s == "FINISHED":
            break
        if s in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram medyayı işleyemedi ({s})")
        time.sleep(5)
    pub = graph_post(f"{IG_USER_ID}/media_publish", {"creation_id": cid})
    try:
        return graph_get(pub["id"], {"fields": "permalink"}).get("permalink", "")
    except Exception:
        return ""


def _wait_ready(cid):
    for _ in range(60):  # en fazla ~5 dk
        s = graph_get(cid, {"fields": "status_code"}).get("status_code")
        if s == "FINISHED":
            return
        if s in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram medyayı işleyemedi ({s})")
        time.sleep(5)


def publish_carousel(media_urls, caption):
    """Kaydırmalı gönderi (2-20 görsel). Paylaşılan gönderinin linkini döndürür."""
    kids = []
    for u in media_urls:
        c = graph_post(f"{IG_USER_ID}/media", {"image_url": u, "is_carousel_item": "true"})
        _wait_ready(c["id"])
        kids.append(c["id"])
    c = graph_post(f"{IG_USER_ID}/media", {"media_type": "CAROUSEL", "children": ",".join(kids), "caption": caption})
    _wait_ready(c["id"])
    pub = graph_post(f"{IG_USER_ID}/media_publish", {"creation_id": c["id"]})
    try:
        return graph_get(pub["id"], {"fields": "permalink"}).get("permalink", "")
    except Exception:
        return ""


def send_album(paths, caption=""):
    """Telegram'a albüm olarak (en fazla 10) önizleme gönderir."""
    media, files = [], {}
    for i, pth in enumerate(paths[:10]):
        files[f"f{i}"] = open(pth, "rb")
        media.append({"type": "photo", "media": f"attach://f{i}", **({"caption": caption[:1000]} if i == 0 and caption else {})})
    try:
        return tg("sendMediaGroup", {"chat_id": TG_CHAT_ID, "media": json.dumps(media)}, files=files, timeout=180)
    finally:
        for f in files.values():
            f.close()


def raw_url(rel_path):
    return f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/{rel_path}"
