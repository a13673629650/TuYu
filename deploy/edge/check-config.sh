#!/bin/sh
# 网关配置预检：在临时容器里完整复刻 entrypoint.sh 的渲染逻辑，
# 只跑 nginx -t 不启动 nginx。
#
# 为什么要这一步：conf.d 放错一个字符，重启后 entrypoint 的 nginx -t 失败 → 容器退出 →
# 同机 rag / mockmate / nl2sql 一起 502。先在这里验证，再动线上网关。
set -e
SRC=/src
DST=/etc/nginx/conf.d
rm -f "$DST"/*.conf

for t in "$SRC"/*.conf.template; do
  [ -e "$t" ] || continue
  name="$(basename "$t" .conf.template)"
  cert="$(sed -n 's/^#[[:space:]]*cert-name:[[:space:]]*\([^[:space:]]*\).*/\1/p' "$t" | sed -n 1p)"
  [ -n "$cert" ] || cert="$name"
  sed -e "s|\${DOMAIN}|${name}|g" -e "s|\${CERT_NAME}|${cert}|g" "$t" > "$DST/${name}.conf"
  echo "  rendered ${name}.conf   cert=${cert}"
done

nginx -t
