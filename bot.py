"""Ash's Mitosis scheduled Discord bot.

Features:
- Sends the configured owner a random DM every randomly selected 10–1440 minutes.
- Checks one configured channel for the standalone word 'poop' every workflow run.
- Replies in that channel with: I LOVE poop :Drool:

This script is intended to run from the existing GitHub Actions workflow.
"""

import json
import os
import random
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

API_BASE = "https://discord.com/api/v10"
STATE_FILE = Path("schedule_state.json")

MIN_MINUTES = 10
MAX_MINUTES = 24 * 60
POOP_REPLY = "I LOVE poop :Drool:"
POOP_PATTERN = re.compile(r"\bpoop\b", re.IGNORECASE)
MAX_MESSAGE_PAGES_PER_RUN = 5

# Edit this list to customize the scheduled private messages.
MESSAGES = [
      "Boo, did i scare you?",
  "no tussey today!",
  "you fuckfrick",
  ":fish:",
  "still dosnt have a SHPSTYU btw",
  "i farted",
  "YonKaGor ref",
  "Hop on blooket tower defence",
  "Will you ever hold me again? Hold me like its back then",
  "Each Butterfly's a moth that cant stand light",
  "Mio here, very queer",
  "You lesbian..!",
  "Hi ash",
  "Gotta come out to ms tussey",
  "Hows the Glorb Gang",
  "13 rotting kenny mccormicks on 3 rails with a pink background",
  "Flower Man",
  "Don't Forget",
  "Ur a toaster",
  "Slam those motherfuckers with PyMyth",
  "hop on dat geek",
  "I'd say that i hate it but that'd be a lie..",
  "Tussey today (everyone run)",
  "Wives Polycule",
  "Mitosis",
  "Wisdom, Courage, Strength",
  "Trust us with your entertainment...",
  "CHAOS CHAOS",
  "Fuckfrick i saw you pull out that white monster",
  "Dont steal lily's pants again",
  "Tickle Tung",
  "Someday, Somehow",
  "Its all yours",
  "Meowww ^^",
  "Here comes Mr. Right",
  "And i wish that i could love you, waterland",
  "Get up, get down, if your gonna come around!!",
  "Knitted Sylveon",
  "Starlight Management",
  "Canari",
  "Mio crush crush vs mio kai",
  "Seek the key, fear the lock",
  "Hooty Hoot Hoot",
  "Ms flowers lurks",
  "Mme Nettleton Sim",
  "DISTURBING THE PEACE",
  "Ominous",
  "Ash's Riptide Base",
  "Was that the bite of 87?",
  "Akinator Reminder",
  "Heist Reminder",
  "Merry Christmas",
  "Merry Sinsmas",
  "I choose people's pronouns",
  "Transphobic Tit-Licker",
  "Invtme2realm",
  "Honk1283",
  "First was fetus, now ashley, i love both of you",
  "I love girls with big fat titties i love girls with deep vaginas",
  "Hey ms randall",
  "How many of you took the bait?",
  "How many of you can relate?",
  "Good morning mr sunfish",
  "I know that you can flourish in the sea where you'll decay",
  "But the sunrise somehow washes me away",
  "@poketwo catch that little BITCH",
  "Your pretty good... For a LESBIAN"
]


def utc_now():
    return datetime.now(timezone.utc)


def load_state():
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if not isinstance(state, dict):
            raise RuntimeError("schedule_state.json must contain a JSON object.")
        return state
    except FileNotFoundError:
        return {"next_send_at": None, "last_seen_message_id": None}
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Could not parse {STATE_FILE}: {exc}") from exc


