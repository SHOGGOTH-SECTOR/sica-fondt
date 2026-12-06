"""Hermes shell hook for post_gateway_admission (Discord and webhook text to SICA E3)."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys


HERE = Path(__file__).resolve().parent


def snowflake(value):
    if not isinstance(value, str) or not re.fullmatch(r"[1-9][0-9]{0,19}", value):
        raise ValueError("expected a Discord ID")
    return value


def webhook_id(value):
    if not isinstance(value, str) or not value or len(value) > 8192 or not value.isprintable():
        raise ValueError("invalid webhook identifier")
    return value


def checkpoint(envelope, database, screen):
    if envelope["hook_event_name"] != "post_gateway_admission":
        raise ValueError("expected an admitted gateway delivery")
    event = envelope["extra"]
    platform = event["platform"]
    if platform not in ("discord", "webhook"):
        return
    source = event["source"]
    if source["platform"] != platform:
        raise ValueError("inconsistent platform")
    profile = envelope["profile"]
    if not isinstance(profile, str) or not profile:
        raise ValueError("missing routed profile")
    if platform == "discord":
        chat = snowflake(source["chat_id"])
        scope = source.get("scope_id") or source.get("guild_id")
        server = "dm" if source["chat_type"] == "dm" else snowflake(scope)
        room = snowflake(source.get("thread_id") or source.get("prospective_thread_id") or chat)
        speaker = snowflake(source["user_id"])
        message = snowflake(event["message_id"])
    else:
        if source["chat_type"] != "webhook":
            raise ValueError("expected a webhook source")
        speaker = webhook_id(source["user_id"])
        if not speaker.startswith("webhook:") or not speaker[len("webhook:"):]:
            raise ValueError("missing webhook route")
        server = speaker
        room = webhook_id(source["chat_id"])
        message = webhook_id(event["message_id"])
    body = event["text"].encode("utf-8")
    if not body:
        return
    # Hermes can pass gateway credentials to a shell hook. Neither child needs them.
    private = {"DISCORD_BOT_TOKEN", "WEBHOOK_SECRET", "CREDENTIALS_DIRECTORY"}
    child_env = {k: v for k, v in os.environ.items() if k not in private}
    subprocess.run([screen], input=body, env=child_env, check=True, timeout=3)
    subprocess.run(
        ["tclsh", HERE / "checkpoint.tcl", database, platform, profile, server, room, speaker, message],
        input=body, env=child_env, check=True, stderr=subprocess.DEVNULL, timeout=8,
    )


if __name__ == "__main__":
    try:
        os.umask(0o077)
        db, gate = sys.argv[1:]
        if not (Path(db).is_absolute() and Path(gate).is_absolute()):
            raise ValueError("expected absolute deployment paths")
        checkpoint(json.load(sys.stdin), db, gate)
    except (ValueError, KeyError, AttributeError, TypeError, OSError, subprocess.SubprocessError):
        # Diagnostics must never contain the message or the participant IDs.
        sys.exit("SICA conversation checkpoint was not accepted")
    print("{}")
