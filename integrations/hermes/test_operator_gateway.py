"""Credential handoff tests with ephemeral synthetic values."""
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import operator_gateway as operator


class OperatorCredentials(unittest.TestCase):
    def test_storage_and_interrupted_rotation(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(Path, "home", return_value=Path(tmp)):
            value = secrets.token_bytes(32).hex().encode()
            encrypted = secrets.token_bytes(64)
            key = operator.KEYS[0]
            with patch.object(subprocess, "check_output", side_effect=[value, encrypted]) as invoke:
                operator.store(key)
            args, kwargs = invoke.call_args
            self.assertEqual(args[0], ["systemd-creds", "--user", "--with-key=host", "--name=" + key,
                                       "encrypt", "-", "-"])
            self.assertTrue(kwargs["input"] == value)
            destination = Path(tmp) / ".config/sica-fondt/credentials" / (key + ".cred")
            self.assertTrue(destination.read_bytes() == encrypted)
            self.assertEqual(destination.stat().st_mode & 0o777, 0o600)
            with patch.object(subprocess, "check_output", side_effect=[value, OSError()]):
                with self.assertRaises(OSError):
                    operator.store(key)
            self.assertTrue(destination.read_bytes() == encrypted)

    def test_gateway_requires_both_credentials(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"CREDENTIALS_DIRECTORY": tmp}):
            paths = [Path(tmp) / name for name in operator.KEYS]
            values = [secrets.token_urlsafe(32) for _ in paths]
            paths[0].write_text(values[0])
            gateway = Path(tmp) / "hermes"
            with patch.object(os, "execve") as launch:
                with self.assertRaises(FileNotFoundError):
                    operator.start(gateway)
                paths[1].write_text("INSECURE_NO_AUTH")
                with self.assertRaises(ValueError):
                    operator.start(gateway)
                launch.assert_not_called()
                paths[1].write_text(values[1])
                operator.start(gateway)
                executable, arguments, env = launch.call_args.args
                self.assertEqual((executable, arguments), (gateway, [str(gateway), "gateway", "run"]))
                self.assertTrue([env[k] for k in operator.KEYS] == values)
                self.assertNotIn("CREDENTIALS_DIRECTORY", env)


if __name__ == "__main__":
    unittest.main()
