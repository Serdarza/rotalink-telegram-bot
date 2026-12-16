// Rotalink bot tetikleyicisi — Cloudflare Worker (Cron: her dakika)
// Telegram'da bekleyen mesaj/buton varsa (5 sn'de bir bakar) GitHub'daki botu hemen başlatır;
// saatlik (viral alarmı + zamanlı paylaşım) ve sabah bültenini de zamanında tetikler.
// Gerekli ayarlar (Worker > Settings > Variables and Secrets):
//   TG_TOKEN (Secret)  : Telegram bot token'ı
//   GH_TOKEN (Secret)  : GitHub fine-grained token (rotalink-telegram-bot, Actions: Read and write)
//   REPO     (Text)    : Serdarza/rotalink-telegram-bot

export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil(tick(env, new Date(event.scheduledTime)));
  },
  async fetch(request, env) {
    // Tarayıcıdan durum kontrolü: https://<worker>.workers.dev/
    const r = await tick(env, new Date(), true);
    return new Response(JSON.stringify(r, null, 2), { headers: { "content-type": "application/json; charset=utf-8" } });
  },
};

async function gh(env, path, method = "GET", body) {
  return fetch(`https://api.github.com/repos/${env.REPO}${path}`, {
    method,
    headers: {
      Authorization: `Bearer ${env.GH_TOKEN}`,
      Accept: "application/vnd.github+json",
      "User-Agent": "rotalink-worker",
    },
    body: body ? JSON.stringify(body) : undefined,
  });
}

async function busy(env, wf) {
  const r = await gh(env, `/actions/workflows/${wf}/runs?per_page=5`);
  if (!r.ok) return false;
  const j = await r.json();
  return (j.workflow_runs || []).some((x) => x.status !== "completed");
}

async function dispatch(env, wf) {
  const r = await gh(env, `/actions/workflows/${wf}/dispatches`, "POST", { ref: "main" });
  return r.status; // 204 = başarılı
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const acked = new Set();

// Bekleyen güncellemeleri okur (offset vermeden okumak hiçbir şeyi silmez).
// Butonlara hemen "⏳ Alındı" cevabı verir ki Telegram'daki dönen saat dursun.
async function peek(env, out) {
  try {
    const t = await fetch(`https://api.telegram.org/bot${env.TG_TOKEN}/getUpdates?limit=20&timeout=0`);
    const j = await t.json();
    out.telegram = j.ok ? "ok" : j.description;
    if (!j.ok) return 0;
    for (const u of j.result) {
      const cb = u.callback_query;
      if (cb && !acked.has(cb.id)) {
        acked.add(cb.id);
        await fetch(`https://api.telegram.org/bot${env.TG_TOKEN}/answerCallbackQuery`, {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: JSON.stringify({ callback_query_id: cb.id, text: "⏳ Alındı, hazırlanıyor…" }),
        });
      }
    }
    return j.result.length;
  } catch (e) {
    out.telegram = String(e);
    return 0;
  }
}

async function tick(env, now, manual = false) {
  const out = { zaman: now.toISOString() };
  const m = now.getUTCMinutes();
  const h = now.getUTCHours();

  // 1) Dakika boyunca 5 sn'de bir Telegram'a bak; mesaj gelir gelmez botu başlat.
  //    Bot zaten çalışıyorsa (canlı mod) mesajı kendisi anında alır, tekrar başlatmaya gerek yok.
  const rounds = manual ? 1 : 11;
  let pending = 0;
  for (let i = 0; i < rounds; i++) {
    // Bot canlı moddaysa Telegram'ı o dinliyor; aynı anda okumak çakışma (409) yaratır.
    if (await busy(env, "poll.yml")) {
      out.poll = "zaten çalışıyor";
      break;
    }
    pending = await peek(env, out);
    if (pending > 0 || (i === 0 && m % 10 === 0) || manual) {
      out.poll = await dispatch(env, "poll.yml");
      break;
    }
    if (i < rounds - 1) await sleep(5000);
  }
  out.bekleyen = pending;
  // 2) Saatlik: viral alarmı + saati gelen paylaşımlar (her saat :17)
  if (m === 17) out.hourly = await dispatch(env, "hourly.yml");
  // 3) Sabah bülteni 08:37 (Türkiye) = 05:37 UTC
  if (h === 5 && m === 37) out.daily = await dispatch(env, "daily.yml");
  return out;
}
