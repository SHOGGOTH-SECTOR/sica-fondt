"""Restore E3 context using the active Hermes gateway turn."""
import logging
import os
from pathlib import Path
import re
import subprocess

from gateway.session_context import bound_session_env
from hermes_cli.profiles import get_active_profile_name


READER = Path(__file__).resolve().with_name("resume.tcl")
LOG = logging.getLogger(__name__)


def register(ctx):
    def recall(*, platform, session_id, is_first_turn, parent_session_id="", **kwargs):
        if platform != "discord" or not is_first_turn or parent_session_id or not session_id:
            return None

        def bound(field):
            return bound_session_env("HERMES_SESSION_" + field)

        if bound("PLATFORM") != platform or bound("ID") != session_id or not bound("KEY"):
            return None
        if bound_session_env("HERMES_CRON_SESSION"):
            return None
        profile = get_active_profile_name()
        if not profile or bound("PROFILE") not in ("", profile):
            return None
        chat_type = bound("CHAT_TYPE")
        if chat_type not in ("dm", "group", "channel", "thread"):
            return None
        server = "dm" if chat_type == "dm" else bound("SCOPE_ID")
        room = bound("THREAD_ID") or bound("CHAT_ID")
        actor, delivery = bound("ACTOR_ID"), bound("MESSAGE_ID")
        ids = [room, actor, delivery]
        if chat_type != "dm":
            ids.append(server)
        if not all(re.fullmatch(r"[1-9][0-9]{0,19}", field) for field in ids):
            return None

        try:
            database = Path(ctx.get_config("database", default=""))
            screen = Path(ctx.get_config("screen", default=""))
            if not database.is_absolute() or not screen.is_absolute():
                raise ValueError("missing recall paths")
            # Use the same gateway credential exclusions as the checkpoint writer.
            excluded = {"DISCORD_BOT_TOKEN", "WEBHOOK_SECRET", "CREDENTIALS_DIRECTORY"}
            env = {k: v for k, v in os.environ.items() if k not in excluded}
            packet = subprocess.run(
                ["tclsh", READER, database, profile, server, room, actor, delivery],
                capture_output=True, stdin=subprocess.DEVNULL, env=env, timeout=3, check=True,
            ).stdout
            if not packet:
                return None
            if len(packet) > 4096:
                raise ValueError("oversize recall")
            subprocess.run([screen, "--recall"], input=packet, env=env, capture_output=True,
                           timeout=3, check=True)
            return {"context": packet.decode("utf-8")}
        except (OSError, ValueError, TypeError, subprocess.SubprocessError):
            LOG.warning("SICA omitted conversation memory: recall unavailable or rejected")
            return None

    ctx.register_hook("pre_llm_call", recall)
