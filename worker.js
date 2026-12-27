/**
 * Cloudflare Worker — Kitakawa Discord Profile Widget Updater
 *
 * Fires on an hourly Cron Trigger ("0 * * * *") to update:
 *   - Hour-based milestone progress bar from 2026-11-26 00:00 UTC+8 (720 -> 2400 -> 8760 -> ...)
 *   - Daily Airi (Hero + Mini Profile) & Hina (Progress Thumbnail) pair via Shuffle-Bag rotation
 *   - Monospace description ("31d · 11.26") and activity stat ("31d")
 *
 * Required Worker Secrets (Dashboard -> Settings -> Variables and Secrets):
 *   - DISCORD_BOT_TOKEN
 *   - DISCORD_APP_ID
 *   - DISCORD_USER_ID
 * Optional:
 *   - PROVIDER_USER_ID (auto-discovered via Discord API if omitted)
 */

const START_MS_UTC = Date.UTC(2026, 10, 25, 16, 0, 0); // 2026-11-26 00:00:00 UTC+8
const DAY_MILESTONES = [30, 100, 365, 500, 730, 1000];
const PAIR_COUNT = 16;
const SEED_SALT = 20261145;
const COUNTER_TITLE = "݁ ˖Ი𐑼⋆";
const ASSET_BASE_URL =
  "https://raw.githubusercontent.com/KanenRice/kitakawa-discord-widget/main/assets";

function toMonospace(text) {
  let out = "";
  for (const ch of text) {
    const code = ch.codePointAt(0);
    if (code >= 0x41 && code <= 0x5a) {
      out += String.fromCodePoint(0x1d670 + (code - 0x41));
    } else if (code >= 0x61 && code <= 0x7a) {
      out += String.fromCodePoint(0x1d68a + (code - 0x61));
    } else if (code >= 0x30 && code <= 0x39) {
      out += String.fromCodePoint(0x1d7f6 + (code - 0x30));
    } else {
      out += ch;
    }
  }
  return out;
}

function nextHourMilestone(hours) {
  const hourMilestones = DAY_MILESTONES.map((d) => d * 24);
  for (const m of hourMilestones) {
    if (hours <= m) return m;
  }
  const yearHours = 365 * 24;
  const last = hourMilestones[hourMilestones.length - 1];
  const extraYears = Math.floor((hours - last) / yearHours) + 1;
  return last + extraYears * yearHours;
}

function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function pickDailyPairIndex(days, count = PAIR_COUNT, seedSalt = SEED_SALT) {
  if (count <= 1) return 0;
  const cycle = Math.floor(days / count);
  const pos = days % count;
  let prevTail = [];
  let bag = [];

  for (let c = 0; c <= cycle; c++) {
    bag = Array.from({ length: count }, (_, i) => i);
    const rng = mulberry32(seedSalt + c * 7919);
    for (let i = count - 1; i > 0; i--) {
      const j = Math.floor(rng() * (i + 1));
      [bag[i], bag[j]] = [bag[j], bag[i]];
    }
    if (prevTail.length && count >= 4) {
      if (prevTail.includes(bag[0])) {
        for (let j = 2; j < count; j++) {
          if (!prevTail.includes(bag[j])) {
            [bag[0], bag[j]] = [bag[j], bag[0]];
            break;
          }
        }
      }
      const prevLast = prevTail[prevTail.length - 1];
      if (bag[1] === prevLast) {
        for (let j = 2; j < count; j++) {
          if (bag[j] !== prevLast) {
            [bag[1], bag[j]] = [bag[j], bag[1]];
            break;
          }
        }
      }
    } else if (prevTail.length && bag[0] === prevTail[prevTail.length - 1]) {
      [bag[0], bag[1]] = [bag[1], bag[0]];
    }
    prevTail = bag.slice(-2);
  }
  return bag[pos];
}

