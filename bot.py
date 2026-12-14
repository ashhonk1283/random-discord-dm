"""
Random Discord DM bot for GitHub Actions.

The workflow runs this script every five minutes. This script stores the next
scheduled send time in schedule_state.json; the workflow commits that file
after each run so the schedule survives between temporary GitHub runners.
"""

import json
import os
import random
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

API_BASE = "https://discord.com/api/v10"
STATE_FILE = Path("schedule_state.json")

MIN_MINUTES = 10
MAX_MINUTES = 24 * 60

# Put your messages between the quotation marks.
# Each message needs quotation marks; add a comma after each message except
# the last one. These messages are visible to anyone who can view this PUBLIC
# repository, so do not put private information here.
MESSAGES = [
    "Hey! Just checking in 👋",
    "Surprise message!",
    "A random little hello from your bot.",
    "Minecraft time!",
    "You've been randomly selected.",
    "Boo!",
    "What are you doing?",
]


def utc_now():
    return datetime.now(timezone.utc)


def load_state():
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"next_send_at": None}
    except (json.JSONDecodeError, OSError) as exc:
        raise RuntimeError(f"Could not read {STATE_FILE}: {exc}") from exc


def save_state(state):
    STATE_FILE.write_text(
        json.dumps(state, indent=2) + "\n",
        encoding="utf-8",
    )


def discord_request(token, method, route, payload=None):
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        API_BASE + route,
        data=body,
        method=method,
        headers={
            "Authorization": f"Bot {token}",
            "User-Agent": "DiscordBot (https://github.com, 1.0)",
            "Content-Type": "application/json",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"Discord API returned HTTP {exc.code}: {detail}"
        ) from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach Discord: {exc.reason}") from exc


def send_dm(message):
    token = os.environ.get("DISCORD_BOT_TOKEN")
    user_id = os.environ.get("DISCORD_USER_ID")

    if not token or not user_id:
        raise RuntimeError(
            "Missing GitHub Actions secrets. Add DISCORD_BOT_TOKEN "
            "and DISCORD_USER_ID in Settings > Secrets and variables > Actions."
        )

    # Open (or retrieve) a DM channel with the one configured recipient.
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
        {"content": message},
    )
    print("Discord DM sent successfully.")


def main():
    if os.environ.get("TEST_NOW", "").lower() == "true":
        send_dm("Test DM: your GitHub Actions Discord bot is connected! ✅")
        return

    state = load_state()
    now = utc_now()
    next_send_text = state.get("next_send_at")

    # First run: choose and save the first random send time.
    if not next_send_text:
        delay = random.randint(MIN_MINUTES, MAX_MINUTES)
        next_time = now + timedelta(minutes=delay)
        state["next_send_at"] = next_time.isoformat()
        save_state(state)
        print(f"First random DM scheduled in {delay} minutes.")
        return

    try:
        next_time = datetime.fromisoformat(next_send_text)
        if next_time.tzinfo is None:
            next_time = next_time.replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise RuntimeError(
            f"Invalid next_send_at value in {STATE_FILE}: {next_send_text}"
        ) from exc

    if now < next_time:
        remaining = int((next_time - now).total_seconds() // 60) + 1
        print(f"Not time yet. About {remaining} minute(s) remain.")
        return

    if not MESSAGES:
        raise RuntimeError("Add at least one message to the MESSAGES list.")

    message = random.choice(MESSAGES)
    send_dm(message)

    delay = random.randint(MIN_MINUTES, MAX_MINUTES)
    next_time = utc_now() + timedelta(minutes=delay)
    state["next_send_at"] = next_time.isoformat()
    save_state(state)
    print(f"Next random DM scheduled in {delay} minutes.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise
