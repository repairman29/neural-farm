# shellcheck shell=bash
# Sourced by dev_farm.sh, start_farm.sh and test_farm.sh (not run directly).
#
# LiteLLM's proxy refuses to start without a master key, and without one any
# client (including anyone holding your ngrok URL) could use the farm. This
# loads LITELLM_MASTER_KEY from the environment / .env, or creates a random one
# in .env on first run. Clients use it as their API key.
if [ -z "${LITELLM_MASTER_KEY:-}" ]; then
  LITELLM_MASTER_KEY="sk-farm-$(python3 -c 'import secrets; print(secrets.token_hex(24))')"
  touch .env
  chmod 600 .env 2>/dev/null || true
  # Start on a fresh line in case .env does not end with a newline.
  { [ -s .env ] && [ -n "$(tail -c1 .env)" ] && echo; echo "LITELLM_MASTER_KEY=${LITELLM_MASTER_KEY}"; } >> .env
  echo "Created a farm API key in .env (LITELLM_MASTER_KEY). Use it as the API key in Cursor and other clients."
fi
export LITELLM_MASTER_KEY