export function buildWidgetState(nowMs = Date.now(), assetBaseUrl = ASSET_BASE_URL) {
  const elapsedSec = Math.max(0, (nowMs - START_MS_UTC) / 1000);
  const totalHours = Math.floor(elapsedSec / 3600);
  const days = Math.floor(totalHours / 24);
  const targetHours = nextHourMilestone(totalHours);
  const pairNum = pickDailyPairIndex(days, PAIR_COUNT, SEED_SALT) + 1;
  const pad = String(pairNum).padStart(2, "0");
  const base = assetBaseUrl.replace(/\/+$/, "");

  const payload = {
    data: {
      dynamic: [
        { type: 1, name: "counter_title", value: COUNTER_TITLE },
        { type: 1, name: "counter_desc", value: toMonospace(`${days}d · 11.26`) },
        { type: 1, name: "activity_stat", value: toMonospace(`${days}d`) },
        { type: 2, name: "progress_current", value: totalHours },
        { type: 2, name: "progress_max", value: targetHours },
        { type: 3, name: "hero_image", value: { url: `${base}/hero/pair_${pad}_airi_hero.png` } },
        { type: 3, name: "thumb_image", value: { url: `${base}/thumb/pair_${pad}_hina_thumb.png` } },
      ],
    },
  };

  return { days, totalHours, targetHours, pairNum, payload };
}

async function resolveProviderUserId(token, appId, userId, explicitId) {
  if (explicitId && explicitId.trim()) return explicitId.trim();

  const lookupUrl = `https://discord.com/api/v10/users/${userId}/application-identities/${appId}`;
  const resp = await fetch(lookupUrl, {
    method: "GET",
    headers: {
      Authorization: `Bot ${token}`,
      "User-Agent": "kitakawa-discord-widget-worker/1.0",
    },
  });

  if (resp.ok) {
    const raw = await resp.json();
    const identities = Array.isArray(raw) ? raw : raw?.identities;
    if (Array.isArray(identities)) {
      for (const ident of identities) {
        if (ident?.provider_issued_user_id) {
          return String(ident.provider_issued_user_id);
        }
      }
    }
  } else {
    const detail = (await resp.text()).slice(0, 500);
    console.error(
      JSON.stringify({ message: "identity lookup non-ok", status: resp.status, detail })
    );
  }
  return userId;
}

async function syncDiscordWidget(env, nowMs = Date.now()) {
  const token = env.DISCORD_BOT_TOKEN?.trim();
  const appId = env.DISCORD_APP_ID?.trim();
  const userId = env.DISCORD_USER_ID?.trim();

  if (!token || !appId || !userId) {
    throw new Error("Missing required secrets: DISCORD_BOT_TOKEN, DISCORD_APP_ID, DISCORD_USER_ID");
  }

  const state = buildWidgetState(nowMs, env.ASSET_BASE_URL || ASSET_BASE_URL);
  const providerUserId = await resolveProviderUserId(
    token,
    appId,
    userId,
    env.PROVIDER_USER_ID
  );

  const patchUrl =
    `https://discord.com/api/v10/applications/${appId}` +
    `/users/${userId}/identities/${encodeURIComponent(providerUserId)}/profile`;

  const resp = await fetch(patchUrl, {
    method: "PATCH",
    headers: {
      Authorization: `Bot ${token}`,
      "Content-Type": "application/json",
      "User-Agent": "kitakawa-discord-widget-worker/1.0",
    },
    body: JSON.stringify(state.payload),
  });

  if (!resp.ok) {
    const detail = (await resp.text()).slice(0, 500);
    throw new Error(`Discord API error ${resp.status}: ${detail}`);
  }

  console.log(
    JSON.stringify({
      message: "updated discord widget",
      httpStatus: resp.status,
      days: state.days,
      hours: state.totalHours,
      targetHours: state.targetHours,
      pairNum: state.pairNum,
    })
  );
  return { httpStatus: resp.status, ...state };
}

export default {
  async scheduled(controller, env, ctx) {
    ctx.waitUntil(
      syncDiscordWidget(env, controller.scheduledTime || Date.now()).catch((err) => {
        console.error(
          JSON.stringify({
            message: "scheduled widget update failed",
            error: err instanceof Error ? err.message : String(err),
          })
        );
        throw err;
      })
    );
  },

  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname !== "/") {
      return new Response("Not Found", { status: 404 });
    }
    const state = buildWidgetState(Date.now(), env.ASSET_BASE_URL || ASSET_BASE_URL);
    return Response.json({
      ok: true,
      days: state.days,
      progress: `${state.totalHours}/${state.targetHours}`,
      pair: state.pairNum,
      description: state.payload.data.dynamic[1].value,
      secretsConfigured: Boolean(
        env.DISCORD_BOT_TOKEN && env.DISCORD_APP_ID && env.DISCORD_USER_ID
      ),
    });
  },
};
