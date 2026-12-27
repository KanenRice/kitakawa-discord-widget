#!/usr/bin/env python3
"""Update Discord Game Stats Widget with rotating Airi/Hina panels and hourly milestone progress."""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

# ── Customise here ───────────────────────────────────────────────────────────
TZ = timezone(timedelta(hours=8))  # UTC+8
START_DT = datetime(2026, 11, 26, 0, 0, tzinfo=TZ)
DAY_MILESTONES = [30, 100, 365, 500, 730, 1000]  # converted to hours (* 24)
COUNTER_TITLE = "݁ ˖Ი𐑼⋆"
# Sent as counter_desc (unused unless Description is bound to counter_desc in the portal)
DESC_TEMPLATE = "{days}d · 11.26"
# ─────────────────────────────────────────────────────────────────────────────

ROOT = Path(__file__).resolve().parent
HERO_DIR = ROOT / "assets" / "hero"
THUMB_DIR = ROOT / "assets" / "thumb"


def to_monospace(text: str) -> str:
    """Convert ASCII letters and digits to Unicode Mathematical Monospace."""
    out: list[str] = []
    for ch in text:
        code = ord(ch)
        if 0x41 <= code <= 0x5A:  # A-Z
            out.append(chr(0x1D670 + (code - 0x41)))
        elif 0x61 <= code <= 0x7A:  # a-z
            out.append(chr(0x1D68A + (code - 0x61)))
        elif 0x30 <= code <= 0x39:  # 0-9
            out.append(chr(0x1D7F6 + (code - 0x30)))
        else:
            out.append(ch)
    return "".join(out)