def save_state(state):
    STATE_FILE.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def discord_request(token, method, route, payload=None):
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {
        "Authorization": f"Bot {token}",
        "User-Agent": "DiscordBot (https://discord.com/developers/docs/reference, 1.0)",
    }
    if payload is not None:
        headers["Content-Type"] = "application/json"

    request = urllib.request.Request(
        API_BASE + route,
        data=body,
        method=method,
        headers=headers,
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Discord API returned HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach Discord: {exc.reason}") from exc


def send_dm(token, user_id, message):
    channel = discord_request(
        token,
        "POST",
        "/users/@me/channels",
        {"recipient_id": user_id},
    )
    channel_id = channel.get("id")
    if not channel_id:
        raise RuntimeError("Discord did not return a DM channel ID.")

    discord_request(
        token,
        "POST",
        f"/channels/{channel_id}/messages",
        {"content": message, "allowed_mentions": {"parse": []}},
    )
    print("Scheduled Discord DM sent successfully.")


def send_channel_message(token, channel_id, message):
    discord_request(
        token,
        "POST",
        f"/channels/{channel_id}/messages",
        {"content": message, "allowed_mentions": {"parse": []}},
    )


def poll_for_poop(token, state):
    """Check only POOP_CHANNEL_ID and reply once to each new matching human message."""
    channel_id = os.environ.get("POOP_CHANNEL_ID", "").strip()
    if not channel_id:
        raise RuntimeError(
            "Missing POOP_CHANNEL_ID GitHub Actions secret. Add the channel ID "
            "for #general in Settings > Secrets and variables > Actions."
        )

    last_seen = state.get("last_seen_message_id")

    # On the first run after enabling this feature, start at the newest message.
    # This avoids replying to old historical messages in #general.
    if not last_seen:
        latest = discord_request(
            token,
            "GET",
            f"/channels/{channel_id}/messages?limit=1",
        )
        if latest:
            state["last_seen_message_id"] = latest[0]["id"]
            print("Initialized #general message cursor; older messages were ignored.")
        else:
            print("#general has no messages yet; message cursor will initialize later.")
        return

    cursor = str(last_seen)
    pages_read = 0
    matches_sent = 0

    while pages_read < MAX_MESSAGE_PAGES_PER_RUN:
        query = urllib.parse.urlencode({"after": cursor, "limit": 100})
        messages = discord_request(
            token,
            "GET",
            f"/channels/{channel_id}/messages?{query}",
        )
        pages_read += 1

        if not messages:
            break

        # Discord returns a newest-first page; process messages oldest-first.
        messages = sorted(messages, key=lambda item: int(item["id"]))
        newest_in_page = cursor

        for message in messages:
            message_id = str(message.get("id", ""))
            if not message_id or int(message_id) <= int(cursor):
                continue

            author = message.get("author") or {}
            content = message.get("content") or ""

            # Ignore all bots (including Ash's Mitosis) to prevent reply loops.
            if not author.get("bot") and POOP_PATTERN.search(content):
                send_channel_message(token, channel_id, POOP_REPLY)
                matches_sent += 1
                print(f"Replied to a new matching message in #general (message ID hidden).")

            newest_in_page = message_id

        if int(newest_in_page) <= int(cursor):
            break

        cursor = newest_in_page
        state["last_seen_message_id"] = cursor

        if len(messages) < 100:
            break

    print(f"#general check complete. New matching messages answered: {matches_sent}.")
    if pages_read == MAX_MESSAGE_PAGES_PER_RUN:
        print("Reached the per-run page limit; any remaining messages will be checked next run.")


def main():
    token = os.environ.get("DISCORD_BOT_TOKEN", "").strip()
    user_id = os.environ.get("DISCORD_USER_ID", "").strip()
    if not token:
        raise RuntimeError("Missing DISCORD_BOT_TOKEN GitHub Actions secret.")

    # Manual test workflow runs send a test DM and do not advance either timer.
    if os.environ.get("TEST_NOW", "false").lower() == "true":
        if not user_id:
            raise RuntimeError("Missing DISCORD_USER_ID GitHub Actions secret.")
        send_dm(token, user_id, "Test DM: your GitHub Actions Discord bot is connected! ✅")
        return

    state = load_state()

    # Poll #general on every normal workflow run, independent of the DM timer.
    try:
        poll_for_poop(token, state)
    except Exception as exc:
        # Keep the scheduled-DM task operating even if channel polling has a problem.
        print(f"WARNING: Could not check #general for poop messages: {exc}", file=sys.stderr)

    # Preserve the existing random 10-minute to 24-hour private DM schedule.
    now = utc_now()
    next_send_text = state.get("next_send_at")

    if not next_send_text:
        delay = random.randint(MIN_MINUTES, MAX_MINUTES)
        next_time = now + timedelta(minutes=delay)
        state["next_send_at"] = next_time.isoformat()
        print(f"First scheduled private DM initialized for about {delay} minutes from now.")
    else:
        try:
            next_time = datetime.fromisoformat(next_send_text)
            if next_time.tzinfo is None:
                next_time = next_time.replace(tzinfo=timezone.utc)
        except ValueError as exc:
            raise RuntimeError(f"Invalid next_send_at value in {STATE_FILE}.") from exc

        if now >= next_time:
            if not user_id:
                raise RuntimeError("Missing DISCORD_USER_ID GitHub Actions secret.")
            if not MESSAGES:
                raise RuntimeError("Add at least one message to the MESSAGES list.")

            send_dm(token, user_id, random.choice(MESSAGES))
            delay = random.randint(MIN_MINUTES, MAX_MINUTES)
            next_time = utc_now() + timedelta(minutes=delay)
            state["next_send_at"] = next_time.isoformat()
            print(f"Next scheduled private DM set for about {delay} minutes from now.")
        else:
            remaining = max(1, int((next_time - now).total_seconds() // 60) + 1)
            print(f"Scheduled private DM is not due yet; about {remaining} minute(s) remain.")

    save_state(state)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise

