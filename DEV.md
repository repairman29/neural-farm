# Neural Farm, Optimized for Development

Quick setup and tips for using the farm while coding.

---

## One command (recommended)

```bash
cd ~/neural-farm
./dev_farm.sh
```

- Starts Pixel (+ optional iPhone) adapters with **FARM_DEV=1** (logs completion latency).
- Starts the proxy with long timeouts (600s in `config.yaml`, 300s in `config-dev-pixel-only.yaml`) so a slow phone isn't dropped early.
- **Warms** one short request per node so the first Cursor request isn’t cold.
- Prints Cursor settings and a test `curl`.

Leave that terminal open. Use Cursor with **Base URL** `http://localhost:4000/v1`, **API Key** your farm key (`LITELLM_MASTER_KEY` in `.env`), **Model** `gpt-4o-mini`.

**Latency:** Pixel ~5–15s first reply (cold), then ~2–5s; iPhone similar. Warm-up reduces the first delay.

---

## Background mode

```bash
./dev_farm.sh --bg
```

Starts everything in the background, runs one warm-up request, then exits. Good for “start once and forget.” Logs: `tail -f /tmp/inferrlm_adapter.log /tmp/litellm.log`.

---

## Optional: .env

Create `.env` in the project root (don’t commit secrets):

```bash
# Optional overrides
IPHONE_IP=169.254.136.118
FARM_DEV=1
```

`dev_farm.sh` sources `.env` if present. Use `.iphone_ip` (one line: IP) if you prefer not to use `.env`.

---

## Timeouts (dev-friendly)

- **config.yaml:** `request_timeout: 600` and per-model `timeout: 600` so the proxy doesn’t kill long-running phone inference. `config-dev-pixel-only.yaml` (used by `dev_farm.sh` when no iPhone is set) uses 300.
- **Adapter:** `CHAT_TIMEOUT` (default 600s). Override: `CHAT_TIMEOUT=180 python3 inferrlm_adapter.py`.

---

## API key

The proxy on :4000 requires `LITELLM_MASTER_KEY` (in `.env`). `dev_farm.sh`, `start_farm.sh` and `test_farm.sh` source `farm_key.sh`, which loads it from `.env` or creates a random one on first run. To rotate it, edit `.env` and restart the farm (`pkill -f "litellm --config"; ./dev_farm.sh`), then update your clients. Running `litellm` by hand? Load `.env` first: `set -a; source .env; set +a`.

---

## Tests and CI

```bash
python3 -m pip install requests PyYAML      # all the tests need; no phones required
python3 -m unittest discover -s tests -v
```

`tests/test_farm.py` starts fake InferrLM devices and services on 127.0.0.1 and covers the adapter (JSON + simulated streaming, error codes), `health_dashboard.py` and `cluster_monitor.py`. GitHub Actions (`.github/workflows/tests.yml`) runs compile checks, these tests and `bash -n` on every PR and push to `main`. When you fix a bug in a Python tool, add a test that fails without the fix.

For a full live check with the farm running: `./test_farm.sh` (status + one completion through the proxy).

---

## Pixel-first routing

Models are listed with **Pixel** first, then iPhone. With LiteLLM's default routing (`simple-shuffle`) list order does **not** decide which node is tried first: requests are spread across both. For predictable Pixel-only dev, run without `IPHONE_IP` (or set `FARM_PIXEL_ONLY=1`) and `dev_farm.sh` uses `config-dev-pixel-only.yaml`.

---

## Quick test

```bash
./test_farm.sh
```

Runs status (Pixel/iPhone adapters + proxy) and one completion through the proxy. Or status only: `./test_farm.sh --quick`. Raw curl:

```bash
curl -s -X POST http://localhost:4000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"gpt-4o-mini","messages":[{"role":"user","content":"Hello"}],"max_tokens":20}'
```

Device IPs (e.g. Pixel `10.1.10.50:8889`) are in **.env**; see **LOCAL_DEVICE_IPS.md**.

---

## If the first request is slow

Phones load the model on first use. Either:

- Run `./dev_farm.sh` (it warms once), or  
- Run `python cluster_monitor.py --wake` after starting the farm.

After that, Cursor and other bots should see faster replies.