def next_hour_milestone(hours: int) -> int:
    """Return the active milestone target in hours (30d=720h, 100d=2400h, 365d=8760h, ...)."""
    hour_milestones = [d * 24 for d in DAY_MILESTONES]
    for m in hour_milestones:
        if hours <= m:
            return m
    # Beyond the preset list, step yearly by 365 days (8760 hours)
    year_hours = 365 * 24
    extra_years = ((hours - hour_milestones[-1]) // year_hours) + 1
    return hour_milestones[-1] + extra_years * year_hours


def discover_pairs() -> list[tuple[Path, Path]]:
    heroes = sorted(HERO_DIR.glob("*.png"))
    thumbs = sorted(THUMB_DIR.glob("*.png"))
    if not heroes or len(heroes) != len(thumbs):
        raise SystemExit(
            f"Expected matching PNG counts in {HERO_DIR} ({len(heroes)}) and {THUMB_DIR} ({len(thumbs)})."
        )
    return list(zip(heroes, thumbs))


def resolve_asset_base_url() -> str:
    custom = os.getenv("ASSET_BASE_URL", "").strip().rstrip("/")
    if custom:
        return custom
    repo = os.getenv("GITHUB_REPOSITORY", "").strip()
    ref = os.getenv("GITHUB_REF_NAME", "main").strip() or "main"
    if repo:
        return f"https://raw.githubusercontent.com/{repo}/{ref}"
    return "https://raw.githubusercontent.com/KanenRice/kitakawa-discord-widget/main"


def pick_daily_pair_index(days: int, count: int, seed_salt: int = 20261134) -> int:
    """Shuffle-bag (Fisher-Yates per cycle) with a cross-cycle novelty guard.

    Deterministic per day so hourly runs stay consistent all day, shows every
    pair once per cycle in a fresh order, and avoids repeats across cycle edges.
    """
    if count <= 1:
        return 0

    cycle, pos = divmod(days, count)
    prev_tail: list[int] = []
    bag: list[int] = []
    for c in range(cycle + 1):
        bag = list(range(count))
        rng = random.Random(seed_salt + c * 7919)
        rng.shuffle(bag)
        if prev_tail and count >= 4:
            # Ensure bag[0] isn't in the last 2 days of the previous cycle
            if bag[0] in prev_tail:
                for j in range(2, count):
                    if bag[j] not in prev_tail:
                        bag[0], bag[j] = bag[j], bag[0]
                        break
            # Also ensure bag[1] isn't the very last day of the previous cycle
            if bag[1] == prev_tail[-1]:
                for j in range(2, count):
                    if bag[j] != prev_tail[-1]:
                        bag[1], bag[j] = bag[j], bag[1]
                        break
        elif prev_tail and bag[0] == prev_tail[-1]:
            bag[0], bag[1] = bag[1], bag[0]
        prev_tail = bag[-2:]

    return bag[pos]


def build_payload(now: datetime, pair_override: int | None = None) -> tuple[dict, int, int, int, int]:
    elapsed_sec = max(0.0, (now - START_DT).total_seconds())
    total_hours = int(elapsed_sec // 3600)
    days = total_hours // 24
    target_hours = next_hour_milestone(total_hours)
    pairs = discover_pairs()

    if pair_override is not None:
        if not (1 <= pair_override <= len(pairs)):
            raise SystemExit(f"pair_override must be between 1 and {len(pairs)} (got {pair_override}).")
        pair_idx = pair_override - 1
    else:
        pair_idx = pick_daily_pair_index(days, len(pairs))

    hero_path, thumb_path = pairs[pair_idx]
    base_url = resolve_asset_base_url()
    hero_url = f"{base_url}/assets/hero/{urllib.parse.quote(hero_path.name)}"
    thumb_url = f"{base_url}/assets/thumb/{urllib.parse.quote(thumb_path.name)}"

    title = os.getenv("COUNTER_TITLE", COUNTER_TITLE)
    desc = to_monospace(DESC_TEMPLATE.format(days=days, hours=total_hours, target_hours=target_hours))
    activity_stat = to_monospace(f"{days}d")

    payload: dict = {
        "data": {
            "dynamic": [
                {"type": 1, "name": "counter_title", "value": title},
                {"type": 1, "name": "counter_desc", "value": desc},
                {"type": 1, "name": "activity_stat", "value": activity_stat},
                {"type": 2, "name": "progress_current", "value": total_hours},
                {"type": 2, "name": "progress_max", "value": target_hours},
                {"type": 3, "name": "hero_image", "value": {"url": hero_url}},
                {"type": 3, "name": "thumb_image", "value": {"url": thumb_url}},
            ]
        }
    }

    username = os.getenv("DISCORD_WIDGET_USERNAME", "").strip()
    if username:
        payload["username"] = username

    return payload, days, total_hours, target_hours, pair_idx + 1


def resolve_provider_user_id(token: str, app_id: str, user_id: str) -> str:
    """Use PROVIDER_USER_ID if set; otherwise auto-discover the existing identity via Discord API."""
    explicit = os.getenv("PROVIDER_USER_ID", "").strip()
    if explicit:
        return explicit

    lookup_url = f"https://discord.com/api/v10/users/{user_id}/application-identities/{app_id}"
    req = urllib.request.Request(
        lookup_url,
        method="GET",
        headers={
            "Authorization": f"Bot {token}",
            "User-Agent": "kitakawa-discord-widget/1.0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        identities = raw.get("identities", raw) if isinstance(raw, dict) else raw
        if isinstance(identities, list):
            for ident in identities:
                pid = ident.get("provider_issued_user_id") if isinstance(ident, dict) else None
                if pid:
                    print("Auto-discovered existing provider_issued_user_id.")
                    return str(pid)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        print(f"Identity lookup returned HTTP {exc.code} ({detail}); falling back to user_id.")

    return user_id


def push_profile(payload: dict) -> int:
    token = os.environ["DISCORD_BOT_TOKEN"].strip()
    app_id = os.environ["DISCORD_APP_ID"].strip()
    user_id = os.environ["DISCORD_USER_ID"].strip()
    provider_user_id = resolve_provider_user_id(token, app_id, user_id)

    url = (
        f"https://discord.com/api/v10/applications/{app_id}"
        f"/users/{user_id}/identities/{urllib.parse.quote(provider_user_id, safe='')}/profile"
    )
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="PATCH",
        headers={
            "Authorization": f"Bot {token}",
            "Content-Type": "application/json",
            "User-Agent": "kitakawa-discord-widget/1.0",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"Discord API error {exc.code}: {detail}") from exc


def main() -> None:
    parser = argparse.ArgumentParser(description="Update Discord profile widget via Application Identity Profile API.")
    parser.add_argument("--dry-run", action="store_true", help="Print payload without calling Discord.")
    parser.add_argument("--pair", type=int, default=None, help="Force a 1-based panel pair index (e.g. 1..8).")
    parser.add_argument(
        "--now",
        type=str,
        default=None,
        help="Override current UTC+8 timestamp (YYYY-MM-DDTHH:MM) for testing.",
    )
    args = parser.parse_args()

    if args.now:
        parsed = datetime.fromisoformat(args.now)
        now = parsed.replace(tzinfo=TZ) if parsed.tzinfo is None else parsed.astimezone(TZ)
    else:
        now = datetime.now(TZ)

    env_pair = os.getenv("PAIR_INDEX", "").strip()
    pair_override = args.pair if args.pair is not None else (int(env_pair) if env_pair else None)

    payload, days, hours, target_hours, pair_num = build_payload(now, pair_override)
    print(f"Time (UTC+8): {now.strftime('%Y-%m-%d %H:%M')} | Day {days} | Progress: {hours}/{target_hours}h | Pair: #{pair_num:02d}")

    if args.dry_run:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return

    status = push_profile(payload)
    print(f"Updated Discord widget successfully (HTTP {status}).")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
