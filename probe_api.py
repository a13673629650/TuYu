import json, urllib.request, urllib.error

BASE = "http://127.0.0.1:8000"

def call(path, method="GET", body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("X-User-Token", token)
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:400]
    except Exception as e:
        return -1, str(e)

print("health", call("/api/parties/types")[0])
st, out = call("/api/auth/send-code", "POST", {"phone": "13600009650"})
print("send-code", st, json.dumps(out, ensure_ascii=False)[:300])
st, out = call("/api/parties?lng=113.6254&lat=34.7466")
print("parties", st, "count", len(out) if isinstance(out, list) else out)
if isinstance(out, list):
    for p in out[:8]:
        print("  ", p.get("id"), p.get("title"), "cap", p.get("capacity"), "joined", p.get("joined"), "mode", p.get("mode"), "status", p.get("status"))
