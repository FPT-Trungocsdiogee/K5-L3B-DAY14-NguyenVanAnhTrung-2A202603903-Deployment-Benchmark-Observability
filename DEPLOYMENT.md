# Deployment Information

## Public URL
https://agent-production-1e44db2e.up.railway.app

## Platform
Railway (deploy thư mục `06-lab-complete/`, Redis của Railway)
- Project `aithucchien_lab14`, environment `production`, region `iad`
- Service `agent`: build bằng `06-lab-complete/Dockerfile` theo `06-lab-complete/railway.toml`, healthcheck `/health`
- Service `Redis`: Redis của Railway, agent nối qua private network (`redis.railway.internal`)

## Test Commands

Đặt biến trước khi chạy (không ghi key thật vào file này):
```bash
BASE=https://agent-production-1e44db2e.up.railway.app
AGENT_API_KEY=<key đã đặt trên Railway>
```

### Health Check
```bash
curl "$BASE/health"
curl "$BASE/ready"
```
Health check result:
```text
{"status":"ok","environment":"production"}{"ready":true,"redis":"ok"}
```

### API Test (with authentication)
```bash
# Không có key → 401
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" \
  -H "Content-Type: application/json" \
  -d '{"question": "Hello"}'

# Có key → 200
curl -X POST "$BASE/ask" \
  -H "X-API-Key: $AGENT_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"question": "Hello"}'
```
Kết quả
```text
401
{"question":"Hello","answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic.","cost_usd":1.455e-05}
```

### Kết quả 4 lệnh tự kiểm CP6
```
200
200
401
200
```


## Environment Variables Set
- `AGENT_API_KEY` (secret, sinh bằng `openssl rand -hex 16`, chỉ đặt trên Railway)
- `REDIS_URL` (= `${{Redis.REDIS_URL}}`, trỏ tới Redis của Railway)
- `ENVIRONMENT=production`
- `PORT` (Railway tự cấp, `CMD` trong Dockerfile đọc `${PORT:-8000}`)

Các biến app còn đọc nhưng không đặt trên Railway, dùng giá trị mặc định trong `app/config.py`:
- `RATE_LIMIT_PER_MINUTE=10`
- `DAILY_BUDGET_USD=1.0`
- `LOG_LEVEL=INFO`

## Screenshots
- [Deployment dashboard](screenshots/dashboard.png)
- [Service running](screenshots/running.png)
- [Test results](screenshots/test.png)
