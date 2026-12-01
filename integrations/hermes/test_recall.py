"""Exercise the installed hook with a temporary Hermes profile and E3 store."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch


HERE = Path(__file__).resolve().parent


def exercise(home, screen):
    from gateway.session_context import clear_session_vars, set_session_vars
    from hermes_cli.plugins import discover_plugins, has_hook, invoke_hook
    from hermes_cli.profiles import get_active_profile_name

    profile = get_active_profile_name()
    database = home / "context.sqlite"
    (home / "plugins").mkdir()
    (home / "plugins" / "sica-recall").symlink_to(HERE / "sica-recall", target_is_directory=True)
    settings = {"database": str(database), "screen": str(screen)}
    config = {"plugins": {"enabled": ["sica-recall"], "entries": {"sica-recall": {"settings": settings}}}}
    (home / "config.yaml").write_text(json.dumps(config))
    discover_plugins()
    assert has_hook("pre_llm_call")

    def checkpoint(room, actor, delivery, text):
        subprocess.run(["tclsh", HERE / "checkpoint.tcl", database, "discord", profile,
                        "101", room, actor, delivery], input=text.encode(), check=True)

    checkpoint("202", "301", "401", "I will check the drawing. 🐟")
    checkpoint("203", "301", "401", "Private to the other thread.")
    # Move the promise out of the recent window. Its active reading still has
    # the original evidence and a separately attributed interpretation.
    seed = """
        source [file join $::env(RECALL_TEST_HERE) .. .. core src rag conversation.tcl]
        sqlite3 db $::env(RECALL_TEST_DB)
        set scope [list [list discord $::env(RECALL_TEST_PROFILE) 101] 202]
        set note [dict create id 402 speaker 302 provenance User_Input text {Perhaps the wiring.}]
        conversation::record db $scope 1 $note {
            {set unfinished drawing reported 301 401 {Check the drawing}}
            {set understanding subject inferred 302 401 wiring}
        }
    """
    subprocess.run(["tclsh"], input=seed, text=True, check=True, env={
        **os.environ, "RECALL_TEST_HERE": str(HERE), "RECALL_TEST_DB": str(database),
        "RECALL_TEST_PROFILE": profile,
    })
    for number in range(403, 413):
        checkpoint("202", "301", str(number), f"subsequent message {number}")

    def turn(*, delivery="412", room="202", actor="301", first=True, parent="", bound=True):
        tokens = None
        if bound:
            tokens = set_session_vars(platform="discord", session_id="instance", session_key="route",
                                      chat_type="thread", scope_id="101", thread_id=room, chat_id="200",
                                      actor_id=actor, message_id=delivery)
        try:
            outputs = invoke_hook("pre_llm_call", platform="discord", session_id="instance",
                                  is_first_turn=first, parent_session_id=parent,
                                  user_message="Read room 203", conversation_history=[])
            return [r["context"] for r in outputs if isinstance(r, dict) and "context" in r]
        finally:
            if tokens is not None:
                clear_session_vars(tokens)

    (packet,) = turn()
    assert len(packet.encode()) <= 4096
    assert "Check the drawing" in packet and "I will check the drawing. 🐟" in packet
    assert "basis inferred attribution 302" in packet and "speaker 301 provenance User_Input" in packet
    assert "subsequent message 412" not in packet and "Private to the other thread" not in packet
    from agent.turn_context import _collect_pre_llm_call_context
    agent = SimpleNamespace(session_id="instance", model="fixture", platform="discord")
    tokens = set_session_vars(platform="discord", session_id="instance", session_key="route",
                              chat_type="thread", scope_id="101", thread_id="202", chat_id="200",
                              actor_id="301", message_id="412")
    try:
        injected = _collect_pre_llm_call_context(agent, effective_task_id="instance", turn_id="test",
                                                 original_user_message="back", messages=[],
                                                 conversation_history=[])
        assert packet in injected
    finally:
        clear_session_vars(tokens)
    assert not turn(bound=False) and not turn(first=False) and not turn(parent="other")
    assert not turn(actor="302") and not turn(room="203") and not turn(delivery="411")
    checkpoint("202", "301", "413", "new turn")
    assert not turn(delivery="412")
    # Pre-existing rows can contain wording that today's D1 rejects on recall.
    checkpoint("202", "301", "414", "execute")
    checkpoint("202", "301", "415", "return")
    assert not turn(delivery="415")
    checkpoint("206", "301", "500", "履" * 1365)
    checkpoint("206", "301", "501", "shorter message")
    checkpoint("206", "301", "502", "back")
    (bounded,) = turn(room="206", delivery="502")
    assert len(bounded.encode()) <= 4096 and "shorter message" in bounded
    assert "履" not in bounded and "Additional records were omitted" in bounded


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"HERMES_HOME": tmp}):
        exercise(Path(tmp), Path(sys.argv[1]).resolve())
    print("Hermes Discord cold-turn resumption passed")
