# 图遇 Tuyu Pro · 服务器部署指南

> 目标：把完整版（Vue3 前端 + FastAPI 后端 + PostgreSQL 16）部署到你的服务器，绑定域名，
> 作为比赛的可运行线上地址。多人实时聊天、场景服务全部真实可用。

---

## 架构

```
用户浏览器
   │  HTTPS
   ▼
Nginx (域名 :443)  ──静态──►  Vue3 dist/  (前端)
   │  /api  /ws 反向代理
   ▼
FastAPI (127.0.0.1:8000)  ──SQL──►  PostgreSQL 16 (127.0.0.1:5432)
   │
   └─ WebSocket 多人广播 + 场景模拟推送 + 高德 Web 服务代理
```

---

## 1. 服务器准备（Ubuntu 22.04 为例）

```bash
# 安装 Docker + Compose
curl -fsSL https://get.docker.com | sudo bash
sudo usermod -aG docker $USER   # 重新登录后生效

# 安装 Nginx + Certbot（HTTPS）
sudo apt update
sudo apt install -y nginx certbot python3-certbot-nginx git
```

---

## 2. 上传项目

```bash
# 本地（你的 Windows）：把 map-pulse-pro 传到服务器
scp -r map-pulse-pro user@你的服务器IP:/opt/

# 服务器上
cd /opt/map-pulse-pro
cp .env.example .env
nano .env    # 填入真实 Key 和数据库密码
```

`.env` 关键项：

```ini
PG_PASSWORD=换个强密码
AMAP_WEB_KEY=你的Web服务Key
AMAP_SECURITY_CODE=Web服务安全密钥
VITE_AMAP_JS_KEY=你的Web端Key
VITE_AMAP_SECURITY_CODE=Web端安全密钥
CORS_ORIGINS=https://你的域名.com
```

---

## 3. 构建前端

在**本地**构建（Node 环境在 Windows 上），把 Key 注入后 build：

```bash
cd frontend
# 把 index.html 里的 __AMAP_JS_KEY__ / __AMAP_SECURITY_CODE__ 替换为真实值
npm install
npm run build
# 把 dist/ 传到服务器 /opt/map-pulse-pro/frontend/dist
```

> 若服务器有 Node，也可直接在服务器上 build（需先注入 Key）。

---

## 4. 启动后端 + 数据库

```bash
cd /opt/map-pulse-pro
docker compose up -d --build

# 验证
curl http://127.0.0.1:8000/health     # {"status":"ok"}
curl -X POST http://127.0.0.1:8000/api/scenes/seed   # 初始化场景数据
docker compose logs -f backend         # 看日志
```

> 生产建议：把 `docker-compose.yml` 里的 `backend` 端口 `8000:8000` 改成 `127.0.0.1:8000:8000`，只允许本机访问，外部全走 Nginx。

---

## 5. Nginx 配置

创建 `/etc/nginx/sites-available/mappulse`：

```nginx
server {
    listen 80;
    server_name 你的域名.com;

    # 前端静态
    location / {
        root /opt/map-pulse-pro/frontend/dist;
        try_files $uri $uri/ /index.html;
    }

    # API 反向代理
    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    # WebSocket 反向代理（关键：Upgrade 头）
    location /ws/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_read_timeout 300s;
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/mappulse /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx

# HTTPS（自动申请证书）
sudo certbot --nginx -d 你的域名.com
```

---

## 6. 高德控制台配置（必做）

给两个 Key 都配域名白名单：

- **Web 端 Key**（JS API）：添加 `你的域名.com`
- **Web 服务 Key**：在控制台绑定服务器出口 IP（或用安全密钥）

不配白名单 → 地图白屏 / API 返回 `INVALID_USER_SCODE`。

---

## 7. 验证

浏览器打开 `https://你的域名.com/`：

- [ ] 真实高德地图显示（左下角 AutoNavi 水印）
- [ ] 9 个场景 POI 图标浮在地图上
- [ ] 卡通角色 Marker 在线
- [ ] 多开两个标签页，A 发消息 B 能实时收到
- [ ] 点「⚡ 能力清单」看到实时调用记录
- [ ] 点 POI 弹出排队/车位/详情

---

## 常用运维

```bash
# 重启
cd /opt/map-pulse-pro && docker compose restart

# 查看后端日志
docker compose logs -f backend

# 数据库备份
docker compose exec db pg_dump -U mappulse mappulse > backup.sql

# 更新代码后重新构建前端 + 重启
cd frontend && npm run build && cd .. && docker compose restart backend
```

---

## 比赛提交要点

- **线上地址**：`https://你的域名.com/`（比赛认可的自有域名）
- **能力清单文档**：`AMAP_CAPABILITY_LIST.md`（随项目附上）
- **提交前**：确认作品名、地址、能力清单一次性核对（V2 提交后不可修改）
