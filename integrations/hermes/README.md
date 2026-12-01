# Hermes gateway text admission

The upstream is [NousResearch/hermes-agent at 220d1ec](https://github.com/NousResearch/hermes-agent/tree/220d1ece2d506c49f1986bd94cdacb8250e7f860).
The Discord and webhook adapter uses the upstream `post_gateway_admission` shell hook.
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
and outbound replies require further integration. The optional Discord
recall plugin below uses the same D1 screen for remembered text. The adapter does not enable tools or start a gateway.

## Inbound webhooks

The same post-admission hook accepts Hermes webhook events. Hermes authenticates
the HTTP request and renders the route's prompt. D1 screens that text before E3
stores it. E3 uses the routed profile, the gateway's route identity and its
opaque per-delivery chat ID. Retries with the same delivery ID and content
reuse the checkpoint. Each new delivery has its own room, following Hermes's
webhook session semantics. The checkpoint records the route as the speaker.

Add the following to the operator's Hermes profile configuration outside the
checkout. It accepts the `text` field at `POST /webhooks/context`. The
signing key comes from the operator service. Keep the existing post-admission
hook configured. For external delivery, forward this loopback listener through
the operator's HTTPS endpoint.

```yaml
platforms:
  webhook:
    enabled: true
    extra:
      host: 127.0.0.1
      port: 8644
      routes:
        context:
          signature: generic
          prompt: "{text}"
          toolsets: []
          deliver: log
```

For the generic V2 protocol, send a decimal Unix timestamp in
`X-Webhook-Timestamp` and the hex HMAC-SHA256 of the timestamp, a period
and the exact HTTP body bytes in `X-Webhook-Signature-V2`. Reuse a stable
`X-Request-ID` when retrying. The route also supports signed Standard Webhooks
through Hermes. Headers, signing keys and raw request bodies are outside the
checkpoint. Gateway acceptance and successful E3 persistence are separate
outcomes with this upstream hook.

## Operator credentials on Linux

Use a systemd user manager with user-scoped encrypted credentials (systemd 256+
with the host credential key available). Under the operator account, run:

```sh
python3 integrations/hermes/operator_gateway.py store DISCORD_BOT_TOKEN
python3 integrations/hermes/operator_gateway.py store WEBHOOK_SECRET
```

Each command prompts with echo disabled and atomically replaces a host-encrypted
credential under `~/.config/sica-fondt/credentials/`. Enter a dedicated random
signing key for the webhook. Provision the sender with that same signing key
through its secret store. Use a single-profile Hermes home outside Git, with
the operator's Discord access settings and no other copies of these keys.

Use these settings in the operator's systemd user service. Replace the two
absolute install paths with the SICA checkout and installed Hermes executable.
When applying as a drop-in, the empty ExecStart clears the previous command.

```ini
[Service]
UMask=0077
LimitCORE=0
LoadCredentialEncrypted=DISCORD_BOT_TOKEN:%h/.config/sica-fondt/credentials/DISCORD_BOT_TOKEN.cred
LoadCredentialEncrypted=WEBHOOK_SECRET:%h/.config/sica-fondt/credentials/WEBHOOK_SECRET.cred
ExecStart=
ExecStart=/usr/bin/python3 /path/to/sica/integrations/hermes/operator_gateway.py run /path/to/hermes
```

Run `systemctl --user daemon-reload` after installing the unit settings.
Start the service under the operator account. Use separate dedicated signing keys when adding routes for independent senders. On service activation, systemd
opens the encrypted credentials for the service lifetime. The launcher supplies
both values through the environment expected by Hermes. The gateway and code
running with its OS privileges are inside the credential trust boundary. The
SICA hook strips both values and the credential-directory variable from its Ada
and Tcl child processes. To rotate a key, update the provider, repeat the masked
store command and restart the service. Keep active credential files, runtime
databases, and Hermes profile configuration outside the checkout.

## Resume a Discord conversation

The optional `sica-recall` plugin returns E3 memory to the user-message context
of a Discord gateway turn when Hermes reports an empty prior conversation
history. This supports a new Hermes session returning to a familiar room. The
checkpoint hook above must have admitted the current message. Webhook rooms
currently support checkpointing only.

Rebuild `screen_hermes_text` with the command above. From the SICA checkout,
link the plugin into the operator's Hermes profile and enable it:

```sh
mkdir -p "${HERMES_HOME:-$HOME/.hermes}/plugins"
ln -s "$PWD/integrations/hermes/sica-recall" "${HERMES_HOME:-$HOME/.hermes}/plugins/sica-recall"
hermes plugins enable sica-recall
```

Merge these settings into that profile's configuration, using the same
database and Ada binary configured for the admission hook:

```yaml
plugins:
  entries:
    sica-recall:
      settings:
        database: /private/path/context.sqlite
        screen: /path/to/sica/build/hermes/screen_hermes_text
```

The plugin reads the gateway's task-local platform, session, guild or DM,
thread/chat, actor and delivery ID. The reader opens SQLite read-only and
requires that exact actor and delivery at the current room revision. When
delivery or route information is missing, the turn has a parent session,
the gateway has already admitted a newer message, or the read or screen fails,
Hermes receives no E3 context. Existing Hermes conversation history takes
precedence on warm turns.

The reader considers eight active items (unfinished work first) and eight
earlier exchanges (newest first for selection, chronological for presentation).
Each item includes the attributed reading and its supporting exchange. Complete
records share a 4096-byte UTF-8 budget with the header and an omission notice.
The Ada executable screens the final bytes under the Memory_Recall tag before
Hermes sees them. The current inbound exchange already travels on the ordinary
turn path. The plugin performs no database writes.

Run the cold-turn fixture with the same upstream environment used for admission:

```sh
PYTHONPATH=/path/to/hermes-agent /path/to/hermes-venv/bin/python \
  integrations/hermes/test_recall.py "$PWD/build/hermes/screen_hermes_text"
```

The fixture installs the plugin in a temporary profile, seeds attributed room
history, binds a gateway turn, and exercises the upstream pre-inference context
collector. It checks old evidence, delayed turns, wrong actors and rooms,
packet size, missing bindings and D1 rejection without calling a model.
