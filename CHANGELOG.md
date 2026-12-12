# Changelog

## December 2026: proxy key, streaming fixes, tests ([PR #2](https://github.com/repairman29/neural-farm/pull/2))

### Upgrading an existing install

1. Pull and reinstall deps (the minimum versions went up):
   ```bash
   git pull
   source .venv/bin/activate   # if you use the project venv
   python3 -m pip install -U -r requirements.txt
   ```
2. Restart the farm so the proxy picks up the new config:
   ```bash
   pkill -f inferrlm_adapter; pkill -f "litellm --config"; ./dev_farm.sh
   ```
   On first run it prints `Created a farm API key in .env (LITELLM_MASTER_KEY)`.
3. Show the key: `grep LITELLM_MASTER_KEY .env`
4. Put that value in as the **API key** in Cursor and every other client (scripts, bots, JARVIS).
   The old shared `sk-local-farm` is now rejected with **401**.

Want a fixed key instead? Set `LITELLM_MASTER_KEY=...` in `.env` yourself before starting. Use a long random value, not a guessable one.

### Changed
- **The proxy requires an API key.** All three configs set
  `general_settings.master_key: os.environ/LITELLM_MASTER_KEY`. `farm_key.sh` (sourced by
  `dev_farm.sh`, `start_farm.sh`, `test_farm.sh`) loads it from `.env` or writes a random
  `sk-farm-...` key there on first run (file mode 600). Current LiteLLM refuses to start without
  a key. Before this, anyone with your ngrok URL could use the farm.
- **Dependency minimums** raised to exclude published vulnerabilities:
  `litellm[proxy]>=1.97.0`, `requests>=2.33.0`, `PyYAML>=6.0.1`.
- `.chump-locks/` (local tool lock files) is no longer tracked.

### Fixed
- **Streaming hung** (`"stream": true`): the adapter kept the connection open after the reply,
  so clients waited until timeout. The adapter is single-threaded, so it also blocked every
  other request meanwhile.
- **Streaming through LiteLLM failed** ("Stream ended before a finish_reason was received"): the
  adapter now ends each stream with a `finish_reason: "stop"` chunk.
- **`./farm dashboard` always showed every service as down.**
- **`cluster_monitor.py` crashed** on an empty or invalid config and mangled hosts whose
  names start with `v1`.
- Adapter: malformed JSON bodies get **400** instead of 502. The device is always asked for a
  complete (non-streamed) reply, and replies in `{"message": {"content": ...}}` form are
  accepted as well as `{"response": ...}`.

### Added
- `tests/test_farm.py`: offline regression tests (no phones needed; fake devices on
  127.0.0.1). Run: `python3 -m unittest discover -s tests -v`
- CI: `.github/workflows/tests.yml` runs compile checks, the tests and `bash -n` on every PR
  and push to `main` (Python 3.10, 3.12, 3.13).
