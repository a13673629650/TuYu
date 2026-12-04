# ============================================================
# 图遇后端镜像
#
# 基础镜像用 3.12-slim（不是 3.13）：服务器上已缓存 python:3.12-slim，
# 且该机器访问 Docker Hub 不通（registry-1.docker.io 超时），
# 写 3.13 会导致 build 阶段卡在 pull → 部署不了。
# 需要升级 Python 时，先在服务器 docker pull 好新 tag 再改这里。
# ============================================================
FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Shanghai

# 依赖层单独放前面：只改业务代码时不会重装依赖
#
# 用阿里云镜像源，不走官方 pypi.org：
# 这台服务器到 pypi.org 的索引请求会偶发超时（表现为
# "Could not find a version that satisfies the requirement uvicorn==0.34.0
#  (from versions: none)"——不是版本不存在，是索引根本没拿到）。
# mirrors.aliyun.com 在服务器上实测稳定，也顺带快很多。
COPY requirements.txt .
RUN pip install --no-cache-dir --timeout 90 --retries 5 \
        -i https://mirrors.aliyun.com/pypi/simple/ \
        --trusted-host mirrors.aliyun.com \
        -r requirements.txt

COPY . .

EXPOSE 8000

# 单进程足够：实时状态在进程内（wsmanager 的连接表），
# 起多 worker 会让不同用户落到不同进程、互相收不到广播。
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
