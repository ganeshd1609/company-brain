#!/usr/bin/env bash
# Use two disposable projects. Never run a destructive restore on the source.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
work=$(mktemp -d)
export APP_ENV=staging POSTGRES_PASSWORD=$(openssl rand -hex 20) NEO4J_PASSWORD=$(openssl rand -hex 20)
export BRAIN_RELEASE=stage-$(openssl rand -hex 6)
export WEB_PORT=18080 PG_BIND_PORT=15432 GRAPH_UI_PORT=17474 GRAPH_PORT=17687
export WORKFLOWS_ENABLED=true
src="brain-${BRAIN_RELEASE}"
dst="${src}-restore"
src_dc() { docker compose --env-file /dev/null -p "$src" "$@"; }
dst_dc() { docker compose --env-file /dev/null -p "$dst" -f docker-compose.yml -f "$work/restore.yml" "$@"; }
cat > "$work/restore.yml" <<'YAML'
services:
  web:
    command: ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--no-access-log"]
YAML
cleanup() {
  src_dc down -v || true
  dst_dc down -v || true
  docker image rm "company-brain:$BRAIN_RELEASE" "company-brain:$BRAIN_RELEASE-bad" >/dev/null 2>&1 || true
  rm -f "$work"/{restore.yml,before,after,keys.json,*.tar}
  rmdir "$work" || true
}
trap cleanup EXIT
src_dc up --build -d --wait --wait-timeout 300
curl --fail --silent "http://127.0.0.1:$WEB_PORT/ready"
src_dc exec -T web python -m app.pilot
src_dc exec -T web cat /tmp/pilot-keys.json > "$work/keys.json"
src_dc exec -T web rm /tmp/pilot-keys.json
PROBE_KEY=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["operator"])' "$work/keys.json")
export PROBE_KEY
src_dc exec -T web python -m app.benchmark | tail -1
src_dc exec -T -e PROBE_KEY -e SEED_PROBE=1 web python - < scripts/stage_probe.py > "$work/before"

# Test image rollback with a deliberately broken release, before any schema change.
good=$BRAIN_RELEASE
printf 'FROM company-brain:%s
CMD ["python","-c","raise SystemExit(1)"]
' "$good" |
  docker build -t "company-brain:$good-bad" -
if BRAIN_RELEASE="$good-bad" src_dc up -d --no-deps --no-build --wait --wait-timeout 30 web; then
  echo "Broken release unexpectedly passed readiness" >&2
  exit 1
fi
src_dc up -d --no-deps --no-build --wait --wait-timeout 180 web
src_dc exec -T -e PROBE_KEY web python - < scripts/stage_probe.py > "$work/before"
src_dc stop -t 90
dst_dc create --no-build
for vol in postgres_data neo4j_data review_data generated_skills; do
  docker volume inspect "${src}_$vol" "${dst}_$vol" >/dev/null
  docker run --rm -v "${src}_$vol:/snapshot:ro" alpine:3.22 tar -C /snapshot -cf - . > "$work/$vol.tar"
  docker run --rm -i -v "${dst}_$vol:/restore" alpine:3.22 tar -C /restore -xpf - < "$work/$vol.tar"
done
dst_dc up --no-build -d --wait --wait-timeout 300
dst_dc exec -T -e PROBE_KEY web python - < scripts/stage_probe.py > "$work/after"
cmp "$work/before" "$work/after"
echo "Staging, failed release rollback and isolated restore verified"
