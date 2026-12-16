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
APP_LINK = os.environ.get("ROTALINK_APP_LINK", "https://rotalink.tr")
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
def tg(method, data=None, files=None, timeout=60):
    r = requests.post(f"https://api.telegram.org/bot{TG_TOKEN}/{method}",
                      data=data, files=files, timeout=timeout)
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
    r = requests.get(f"{GRAPH}/{path}", params=params, timeout=60)
    js = r.json()
    if "error" in js:
        raise RuntimeError(js["error"].get("message", str(js["error"])))
    return js


def graph_post(path, params):
    params = {**params, "access_token": IG_TOKEN}
    r = requests.post(f"{GRAPH}/{path}", data=params, timeout=120)
    js = r.json()
    if "error" in js:
        raise RuntimeError(js["error"].get("message", str(js["error"])))
    return js


def discover(username, limit=50):
    """Herkese açık işletme/içerik üretici hesabının son gönderileri (Business Discovery)."""
    fields = (f"business_discovery.username({username})"
              f"{{username,followers_count,media.limit({limit})"
              "{caption,like_count,comments_count,timestamp,permalink,media_type,media_product_type}}")
    js = graph_get(IG_USER_ID, {"fields": fields})
    bd = js["business_discovery"]
    return bd.get("followers_count"), bd.get("media", {}).get("data", [])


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


def raw_url(rel_path):
    return f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/{rel_path}"
