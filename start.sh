#!/usr/bin/env bash
# Usage: ./start.sh            run in the foreground
#        ./start.sh pm2        run under PM2
#        ./start.sh systemd    print systemd install commands
set -euo pipefail
cd "$(dirname "$0")"

# 1) Python environment
if [ ! -x .venv/bin/python ]; then
  echo ">> creating virtualenv"
  python3 -m venv .venv
fi
.venv/bin/pip install -q --disable-pip-version-check -r requirements.txt

# 2) .env: copy from the example if missing and generate secrets
if [ ! -f .env ]; then
  cp .env.example .env
  echo ">> created .env"
fi
setval() { # setval KEY VALUE  (replace the line or append it)
  .venv/bin/python - "$1" "$2" <<'PY'
import re, sys
k, v = sys.argv[1], sys.argv[2]
s = open(".env", encoding="utf-8").read()
line = f"{k}={v}"
s = re.sub(rf"^{k}=.*$", lambda m: line, s, flags=re.M) if re.search(rf"^{k}=", s, re.M) else s + "\n" + line + "\n"
open(".env", "w", encoding="utf-8").write(s)
PY
}
getval() { grep -E "^$1=" .env | head -1 | cut -d= -f2-; }

if [ -z "$(getval SECRET_KEY)" ]; then
  setval SECRET_KEY "$(.venv/bin/python -c 'import secrets;print(secrets.token_hex(32))')"
fi
PW="$(getval ADMIN_PASSWORD)"
if [ -z "$PW" ] || [ "$PW" = "change-me-please" ]; then
  NEWPW="$(.venv/bin/python -c 'import secrets;print(secrets.token_urlsafe(12))')"
  setval ADMIN_PASSWORD "$NEWPW"
  echo "=============================================="
  echo " Generated admin password (saved in .env):"
  echo "   $NEWPW"
  echo "=============================================="
fi
chmod 600 .env
mkdir -p data/logos

HOST="$(getval HOST)"; HOST="${HOST:-127.0.0.1}"
PORT="$(getval PORT)"; PORT="${PORT:-8000}"
CMD=".venv/bin/python -m uvicorn app.main:app --host $HOST --port $PORT --proxy-headers --forwarded-allow-ips=127.0.0.1"

case "${1:-}" in
  pm2)
    command -v pm2 >/dev/null || { echo "PM2 is not installed: npm i -g pm2"; exit 1; }
    pm2 delete qr-review >/dev/null 2>&1 || true
    pm2 start "$(pwd)/.venv/bin/python" --name qr-review --cwd "$(pwd)" -- \
      -m uvicorn app.main:app --host "$HOST" --port "$PORT" --proxy-headers --forwarded-allow-ips=127.0.0.1
    pm2 save
    echo ">> running on http://$HOST:$PORT  (to start on boot: pm2 startup)"
    ;;
  systemd)
    cat <<UNIT
sudo tee /etc/systemd/system/qr-review.service >/dev/null <<'EOF2'
[Unit]
Description=QR Review
After=network.target

[Service]
User=$(id -un)
WorkingDirectory=$(pwd)
ExecStart=$(pwd)/$CMD
Restart=always
RestartSec=3
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
EOF2
sudo systemctl daemon-reload && sudo systemctl enable --now qr-review
UNIT
    ;;
  *)
    echo ">> running on http://$HOST:$PORT"
    exec $CMD
    ;;
esac
