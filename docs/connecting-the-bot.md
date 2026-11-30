# Connecting the Telegram bot to audiodoc

This guide connects `bot-obormot` to `audiodoc`. The bot sends audio and documents to audiodoc over HTTP; text chat goes directly from the bot to the OpenAI-compatible LLM server. Image, GIF, sticker, and video handling remains in the bot.

Related documentation: [audiodoc API](api.md), [configuration reference](configuration.md), [production deployment](operations.md#production-deployment), [bot repository](https://github.com/WhlteAdmln/bot-obormot), and the bot's [configuration guide](https://github.com/WhlteAdmln/bot-obormot#connecting-to-audiodoc).

## 1. Components and request flow

```text
Telegram
   |
   v
bot-obormot (machine A)
   |-- text ------------------------> LLM server: POST /v1/chat/completions
   |-- voice/audio, multipart file -> audiodoc: POST /transcribe
   |-- document, multipart file ----> audiodoc: POST /process-document
   |
   +-- conversation history -------> local SQLite

Machine B normally hosts both audiodoc and the LLM server.
```

The bot builds endpoint paths from `AUDIODOC_URL`. Set this to the base URL only (for example, `http://10.8.0.1:8000`), without `/transcribe` or `/process-document`.

## 2. Settings correspondence

| Purpose | `bot-obormot` | `audiodoc` | Notes |
| --- | --- | --- | --- |
| Base URL | `AUDIODOC_URL` | `AUDIODOC_HOST`, `AUDIODOC_PORT` | Base URL only; the bot adds endpoint paths |
| Transcription key | `AUDIODOC_AUDIO_KEY` | `AUDIODOC_AUDIO_KEY` | Values must match |
| Document key | `AUDIODOC_DOCUMENT_KEY` | `AUDIODOC_DOCUMENT_KEY` | Values must match and differ from the audio key |
| Request timeouts | `AUDIODOC_AUDIO_TIMEOUT`, `AUDIODOC_DOCUMENT_TIMEOUT` | — | Seconds; bot settings only |
| Key rotation | One active key | Comma-separated accepted keys | Enables overlap during rotation |
| Upload field | `file` | `file` | `multipart/form-data` |
| Transcription response | Reads `text` | `{text, language, duration}` | All three fields are part of the response contract |
| Document response | Validates `format`, `text`, `characters`; handles `truncated` | `{format, text, characters, truncated}` | `truncated=true` is reported to the user as an oversized document |

`GET /health` and `GET /ready` are unauthenticated; `/ready` reveals the installed OCR languages and native tools, so keep the service on the private network. `POST /process-document` uses `AUDIODOC_DOCUMENT_KEY`; `POST /transcribe` uses `AUDIODOC_AUDIO_KEY`. Keep the two keys different. In production, keep `ALLOW_UNAUTHENTICATED=false`.

### Generate bot settings with `audiodoc pair`

On the backend host, after setting both backend keys in its `.env`, run:

```bash
audiodoc pair
```

The command prints three labeled values: `Base URL`, `Audio key` and `Document key`. Copy them into the bot's `AUDIODOC_URL`, `AUDIODOC_AUDIO_KEY` and `AUDIODOC_DOCUMENT_KEY`. During a key rotation it prints only the newest key of each list. By default, the URL is derived from `AUDIODOC_HOST` and `AUDIODOC_PORT`. To use a VPN address or HTTPS hostname, override the base URL:

```bash
audiodoc pair --url http://10.8.0.1:8000
```

Both backend keys must be configured. The output contains secrets: transfer it to the bot host through a protected channel and do not paste it into tickets, logs, or shared terminal recordings. The URL must not include `/transcribe` or `/process-document`.

## 3. Effective limits

| Limit | Bot | audiodoc | Effective behavior |
| --- | ---: | ---: | --- |
| Uploaded file size | 20 MiB | Audio 25 MiB; document 50 MiB | The bot's 20 MiB limit is stricter for both upload types |
| Audio duration | 300 s | 600 s | The bot rejects audio over 5 minutes before sending it |
| Text passed to the LLM | 12,288 characters | Up to 2,000,000 characters by default | The bot asks audiodoc for at most 11,264 characters, reserving 1,024 for labels, filename, and caption |
| Request timeout | Audio 180 s; document 300 s | Document processing deadline 180 s | Queue waiting is also part of the bot's request time; tune for your load |
| Waiting queue | — | 4 waiting transcription jobs; 4 waiting document jobs | A full queue returns `503` with `Retry-After: 30` |
| Active document processing | — | 2 workers | CPU, RAM, disk, and OCR cost determine throughput |
| Active transcription | — | 1 worker by default | Whisper can compete with the LLM for CPU/GPU resources |

The bot sends the document `max_characters=11264` multipart field. This reduces extraction work on audiodoc and leaves room for the bot's document label, filename, and an optional Telegram caption. Do not raise this value beyond the bot's input limit without changing and testing the bot's own validation.

## 4. Choose a network layout

### Scenario 1 — both services on one machine

This is the simplest setup for a local test. Run audiodoc, the LLM server, and the bot on the same host.

`$AUDIODOC_HOME/.env`:

```ini
AUDIODOC_AUDIO_KEY=REPLACE_WITH_RANDOM_KEY_1
AUDIODOC_DOCUMENT_KEY=REPLACE_WITH_RANDOM_KEY_2
ALLOW_UNAUTHENTICATED=false
```

Start audiodoc from its project root:

```bash
audiodoc run --host 127.0.0.1 --port 8000
```

`bot-obormot/.env`:

```ini
LLM_BASE_URL=http://127.0.0.1:8080/v1
AUDIODOC_URL=http://127.0.0.1:8000
AUDIODOC_AUDIO_KEY=REPLACE_WITH_RANDOM_KEY_1
AUDIODOC_DOCUMENT_KEY=REPLACE_WITH_RANDOM_KEY_2
```

Replace the two key placeholders with different random values. The corresponding values in the bot and audiodoc must match.

### Scenario 2 — two machines over WireGuard (recommended layout)

The deployment examples use machine A (bot) at `10.8.0.2` and machine B (audiodoc plus LLM) at `10.8.0.1`. These are examples; replace them if your WireGuard addresses differ.

On machine B, bind audiodoc to its private VPN address:

```bash
audiodoc run --host 10.8.0.1 --port 8000
```

Allow inbound TCP ports `8000` (audiodoc) and `8080` (LLM) only from the bot's VPN address `10.8.0.2`. Review [Production deployment](operations.md#production-deployment) and `deploy/ufw-rules.sh.example` before applying firewall changes. Do not expose either service to the public internet.

`bot-obormot/.env` on machine A:

```ini
LLM_BASE_URL=http://10.8.0.1:8080/v1
AUDIODOC_URL=http://10.8.0.1:8000
AUDIODOC_AUDIO_KEY=REPLACE_WITH_RANDOM_KEY_1
AUDIODOC_DOCUMENT_KEY=REPLACE_WITH_RANDOM_KEY_2
```

Use the same two key values in `$AUDIODOC_HOME/.env` on machine B. Plain HTTP inside WireGuard is acceptable because the VPN tunnel encrypts traffic between the peers.

### Scenario 3 — HTTPS through nginx instead of WireGuard

Keep Uvicorn bound to loopback on machine B and let nginx terminate TLS. Configure the nginx source-IP allow-list for the bot host and use a certificate trusted by the bot's operating system/Python environment.

```ini
AUDIODOC_URL=https://backend.example.internal
```

Keep the same matching Bearer keys as configured in audiodoc. Do not disable certificate verification in the bot. The LLM server must also use a protected channel or private network; do not expose it directly to the internet.

### Resource note

The LLM and Whisper can compete for CPU, RAM, and GPU memory when they share machine B. audiodoc defaults to CPU inference (`WHISPER_DEVICE=cpu`). If you move Whisper to a GPU, account for the LLM's VRAM needs and tune the systemd resource controls in the deployment guide.

## 5. Verify the connection

Run these commands from machine A (the bot host), not only from machine B. That verifies routing and firewall rules as well as the services. The examples below assume the WireGuard scenario; replace the host for your layout.

Set keys in the current shell for the test session. Do not paste real keys into tickets, logs, or shared terminal recordings:

```bash
export AUDIODOC_DOCUMENT_KEY='your-document-key'
export AUDIODOC_AUDIO_KEY='your-audio-key'
```

1. Liveness, no key required. After the model loads, expect `loaded: true`:

```bash
curl -fsS http://10.8.0.1:8000/health
```

1. Document dependencies, no key required. Expect booleans and installed language codes:

```bash
curl -fsS http://10.8.0.1:8000/ready
```

1. Document extraction. Expect `format`, `text`, `characters`, and `truncated`:

```bash
echo 'Example document text.' > /tmp/audiodoc-sample.txt
curl -fsS \
  -H "Authorization: Bearer ${AUDIODOC_DOCUMENT_KEY}" \
  -F "file=@/tmp/audiodoc-sample.txt" \
  -F "max_characters=11264" \
  http://10.8.0.1:8000/process-document
```

1. Transcription. Use a short valid `.ogg` file and expect `text`, `language`, and `duration`:

```bash
curl -fsS \
  -H "Authorization: Bearer ${AUDIODOC_AUDIO_KEY}" \
  -F "file=@voice.ogg" \
  http://10.8.0.1:8000/transcribe
```

Finally, send a short voice message and a small `.txt` document to the Telegram bot. Successful direct `curl` requests do not replace this end-to-end check.

## 6. Rotate keys without an authentication gap

The audiodoc API accepts multiple comma-separated active keys. Rotate each endpoint key independently:

1. In `$AUDIODOC_HOME/.env`, set the endpoint key to `OLD_KEY,NEW_KEY`, then restart audiodoc. Both keys are accepted during the transition.
2. Update the matching key in the bot's `.env`, then restart the bot.
3. After confirming requests succeed, remove `OLD_KEY` from audiodoc's `.env` and restart audiodoc again.

Do not combine the Whisper and document keys; they protect different endpoints.

## 7. Troubleshooting

| Symptom | Likely cause | What to check |
| --- | --- | --- |
| Bot cannot connect to the service | Wrong host/port, service stopped, firewall blocks traffic, or Uvicorn listens only on loopback | Call `/health` from machine A; inspect `ss -tlnp` and UFW rules on B |
| HTTP `404` | `AUDIODOC_URL` contains an endpoint path, so the bot requests a path that does not exist | Set `AUDIODOC_URL` to the base URL without `/transcribe` or `/process-document`; the bot adds the path itself |
| HTTP `401` | Key mismatch or wrong key group | Compare the bot's audio key with `AUDIODOC_AUDIO_KEY`, and its document key with `AUDIODOC_DOCUMENT_KEY` without sharing secret values |
| HTTP `503` | A bounded work queue is full, or a system tool that the document needs (Tesseract or DjVuLibre) is missing | For a full queue, check `Retry-After` and service logs, then reduce load or tune queue limits carefully; for a missing tool, check `/ready` on machine B and install the tool |
| HTTP `413` | Upload exceeds the bot or server limit | Check the 20 MiB bot limit and audiodoc's 25/50 MiB endpoint limits |
| HTTP `400` for audio | Audio is invalid or longer than the configured server limit | The bot currently rejects audio over 300 seconds; audiodoc defaults to 600 seconds |
| HTTP `504` or bot timeout | Document deadline or client timeout elapsed; queue wait may contribute | Inspect backend logs and load before increasing timeouts |
| First startup appears slow | Whisper model is being downloaded or loaded | Pre-download a model, set `WHISPER_MODEL_PATH`, and use `WHISPER_OFFLINE=true` when ready |

For endpoint details and status codes, see [the API reference](api.md). For host hardening and network setup, see [Production deployment](operations.md#production-deployment).
