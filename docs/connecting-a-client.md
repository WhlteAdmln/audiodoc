# Connecting a client to audiodoc

audiodoc is a standalone HTTP service. Any client that follows [the HTTP API](api.md) can send it audio for transcription and documents for text extraction. This guide covers the server side of a connection: the base URL, the keys, the network and key rotation. The names of the client's own settings, its timeouts and its own limits are described in the client's documentation; for example, the Telegram bot `bot-obormot` describes its settings in its [configuration guide](https://github.com/WhlteAdmln/bot-obormot#connecting-to-audiodoc).

Related documentation: [audiodoc API](api.md), [configuration reference](configuration.md), [production deployment](operations.md#production-deployment).

## 1. Connection values

A client needs three values from audiodoc:

| Value | audiodoc setting | Notes |
| --- | --- | --- |
| Base URL | `AUDIODOC_HOST`, `AUDIODOC_PORT` | Base URL only, for example `http://10.8.0.1:8000`; the client adds `/transcribe` or `/process-document` |
| Audio key | `AUDIODOC_AUDIO_KEY` | Sent as `Authorization: Bearer <key>` to `/transcribe` |
| Document key | `AUDIODOC_DOCUMENT_KEY` | Sent as `Authorization: Bearer <key>` to `/process-document`; differs from the audio key |

Each key setting accepts several comma-separated keys, so a client can switch to a new key while the old one is still accepted (see [key rotation](#5-rotate-keys-without-an-authentication-gap)). The upload field, the response fields and the error codes are described in [the API reference](api.md).

`GET /health` and `GET /ready` are unauthenticated; `/ready` reveals the installed OCR languages and native tools, so keep the service on the private network. Keep the two keys different. In production, keep `ALLOW_UNAUTHENTICATED=false`.

### Generate connection values with `audiodoc pair`

On the backend host, after setting both backend keys in its `.env`, run:

```bash
audiodoc pair
```

The command prints three labeled values: `Base URL`, `Audio key` and `Document key`. Copy them into the matching settings of the client. During a key rotation it prints only the newest key of each list. By default, the URL is derived from `AUDIODOC_HOST` and `AUDIODOC_PORT`. To use a VPN address or HTTPS hostname, override the base URL:

```bash
audiodoc pair --url http://10.8.0.1:8000
```

Both backend keys must be configured. The output contains secrets: transfer it to the client host through a protected channel and do not paste it into tickets, logs, or shared terminal recordings. The URL must not include `/transcribe` or `/process-document`.

## 2. Server limits

| Limit | audiodoc | Notes |
| --- | ---: | --- |
| Uploaded file size | Audio 25 MiB; document 50 MiB | A larger upload returns `413` |
| Audio duration | 600 s | Longer audio returns `400` with `audio_too_long` |
| Extracted text | Up to 2,000,000 characters | A client can lower it per request with the `max_characters` multipart field |
| Document processing deadline | 180 s | Queue waiting is not part of the deadline, so the client's request timeout should be longer |
| Waiting queue | 4 waiting transcription jobs; 4 waiting document jobs | A full queue returns `503` with `Retry-After: 30` |
| Active document processing | 2 workers | CPU, RAM, disk, and OCR cost determine throughput |
| Active transcription | 1 worker by default | Whisper can compete with other services on the host for CPU/GPU resources |

A client that passes the text to a model with a smaller input limit should send `max_characters`: this reduces extraction work on audiodoc as well.

## 3. Choose a network layout

### Scenario 1 — client and audiodoc on one machine

This is the simplest setup for a local test. Run audiodoc and the client on the same host.

`$AUDIODOC_HOME/.env`:

```ini
AUDIODOC_AUDIO_KEY=REPLACE_WITH_RANDOM_KEY_1
AUDIODOC_DOCUMENT_KEY=REPLACE_WITH_RANDOM_KEY_2
ALLOW_UNAUTHENTICATED=false
```

Replace the two key placeholders with different random values. Start audiodoc from its project root:

```bash
audiodoc run --host 127.0.0.1 --port 8000
```

The client uses the base URL `http://127.0.0.1:8000` and the same two key values.

### Scenario 2 — two machines over WireGuard (recommended layout)

The deployment examples use machine A (client) at `10.8.0.2` and machine B (audiodoc, and optionally an LLM server) at `10.8.0.1`. These are examples; replace them if your WireGuard addresses differ.

On machine B, bind audiodoc to its private VPN address:

```bash
audiodoc run --host 10.8.0.1 --port 8000
```

Allow inbound TCP port `8000` (audiodoc), and `8080` when machine B also runs an LLM server, only from the client's VPN address `10.8.0.2`. Review [Production deployment](operations.md#production-deployment) and `deploy/ufw-rules.sh.example` before applying firewall changes. Do not expose the services to the public internet.

The client on machine A uses the base URL `http://10.8.0.1:8000` and the same two key values as `$AUDIODOC_HOME/.env` on machine B. Plain HTTP inside WireGuard is acceptable because the VPN tunnel encrypts traffic between the peers.

### Scenario 3 — HTTPS through nginx instead of WireGuard

Keep Uvicorn bound to loopback on machine B and let nginx terminate TLS. Configure the nginx source-IP allow-list for the client host and use a certificate trusted by the client's operating system and runtime. The client uses an HTTPS base URL, for example `https://backend.example.internal`, with the same Bearer keys as configured in audiodoc. Do not disable certificate verification in the client.

### Resource note

Whisper can compete with other services on machine B, such as an LLM server, for CPU, RAM, and GPU memory. audiodoc defaults to CPU inference (`WHISPER_DEVICE=cpu`). If you move Whisper to a GPU, account for the VRAM needs of the other services and tune the systemd resource controls in the deployment guide.

## 4. Verify the connection

Run these commands from machine A (the client host), not only from machine B. That verifies routing and firewall rules as well as the services. The examples below assume the WireGuard scenario; replace the host for your layout.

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
  http://10.8.0.1:8000/process-document
```

1. Transcription. Use a short valid `.ogg` file and expect `text`, `language`, and `duration`:

```bash
curl -fsS \
  -H "Authorization: Bearer ${AUDIODOC_AUDIO_KEY}" \
  -F "file=@voice.ogg" \
  http://10.8.0.1:8000/transcribe
```

Finally, send a short audio file and a small `.txt` document through the client itself. Successful direct `curl` requests do not replace this end-to-end check.

## 5. Rotate keys without an authentication gap

The audiodoc API accepts multiple comma-separated active keys. Rotate each endpoint key independently:

1. In `$AUDIODOC_HOME/.env`, set the endpoint key to `OLD_KEY,NEW_KEY`, then restart audiodoc. Both keys are accepted during the transition.
2. Switch every client to `NEW_KEY` as its documentation describes.
3. After confirming requests succeed, remove `OLD_KEY` from audiodoc's `.env` and restart audiodoc again.

Do not combine the Whisper and document keys; they protect different endpoints.

## 6. Troubleshooting

| Symptom | Likely cause | What to check |
| --- | --- | --- |
| Client cannot connect to the service | Wrong host/port, service stopped, firewall blocks traffic, or Uvicorn listens only on loopback | Call `/health` from machine A; inspect `ss -tlnp` and UFW rules on B |
| HTTP `404` with `not_found` | The client's base URL contains an endpoint path, so the client requests a path that does not exist | Use the base URL without `/transcribe` or `/process-document` |
| HTTP `401` | Key mismatch or wrong key group | Compare the client's audio key with `AUDIODOC_AUDIO_KEY`, and its document key with `AUDIODOC_DOCUMENT_KEY` without sharing secret values |
| HTTP `503` | A bounded work queue is full, or a system tool that the document needs (Tesseract or DjVuLibre) is missing | For a full queue, check `Retry-After` and service logs, then reduce load or tune queue limits carefully; for a missing tool, check `/ready` on machine B and install the tool |
| HTTP `413` | Upload exceeds the server limit | Check audiodoc's 25/50 MiB endpoint limits |
| HTTP `400` for audio | Audio is invalid or longer than the configured server limit | audiodoc defaults to 600 seconds (`MAX_AUDIO_DURATION`) |
| HTTP `504` or client timeout | Document deadline (`processing_timeout`), transcription deadline (`transcription_timeout`, set by `WHISPER_TIMEOUT`) or client timeout elapsed; queue wait may contribute | Inspect backend logs and load before increasing timeouts |
| First startup appears slow | Whisper model is being downloaded or loaded | Pre-download a model, set `WHISPER_MODEL_PATH`, and use `WHISPER_OFFLINE=true` when ready |

For endpoint details and status codes, see [the API reference](api.md). For host hardening and network setup, see [Production deployment](operations.md#production-deployment).
