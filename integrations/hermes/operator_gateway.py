"""Provision encrypted operator credentials and launch Hermes from a user service."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile


KEYS = ("DISCORD_BOT_TOKEN", "WEBHOOK_SECRET")


def credential(raw):
    value = raw.decode("utf-8").removesuffix("\n")
    if not value or value.strip() != value or not value.isprintable() or value == "INSECURE_NO_AUTH":
        raise ValueError("invalid credential")
    return value


def store(name):
    directory = (Path.home() / ".config/sica-fondt/credentials").resolve()
    if any((p / ".git").exists() for p in (directory, *directory.parents)):
        raise ValueError("credential directory is inside a checkout")
    directory.mkdir(parents=True, mode=0o700, exist_ok=True)
    raw = subprocess.check_output(["systemd-ask-password", "--echo=no", "-n", name])
    credential(raw)
    encrypted = subprocess.check_output(
        ["systemd-creds", "--user", "--with-key=host", "--name=" + name, "encrypt", "-", "-"],
        input=raw,
    )
    if not encrypted:
        raise ValueError("empty encrypted output")
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as pending:
        path = Path(pending.name)
        try:
            pending.write(encrypted)
            pending.flush()
            os.fsync(pending.fileno())
            path.replace(directory / (name + ".cred"))
        finally:
            path.unlink(missing_ok=True)


def start(gateway):
    directory = Path(os.environ["CREDENTIALS_DIRECTORY"])
    if not gateway.is_absolute() or not directory.is_absolute():
        raise ValueError("absolute paths required")
    env = os.environ.copy()
    del env["CREDENTIALS_DIRECTORY"]
    for key in KEYS:
        env[key] = credential((directory / key).read_bytes())
    os.execve(gateway, [str(gateway), "gateway", "run"], env)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("store").add_argument("name", choices=KEYS)
    commands.add_parser("run").add_argument("gateway", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if args.action == "store":
            store(args.name)
        else:
            start(args.gateway)
    except (KeyError, OSError, ValueError, subprocess.SubprocessError):
        sys.exit("Operator credential operation failed. Check the systemd user service, paths and credentials.")
