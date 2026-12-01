# Hermes gateway text admission

The upstream is [NousResearch/hermes-agent at 220d1ec](https://github.com/NousResearch/hermes-agent/tree/220d1ece2d506c49f1986bd94cdacb8250e7f860).
The Discord adapter uses the upstream `post_gateway_admission` shell hook.
Hermes supplies the routed profile, source and delivery ID after gateway
authorization. The adapter submits the text as UTF-8 bytes to an Ada executable.
The executable assigns User_Input and calls Trust_Boundary.Check_Message.
Only success permits the Tcl writer to checkpoint the same bytes in E3.

The E3 server key is the Tcl list of discord, profile and guild ID (dm for
direct messages). The room is the thread, prospective auto-thread, or chat ID
in that order. The Discord speaker and delivery IDs come from the gateway.
Each checkpoint carries one exchange and an empty change list. Duplicate
deliveries use E3's existing replay check. Empty text is skipped. An absent
speaker, delivery ID, required guild ID, failed screen or body over 4096 bytes
produces no checkpoint. The adapter stores text only.

## Build and exercise

From the SICA checkout on Linux with GNAT, Tcl 8.6 and libsqlite3-tcl installed:

```sh
mkdir -p build/hermes
gnatmake -D build/hermes -Icore/src/trust -gnat2022 -gnatec=core/gnat.adc \
  -o "$PWD/build/hermes/screen_hermes_text" integrations/hermes/screen_hermes_text.adb
```

Use the upstream Hermes Python environment with its source on PYTHONPATH to
run the integration fixture. It invokes the serializer and subprocess runner
used by `hermes hooks test` and checks persisted SQLite rows.

```sh
PYTHONPATH=/path/to/hermes-agent /path/to/hermes-venv/bin/python \
  integrations/hermes/test_admission.py "$PWD/build/hermes/screen_hermes_text"
```

For an opted-in profile, place the following hook in its Hermes configuration,
substituting the absolute checkout and database paths. Use a private existing
directory for the database and approve the hook through Hermes.

```yaml
hooks:
  post_gateway_admission:
    - command: 'python3 "/path/to/sica/integrations/hermes/admission.py" "/private/path/context.sqlite" "/path/to/sica/build/hermes/screen_hermes_text"'
      timeout: 15
```

This hook observes admitted gateway traffic. Hermes continues its own turn
when the checkpoint fails. The one-shot Ada process uses D1's content check.
A persistent inbound rate guard, screening the entire inference path,
outbound replies, and restoring E3 context into cognition require further
integration. The adapter does not enable tools or start a gateway.
