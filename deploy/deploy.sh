#!/usr/bin/env bash
#
# 服务器端部署入口（在 /opt/tuyu/deploy 下执行）
#
# 用法：
#   ./deploy.sh all       首次部署 / 整机重建：建库、建镜像、起 web、自检
#   ./deploy.sh api       只更新后端（改了 Python 代码）
#   ./deploy.sh web       只更新前端（重传了 frontend/dist）
#   ./deploy.sh seed      写入场景/拼局种子数据（幂等）
#   ./deploy.sh status    看容器状态与最近日志
#
# 设计理由：部署的风险在顺序——先起库 → 再迁移/建表 → 再切流量 → 最后断言。
# 顺序错了的表现是"部署成功但用户看到 500"，所以固化成脚本，人和救火都走同一条路。

set -Eeuo pipefail

DEPLOY_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPOSE_FILE="$DEPLOY_DIR/docker-compose.prod.yml"
ENV_FILE="${ENV_FILE:-$DEPLOY_DIR/.env}"
ROLE="${1:-}"

log()  { printf '\033[1;34m[tuyu]\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[tuyu] ! %s\033[0m\n' "$*" >&2; }
die()  { printf '\033[1;31m[tuyu] x %s\033[0m\n' "$*" >&2; exit 1; }

[ -n "$ROLE" ] || die "用法: deploy.sh all|api|web|seed|status"
[ -f "$COMPOSE_FILE" ] || die "缺少 $COMPOSE_FILE"
[ -f "$ENV_FILE" ] || die "缺少 $ENV_FILE（cp .env.example .env 后填 POSTGRES_PASSWORD / AMAP_WEB_KEY）"
command -v docker >/dev/null 2>&1 || die "服务器上没有 docker"

compose() { docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" "$@"; }

wait_healthy() {
  local name="$1" tries="${2:-40}" status
  for _ in $(seq 1 "$tries"); do
    status="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$name" 2>/dev/null || echo missing)"
    [ "$status" = healthy ] && { log "$name 就绪"; return 0; }
    [ "$status" = unhealthy ] && {
      docker logs --tail=50 "$name" || true
      die "$name 健康检查失败（日志见上）。先看日志里的异常，不要盲目重启"
    }
    sleep 2
  done
  docker logs --tail=50 "$name" || true
  die "$name 在 $((tries * 2)) 秒内没有变成 healthy（最后状态: ${status:-未知}）"
}

# 通过 web 容器打一次 /healthz：
# 验证的不只是"api 活着"，还包括 nginx 能解析到 tuyu-api、以及两条容器在同一个网络上。
assert_reverse_proxy() {
  local ok=no
  for _ in $(seq 1 15); do
    if docker exec tuyu-web wget -qO- http://127.0.0.1/healthz 2>/dev/null | grep -q '"ok"'; then
      ok=yes; break
    fi
    sleep 2
  done
  [ "$ok" = yes ] || die "web 反代 /healthz 不通：检查 default 网络、tuyu-api 是否 healthy、nginx.conf 里的上游名"
  log "web → api 反代自检通过"
}

seed() {
  log "写入种子数据（幂等：场景点 + 拼局）"
  # -i 不能省：少了它 docker exec 不会把 heredoc 喂给容器里的 python，
  # python 从空 stdin 读完直接退出 0 —— 看起来"成功"，其实一行都没执行。
  docker exec -i tuyu-api python - <<'PY' || warn "种子写入失败，站点仍可用，但地图上可能没有场景点"
import json, urllib.request
for path in ("/api/scenes/seed", "/api/parties/seed"):
    req = urllib.request.Request("http://127.0.0.1:8000" + path, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            print(path, "->", r.status, r.read()[:160].decode("utf-8", "ignore"))
    except Exception as e:
        print(path, "-> 失败:", e)
PY
}

deploy_api() {
  log "构建后端镜像（首次约 2-4 分钟：要装 asyncpg / pydantic 等）"
  compose build tuyu-api
  log "确保数据库在跑"
  compose up -d --wait tuyu-db
  log "重启 api（只动 api，不牵连 db）"
  compose up -d --no-deps tuyu-api
  wait_healthy tuyu-api 60
}

deploy_web() {
  [ -d "$DEPLOY_DIR/../frontend/dist" ] || die "缺少 ../frontend/dist：先在本地 npm run build 再上传"
  log "重建 web（挂载的 dist 已更新）"
  compose up -d --no-deps --force-recreate tuyu-web
  sleep 2
  assert_reverse_proxy
}

case "$ROLE" in
  all)
    log "整栈部署"
    compose up -d --wait tuyu-db
    deploy_api
    deploy_web
    seed
    ;;
  api)    deploy_api ;;
  web)    deploy_web ;;
  seed)   seed ;;
  status)
    compose ps
    log "最近 40 行 api 日志"
    docker logs --tail=40 tuyu-api || true
    ;;
  *) die "未知角色: $ROLE（可用: all | api | web | seed | status）" ;;
esac

log "完成。对外自检："
cat <<'TIP'
  curl -fsS https://map.dehuiai.cn/healthz
  curl -fsS https://map.dehuiai.cn/api/parties | head -c 200
TIP
