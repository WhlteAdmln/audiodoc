# Operations guide

This document describes a conservative, single-service deployment. Adapt paths, addresses, resource caps, and network policy to the actual host. Test changes before applying them to the working service.

## Production deployment

This section is the canonical production-deployment guide. The files under `deploy/` are templates, not drop-in configurations, except `deploy/audiodoc.service.example`, which only points to `audiodoc service install`. The examples assume machine A (the client) uses WireGuard address `10.8.0.2` and machine B (audiodoc and the LLM) uses `10.8.0.1`; backend TCP `8000`, LLM TCP `8080`, and WireGuard UDP `51820` are examples only. Replace every address, path, username, resource limit, certificate path, and allowed SSH source address before use. No real secret is included in the templates.

### Dedicated service account and filesystem

The example installs the release and virtual environment under `/opt/audiodoc`, owned by root, with read access for the `audiodoc` service group. Copy the reviewed release, virtual environment, model directory, and protected `.env` before applying ownership changes:

```bash
sudo useradd --system --home /opt/audiodoc --shell /usr/sbin/nologin audiodoc
sudo mkdir -p /opt/audiodoc/tmp
sudo chown -R root:audiodoc /opt/audiodoc
sudo chmod -R g-w,o-rwx /opt/audiodoc
sudo chown audiodoc:audiodoc /opt/audiodoc/tmp
sudo chmod 700 /opt/audiodoc/tmp
sudo chown root:audiodoc /opt/audiodoc/.env
sudo chmod 640 /opt/audiodoc/.env
```

The service account can read code, the virtual environment, model files, and `.env`, but cannot modify them. It can write only to `tmp/`. Check ownership and modes after copying files: recursive commands can affect more files than intended when run from the wrong directory. For a manually managed single-user service, use `chmod 600 .env` instead.

### systemd service

