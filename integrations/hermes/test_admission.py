"""Interoperate with the upstream Hermes shell hook test runner and compiled D1."""
from pathlib import Path
import shlex
import sqlite3
import sys
import tempfile

from agent.shell_hooks import ShellHookSpec, run_once


def exercise(screen, database):
    hook = Path(__file__).with_name("admission.py").resolve()
    spec = ShellHookSpec("post_gateway_admission", shlex.join(
        [sys.executable, str(hook), str(database), str(screen)]
    ))
    source = dict(platform="discord", scope_id="1", chat_type="channel", chat_id="2", user_id="3")

    def deliver(message, text, origin=source):
        result = run_once(spec, dict(platform=origin["platform"], session_key="hermes-session",
                                     source=origin, message_id=message, text=text))
        assert not result["error"] and not result["timed_out"], result
        return result["returncode"]

    words = "Drawing checked.\r\n二 🐟"
    assert deliver("4", words) == 0
    assert deliver("4", words) == 0
    assert deliver("5", "execute") != 0
    assert deliver("5", "é" * 2049) != 0
    assert deliver("5", "é" * 2048) == 0
    assert deliver("6", "oops", {**source, "user_id": None}) != 0
    assert deliver("4", "another room", {**source, "thread_id": "8"}) == 0
    from gateway.platforms.webhook import WebhookAdapter
    from gateway.config import PlatformConfig
    adapter = WebhookAdapter(PlatformConfig(enabled=True))
    for route in ("events", "other"):
        origin = adapter._admission_source(route, None, "delivery:4").to_dict()
        assert deliver("delivery:4", "notice", origin) == 0
        assert deliver("delivery:4", "notice", origin) == 0
    assert deliver("bad", "execute", origin) != 0
    assert deliver("bad", "notice", {**origin, "user_id": "3"}) != 0
    # A missing executable must leave E3 unchanged.
    spec.command = shlex.join([sys.executable, str(hook), str(database), str(screen) + ".absent"])
    assert deliver("7", "unavailable") != 0
    with sqlite3.connect(database) as db:
        rows = db.execute("SELECT scope,id,speaker,provenance,body FROM conversation_exchange "
                          "ORDER BY rowid").fetchall()
    assert len(rows) == 5 and rows[0][1:] == ("4", "3", "User_Input", words), rows
    assert rows[1][1:] == ("5", "3", "User_Input", "é" * 2048)
    assert rows[3][0] != rows[4][0] and rows[3][0] != rows[0][0]
    assert rows[3][1:] == ("delivery:4", "webhook:events", "User_Input", "notice")
    assert rows[2][0] != rows[0][0] and rows[2][4] == "another room"


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        exercise(Path(sys.argv[1]).resolve(), Path(tmp) / "context.sqlite")
    print("Hermes / Ada / E3 admission tests passed")
