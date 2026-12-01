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
outbound replies, and restoring E3 context into cognition require further
integration. The adapter does not enable tools or start a gateway.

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