The canonical unit is rendered by `audiodoc service install`; `deploy/audiodoc.service.example` is only a pointer to this command, not a unit. The unit starts audiodoc with the Python interpreter that ran `service install` (`python -m audiodoc run`), so it works for a release virtual environment, pipx, or a wheel install alike; run `service install` again after moving the installation. Without `--system`, `service install` renders a per-user unit (`--user`, the default) and writes it to `~/.config/systemd/user/audiodoc.service`; `--system` writes the hardened unit to `/etc/systemd/system/`. Neither mode enables or starts the service. An existing unit is not overwritten without `--force`. The hardened system unit sets `ProtectHome=true`; when `AUDIODOC_HOME` or the Python installation lies under `/home`, `/root`, or `/run/user`, it uses `ProtectHome=tmpfs` instead and binds only those paths read-only. The `audiodoc` service account must be able to read the release and `.env`, and write to `tmp/`. When `BACKEND_TEMP_DIR` in `.env` lies outside `tmp/`, `/tmp` and `/var/tmp`, the system unit also adds it to `ReadWritePaths`: create that directory for the `audiodoc` account before the start, and run `service install --system --force` again after changing `BACKEND_TEMP_DIR`. The system unit sets `HF_HOME` to its own cache directory, `/var/cache/audiodoc/huggingface` (`CacheDirectory=audiodoc`); a `HF_HOME` in `.env` overrides it. The system unit allows network access only to the private subnet and loopback, so it cannot download the model: provision the model before the first start as described in [Whisper model and offline startup](#3-whisper-model-and-offline-startup). `service install --force` saves the replaced unit as `audiodoc.service.bak` and overwrites an older backup.

Preview and install the hardened unit:

```bash
AUDIODOC_HOME=/opt/audiodoc /opt/audiodoc/.venv/bin/audiodoc service install --system --print
sudo env AUDIODOC_HOME=/opt/audiodoc /opt/audiodoc/.venv/bin/audiodoc service install --system
```

The install command does not reload systemd, enable, or start the service. Review the generated unit, then run the following commands deliberately:

```bash
sudo systemd-analyze verify /etc/systemd/system/audiodoc.service
sudo systemctl daemon-reload
sudo systemctl enable --now audiodoc.service
sudo systemctl status audiodoc.service
sudo journalctl -u audiodoc.service -n 100 --no-pager
```

The hardened unit denies network access except the configured private subnet and loopback. The unit sets `IPAddressAllow=10.8.0.0/24 127.0.0.1`, `MemoryHigh=10G`, and `MemoryMax=12G`; `service install` has no option to change them. To use other values, add a drop-in with `sudo systemctl edit audiodoc.service`, which `service install --force` does not overwrite; an empty `IPAddressAllow=` line in the drop-in resets the list before the new entries. `IPAddressDeny` and `IPAddressAllow` require a compatible Linux/systemd/cgroup environment. For NVIDIA GPU inference, review whether a narrow `DeviceAllow=` and `PrivateDevices=false` are required.

### UFW firewall

The [example UFW script](../deploy/ufw-rules.sh.example) sets incoming traffic to deny and outgoing traffic to allow, permits backend and LLM ports only from the client's VPN address, and permits SSH only from an explicit administrator address. With WireGuard, it can also permit UDP `51820` only from the client's public endpoint.

**Before running the script:** establish a second SSH session or console access, set `ADMIN_SSH_IP`, and verify the source address. A wrong rule can lock you out. Review the script before using `sudo`:

```bash
sed -n '1,200p' deploy/ufw-rules.sh.example
ADMIN_SSH_IP=203.0.113.25 CLIENT_VPN_IP=10.8.0.2 sudo -E sh deploy/ufw-rules.sh.example
sudo ufw status verbose
```

For WireGuard, also set `CLIENT_WG_PUBLIC_IP` to the client machine's public source address. If that address changes, update the firewall rule deliberately. The deprecated names `BOT_VPN_IP` and `BOT_WG_PUBLIC_IP` are still read when the new variables are unset, and the script prints a warning for each of them.

### WireGuard

Generate a different private/public key pair on each machine. On each host:

```bash
umask 077
wg genkey | tee privatekey | wg pubkey > publickey
```

Place each private key only in that host's protected `/etc/wireguard/wg0.conf`, replacing the matching placeholder in the corresponding template (`deploy/wireguard-backend.conf.example` on B, `deploy/wireguard-client.conf.example` on A). Exchange only public keys. Set the backend's public endpoint in the client peer configuration, then secure and start the final config:

```bash
sudo chown root:root /etc/wireguard/wg0.conf
sudo chmod 600 /etc/wireguard/wg0.conf
sudo wg-quick up wg0
sudo systemctl enable wg-quick@wg0
sudo wg show
```

The WireGuard UDP port must be reachable from the client endpoint. Keep backend TCP ports `8000` and `8080` private to the VPN. The client's backend URL uses `http://10.8.0.1:8000`; the LLM URL uses `http://10.8.0.1:8080`.

### nginx HTTPS alternative

Use `deploy/nginx.conf.example` only when choosing TLS termination instead of WireGuard. Set the real DNS name, certificate paths, and source-IP allow-list. Keep Uvicorn bound to `127.0.0.1:8000`; do not also expose port `8000` to the network. Do not disable certificate validation in the client. If the client supplies `X-Request-ID`, nginx forwards it; otherwise nginx supplies its own request ID for the backend.

### Integrity baseline

After installing a trusted release, create a baseline outside the writable service tree:

```bash
cd /opt/audiodoc
sudo find .venv/lib/python3.*/site-packages/audiodoc -type f -name '*.py' -exec sha256sum {} + | sudo tee /root/audiodoc.baseline.sha256 >/dev/null
```

Check it periodically:

```bash
cd /opt/audiodoc
sudo sha256sum -c --quiet /root/audiodoc.baseline.sha256
```

Recreate the baseline only after a reviewed deployment or update. Do not overwrite it automatically after a failed integrity check.

### Secret handling

Use different, randomly generated keys for Whisper and documents. Never put private keys or application keys into example files, archives, command-line options, or logs. For the backend `.env`, use mode `640` with ownership `root:audiodoc` in this service template; use `600` when only the owning service/admin account needs access. Keep the client and backend values synchronized and use the rotation procedure in [Connecting a client](connecting-a-client.md#5-rotate-keys-without-an-authentication-gap). Review the [security checklist](security-checklist.md) before production activation.

## Docker and Compose

`compose.yaml` runs the image `ghcr.io/whlteadmln/audiodoc:latest`, which CI publishes from `main` (set `AUDIODOC_IMAGE` to use another image), or builds it from `Dockerfile` with `--build`. The container runs as a non-root user with a read-only root filesystem, no capabilities, and a 1 GiB in-memory `/tmp` that holds the multipart uploads in flight and the working files of OCR and DjVu extraction; its contents count towards the memory limit of the container. Its state lives in the `audiodoc_data` volume mounted at `/data`: the key file `/data/.env`, the model cache `/data/models`, and the temporary directory `/data/tmp`.

The container reads its settings from two files:

- `./.env` next to `compose.yaml` is required by Compose, which passes its values into the container environment. Copy `.env.example` to `.env` and set the non-secret settings there. The entrypoint removes `AUDIODOC_AUDIO_KEY` and `AUDIODOC_DOCUMENT_KEY` from the environment, so keys in `./.env` are ignored. The same file sets the Compose variables `AUDIODOC_PUBLISH_ADDRESS` (default `127.0.0.1`), `AUDIODOC_PUBLISH_PORT` (default `8000`), `AUDIODOC_CPU_LIMIT` (default `2.0`), and `AUDIODOC_MEMORY_LIMIT` (default `8G`).
- `/data/.env` in the volume holds the API keys and is created by `audiodoc init`. `audiodoc run` loads it without overriding a variable that is already set, so the settings from `./.env` take precedence over the other values in it.

First start:

```bash
cp .env.example .env
docker compose run --rm audiodoc init
docker compose run --rm audiodoc pair --url http://10.8.0.1:8000
docker compose up -d
docker compose ps
docker compose logs -f audiodoc
```

`pair` prints the base URL and the keys from `/data/.env` as labeled values; pass `--url` with the address the client uses, because `init` records the loopback address. Without `WHISPER_MODEL_PATH`, the first start downloads the model into `/data/models`. To serve clients over the VPN, set `AUDIODOC_PUBLISH_ADDRESS` to the private address, for example `10.8.0.1`. Docker writes its own firewall rules for published ports, which UFW rules do not restrict, so publish only on a private or loopback address.

For NVIDIA GPUs, add `compose.cuda.yaml`, which builds the image locally on the NVIDIA CUDA runtime base (no `cuda` image is published; `AUDIODOC_CUDA_IMAGE` sets the local tag) and sets `WHISPER_DEVICE=cuda` and `WHISPER_COMPUTE_TYPE=float16`; the host needs the NVIDIA Container Toolkit:

```bash
docker compose -f compose.yaml -f compose.cuda.yaml up -d --build
```

## 1. Operating-system dependencies

Install the system packages required by the document extraction engines. On Debian/Ubuntu:

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip tesseract-ocr tesseract-ocr-rus tesseract-ocr-eng djvulibre-bin
```

Tesseract language data must include `rus` and `eng` when those languages are expected. DjVu support requires DjVuLibre tools. Keep OS packages updated through the host's normal security-update process.

## 2. Environment file and permissions

Keep the application `.env` readable only by the account that needs it. For a manually managed service user:

```bash
chmod 600 .env
```

For the dedicated system-service layout, use the ownership and file modes in [Production deployment](#production-deployment) (`root:audiodoc`, mode `640`). The application sets `umask(077)` and creates its configured temp directory with restrictive permissions. The temp directory should be writable only by the service account (`chmod 700`).

Keep `AUDIODOC_AUDIO_KEY` and `AUDIODOC_DOCUMENT_KEY` different, long, and random. A host that needs only one engine sets `AUDIODOC_ENGINES` to `transcription` or `document`: the other engine does not start, its key is not required, and `audiodoc doctor` skips its checks, so a document-only host needs no Whisper model and a transcription-only host needs no Tesseract or DjVuLibre. Do not enable `ALLOW_UNAUTHENTICATED` on a server. Configuration names, defaults, and examples are listed in [the configuration reference](configuration.md).

## 3. Whisper model and offline startup

Without `WHISPER_MODEL_PATH`, a manual start, the user-level unit, and the Docker container download the selected Whisper model at its pinned revision on the first start. The hardened system unit cannot reach the internet, so it needs a model provisioned in advance. On such a host, or any host without unrestricted internet access, download or copy the model during a controlled preparation step, set `WHISPER_MODEL_PATH` to the local model directory, and set `WHISPER_OFFLINE=true` after confirming the files are present.

For example, the relevant `.env` settings may look like:

```ini
WHISPER_MODEL_PATH=/opt/audiodoc/models/whisper-small
WHISPER_OFFLINE=true
```

`audiodoc model download --name small --dir /opt/audiodoc/models/whisper-small` downloads a supported model at the revision pinned in the release, so two installations of the same release get the same model files. `audiodoc doctor` reports the model name and revision of the configured model; a model downloaded by an older release or placed by hand is reported as an unknown revision and still passes the check.

The model directory must be readable by the service account. Do not set offline mode before the model files have been provisioned. For CPU deployments, start with `WHISPER_DEVICE=cpu` and `WHISPER_COMPUTE_TYPE=int8`; tune thread count and model size after observing actual load. GPU settings depend on the installed CUDA runtime and available device memory.

## 4. Start and stop

For a user-level systemd service:

```bash
systemctl --user daemon-reload
systemctl --user enable --now audiodoc.service
systemctl --user status audiodoc.service
```

To inspect logs and stop or restart it:

```bash
journalctl --user -u audiodoc.service -n 100 --no-pager
systemctl --user restart audiodoc.service
systemctl --user stop audiodoc.service
```

A user unit starts at boot and keeps running after its user logs out only when lingering is enabled for that user: `sudo loginctl enable-linger "$USER"`. For the system-wide unit installed using the production guide, use `sudo systemctl` instead of `systemctl --user`. Do not run two audiodoc instances against the same temp directory or port. When starting manually for development, run the command from the application environment and bind to loopback unless the network layout explicitly requires a private interface:

```bash
audiodoc run --host 127.0.0.1 --port 8000
```

The release installer supports reviewing the installer before execution. Do not pipe an unreviewed remote script directly into a shell:

```bash
curl -fsSLo install.sh https://raw.githubusercontent.com/WhlteAdmln/audiodoc/main/install.sh
less install.sh
sh install.sh --help
```

The installer installs the release wheel. It downloads `SHA256SUMS`, the wheel and `constraints.txt` from the GitHub Release, requires all three, and stops without installing when an asset is missing or a SHA-256 checksum does not match. It installs the dependencies from `constraints.txt` with `pip install --require-hashes`, then the wheel with `--no-deps`, and stops when `pip check` finds a missing dependency. For production hardening with a dedicated system account and system-wide systemd unit, use [Production deployment](#production-deployment) above.

## 5. Health and readiness

`GET /health` is a liveness check and does not require authentication. It reports whether the application is running and whether the Whisper model is loaded. `GET /ready` checks document-processing dependencies and does not require authentication either; it reveals the installed OCR languages and native tools, so keep it on the private network like the rest of the API:

```bash
curl -i http://127.0.0.1:8000/health
curl -i http://127.0.0.1:8000/ready
```

The application loads the Whisper model during startup, before it accepts requests; if the model cannot be loaded, the startup fails. With the transcription engine disabled no model is loaded, and `/health` and `/ready` leave out the fields of a disabled engine. A readiness failure for OCR or DJVU usually means a system package or language-data package is missing. Keep `/docs` and `/openapi.json` disabled in production unless there is a specific operational reason to expose them (`ENABLE_DOCS=false` by default).

## 6. Logs and request tracing

For a system service, inspect recent logs with:

```bash
sudo journalctl -u audiodoc.service -n 100 --no-pager
sudo journalctl -u audiodoc.service -f
```

For a user service, use `journalctl --user -u audiodoc.service`. Set `LOG_LEVEL=INFO` for normal operations; use `DEBUG` only during a controlled investigation, then return to `INFO` or a less verbose level.

The service accepts `X-Request-ID` and includes the request identifier in its logs and response headers. Pass the same identifier through the client/proxy chain when possible. Avoid logging Authorization headers, API keys, full document contents, or private uploaded files. Redact secrets before sharing diagnostic output.

## 7. Troubleshooting

| Symptom | Checks |
| --- | --- |
| Service does not start | Check `.env` syntax and permissions, the selected Python environment, `journalctl`, and whether the port is already occupied. |
| Startup fails while loading the model | The model loads before the service accepts requests, so the service exits instead of serving without it. Check `journalctl`, model provisioning, `WHISPER_MODEL_PATH`, disk space, network access for the first download, and whether offline mode was enabled before the model was present. |
| `/ready` reports a missing OCR language | Install the matching Tesseract language package and verify `tesseract --list-langs`. |
| DJVU extraction fails | Install DjVuLibre and verify `djvused` and `ddjvu` are available on `PATH`. |
| Requests return `401` | Check that the endpoint uses the correct key: audio key for `/transcribe`, document key for `/process-document`. `/health` and `/ready` require no key. |
| Requests return `413` | Check the endpoint's configured upload limit and the reverse proxy's body-size limit. |
| Requests return `503` | The engine of the endpoint is disabled by `AUDIODOC_ENGINES` (`engine_disabled`), the bounded work queue is full (`server_busy`), or a document needs a system tool (Tesseract or DjVuLibre) that is missing (`dependency_missing`); `/ready` shows missing tools. For `server_busy`, inspect logs and retry after the advertised `Retry-After` interval; `engine_disabled` and `dependency_missing` have no `Retry-After`, and a retry fails until the engine is enabled or the tool is installed. |
| Requests time out | Check CPU/GPU contention, queue wait, OCR input size, and client/proxy deadlines before increasing limits. |

## 8. Dependency maintenance

- Install OS security updates regularly, especially Tesseract, DjVuLibre, and image libraries.
- For Python dependency updates, create a new virtual environment from the reviewed lock file, run unit and integration tests, switch the service only after tests pass, and retain the old environment for rollback.
- Run `pip-audit -r requirements-lock.txt` periodically on a machine with package-index access. Review the findings; do not blindly upgrade parser libraries directly on production.
- After changing the deployed code, regenerate the integrity baseline described in [Production deployment](#production-deployment) and verify it periodically.

## 9. Upgrade

Read the changelog of the new release first. After any upgrade, check `/health`, `/ready`, and `audiodoc doctor`, then one representative audio and document request from the client host.

### Installer installation

`install.sh --upgrade` refuses to run while the user or system `audiodoc.service` is active, so stop the service first:

```bash
systemctl --user stop audiodoc.service
sh install.sh --upgrade
systemctl --user start audiodoc.service
```

The installer builds the new virtual environment next to the old one, checks it with `audiodoc doctor --offline`, and only then replaces `.venv`; when a step fails, the old environment stays in place. It keeps `.env`, `models/`, `tmp/`, and the systemd unit, and does not start the service. It deletes the previous environment after a successful switch, so copy `.venv` first (for example `cp -a .venv .venv.backup`) to keep it for a [rollback](#10-safe-rollback). Set `AUDIODOC_HOME` for an installation outside `~/audiodoc`.

The unit keeps pointing at `.venv`, so it needs no change to start the new release. A new release can render a different unit: compare `audiodoc service install --print` with the user unit the installer created, replace it with `audiodoc service install --force` when it differs, and run `systemctl --user daemon-reload`. For the [production layout](#production-deployment), check ownership and modes again and regenerate the integrity baseline.

### Docker and Compose

```bash
docker compose pull
docker compose up -d
```

For a locally built image, run `docker compose up -d --build` instead. The `audiodoc_data` volume keeps `/data/.env` and the model.

## 10. Safe rollback

Keep the previous release, virtual environment, and service definition available until the upgraded service is verified. To roll back, stop the service, restore the prior application files and unit definition from the backup, verify `.env` ownership and permissions, reload systemd, and restart the prior unit. Do not restore a stale `.env` over a newer one without checking key rotations and configuration changes.

After rollback, check `/health`, `/ready`, and one representative audio and document request from the client host. Preserve the failed release and its logs for diagnosis; do not delete the only copy before identifying the cause.
