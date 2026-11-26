# Day 14 Lab - Mission Answers

## Part 1: Localhost vs Production

### Exercise 1.1: Anti-patterns found
1. Secret hardcode trong code: `OPENAI_API_KEY` và `DATABASE_URL` (kèm user/password DB) ghi thẳng vào `app.py`
2. Không có config management: `DEBUG = True`, `MAX_TOKENS = 500` cố định trong code, muốn đổi giữa các môi trường phải sửa code
3. Dùng `print()` thay vì logging chuẩn: không có log level, không có format có cấu trúc dẫn đến khó khăn trong tìm kiếm.
4. Log ra secret: `print(f"[DEBUG] Using key: {OPENAI_API_KEY}")` in API key ra stdout/log
5. Không có health check endpoint (`/health`): app crash thì platform không biết để restart
6. Port cố định `8000`, không đọc từ env var `PORT` mà Railway/Render inject
7. Bind `host="localhost"`: chỉ nhận kết nối trong máy, chạy trong container thì bên ngoài không truy cập được
8. `reload=True` luôn bật: chế độ debug/hot-reload không nên chạy ở production
9. Không xử lý graceful shutdown: không bắt `SIGTERM`, tắt đột ngột làm rớt request đang xử lý

### Exercise 1.2: Chạy basic version
Nó đã chạy, nhưng không production-ready

### Exercise 1.3: Comparison table
| Feature | Develop | Production | Why Important? |
|---------|---------|------------|----------------|
| Config | Hardcode trong code (`OPENAI_API_KEY`, `DATABASE_URL`, `DEBUG`, `MAX_TOKENS`) | Đọc từ environment variables qua `config.py` (`Settings` dataclass), có `validate()` fail fast nếu thiếu `AGENT_API_KEY` ở production | Secret không bị lộ khi push code lên Git; cùng một code chạy được ở dev/staging/production chỉ bằng cách đổi env, không cần sửa code |
| Health check | Không có | `/health` (liveness: status, uptime, version), `/ready` (readiness: trả 503 khi chưa sẵn sàng), `/metrics` | Platform (Railway, Render, K8s) gọi định kỳ để biết khi nào restart container và load balancer biết khi nào được route traffic vào |
| Logging | `print()`, còn in cả API key ra log | Structured JSON logging bằng `logging`, có log level, không log secret (chỉ log `question_length`, `client_ip`, ...) | JSON dễ parse/search trong log aggregator (Datadog, Loki, ELK); log level lọc được nhiễu; không làm lộ secret qua log |
| Shutdown | Đột ngột — không xử lý gì khi bị tắt | Graceful: `lifespan` set `is_ready = False`, chờ request đang chạy hoàn thành rồi mới tắt; bắt `SIGTERM` | Khi platform redeploy/scale down sẽ gửi SIGTERM; tắt đột ngột làm rớt request của user đang xử lý và không đóng được connection (DB, ...) |
| Host binding | `localhost` | `0.0.0.0` (từ env `HOST`) | `localhost` chỉ nhận kết nối từ trong máy, chạy trong container thì bên ngoài không truy cập được |
| Port | Cố định `8000` | Đọc từ env `PORT` | Railway/Render inject `PORT` lúc runtime; port cứng sẽ khiến app không nhận được traffic |
| Debug / reload | `reload=True`, `DEBUG = True` luôn bật | Chỉ bật khi `DEBUG=true` | Reload tốn tài nguyên và không ổn định; debug mode có thể lộ thông tin nội bộ ở production |
| Input validation | Nhận `question` qua query param, không kiểm tra | Đọc JSON body, trả 422 nếu thiếu `question` | Từ chối request sai sớm, trả lỗi rõ ràng thay vì crash hoặc gọi LLM vô ích |
| CORS | Không cấu hình | `CORSMiddleware` với `ALLOWED_ORIGINS` từ env, chỉ cho phép GET/POST | Kiểm soát domain nào được gọi API từ trình duyệt |

## Part 2: Docker

### Exercise 2.1: Dockerfile questions
1. Base image là gì?
Là phần được khai báo qua lệnh `FROM` trong Dockerfile. Phần này cung cấp môi trường tối giản để đưa các mã nguồn và gói phụ thuộc ở bước tiếp theo.
2. Working directory là gì?
Working directory là đường dẫn tới file mà ở đó code mặc định chạy trong container
3. Tại sao COPY requirements.txt trước?
Để cài đặt trước các môi trường để `app.py` có thể hoạt động. Ngoài ra layer cache có thể được tận dụng layer cache
4. CMD vs ENTRYPOINT khác nhau thế nào?

|CMD|ENTRYPOINT|
|---|---|
|Chọn môi trường để thực thi khi chạy 1 container từ image|Cho phép 1 container có thể được chọn để chạy như 1 executable file.|



### Exercise 2.3: Image size comparison
- Develop: 426 MB
- Production: 57.4 MB
- Difference: 86.5%

## Part 3: Cloud Deployment

### Exercise 3.1: Railway deployment (agent Part 6 trong `06-lab-complete/`)

- URL: <https://agent-production-1e44db2e.up.railway.app>
- Project Railway: `aithucchien_lab14` (environment `production`, region `iad`), gồm service `agent` (build từ `06-lab-complete/Dockerfile`) và `Redis`
- Screenshot: [`screenshots/dashboard.png`](screenshots/dashboard.png), [`screenshots/running.png`](screenshots/running.png), [`screenshots/test.png`](screenshots/test.png)

Các bước đã làm (README, lưu ý số 8; cần làm xong CP5 trước để `railway.toml` và Dockerfile chạy được):
```bash
npm i -g @railway/cli
railway login
# Project aithucchien_lab14 tạo sẵn trên dashboard, Redis thêm bằng `railway add --database redis`
cd 06-lab-complete
railway link --project aithucchien_lab14 --environment production
railway add --service agent      # service rỗng cho agent (prompt "Enter a variable" → Esc)
railway service agent            # chuyển link của thư mục từ Redis sang agent
export AGENT_API_KEY=$(openssl rand -hex 16)
railway variables --service agent \
  --set "AGENT_API_KEY=$AGENT_API_KEY" \
  --set 'REDIS_URL=${{Redis.REDIS_URL}}' \
  --set "ENVIRONMENT=production"
railway up --service agent       # build theo railway.toml (DOCKERFILE), healthcheck /health
railway domain --service agent   # lấy URL public
railway logs --service agent     # xem log khi có lỗi
```

Lỗi gặp khi deploy và cách sửa:
- `railway up` báo `RUN CGO_ENABLED=0 go build -o myapp .` lỗi exit code 1, lặp lại kể cả khi đã `cd 06-lab-complete`. Nguyên nhân: project được link ở **gốc repo** (`projectPath` trong `~/.railway/config.json`), mà `railway up` upload thư mục đã link chứ không phải thư mục hiện tại, nên Railway build nhầm `Dockerfile` Go mẫu ở gốc repo. Sửa: `railway unlink` ở gốc repo rồi `railway link` lại bên trong `06-lab-complete/` (hoặc `railway up 06-lab-complete --path-as-root --service agent`).
- Lỡ tạo 2 Redis (`Redis` và `Redis-PtL_`); `REDIS_URL` trỏ `redis.railway.internal` tức service `Redis`, service thừa xoá trên dashboard.

Tự kiểm tra CP6 (mỗi lệnh chỉ in mã HTTP, chụp ảnh không lộ key):
```bash
BASE=https://agent-production-1e44db2e.up.railway.app
AGENT_API_KEY=<key đã đặt trên Railway>
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/health"     # 200
curl -sS -o /dev/null -w '%{http_code}\n' "$BASE/ready"      # 200
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" -H 'Content-Type: application/json' -d '{"question":"Hello"}'   # 401
curl -sS -o /dev/null -w '%{http_code}\n' -X POST "$BASE/ask" -H 'Content-Type: application/json' -H "X-API-Key: $AGENT_API_KEY" -d '{"question":"Hello"}'   # 200
```
```text
200
200
401
200
```

### Exercise 3.2: So sánh `railway.toml` với `render.yaml`

| | `railway.toml` | `render.yaml` |
|---|---|---|
| Định dạng | TOML, chỉ cấu hình **một service** (build + deploy) | YAML Blueprint, khai báo **nhiều service** trong một file (web + Redis) |
| Build | `[build] builder = "NIXPACKS"` (tự nhận Python) hoặc `"DOCKERFILE"` | `runtime: python` + `buildCommand: pip install ...`, hoặc `runtime: docker` |
| Start | `startCommand` trong `[deploy]` | `startCommand` của service |
| Health check | `healthcheckPath = "/health"`, `healthcheckTimeout` | `healthCheckPath: /health` |
| Restart | Khai báo rõ `restartPolicyType = "ON_FAILURE"`, `MaxRetries = 3` | Render tự restart, không có trường riêng |
| Biến môi trường / secret | Không nằm trong file, đặt bằng `railway variables` hoặc dashboard | Khai báo trong `envVars`: giá trị thường ghi thẳng, secret dùng `sync: false` (nhập tay) hoặc `generateValue: true` (Render tự sinh) |
| Redis | Thêm riêng bằng `railway add --database redis`, nối qua biến `${{Redis.REDIS_URL}}` | Khai báo luôn trong file (`type: redis`) |
| Region, plan, auto deploy | Chọn trên dashboard | Ghi trong file (`region: singapore`, `plan: free`, `autoDeploy: true`) |

Vì sao khác: Railway coi file config chỉ là phần build/deploy của một service, còn hạ tầng (database, biến) quản lý bằng CLI/dashboard. Render Blueprint là Infrastructure as Code cho cả hệ thống: commit file là Render tạo đủ web service, Redis và khung biến môi trường, nên dễ tái tạo nhưng file dài hơn.

### Exercise 3.3: Pipeline Cloud Run (`03-cloud-deployment/production-cloud-run/`)

1. **Test:** push lên `main` kích hoạt Cloud Build; bước `test` chạy `pytest` trong image `python:3.11-slim`, test fail thì dừng pipeline.
2. **Build:** build Docker image gắn 2 tag `$COMMIT_SHA` và `latest`, dùng `--cache-from latest` để tái sử dụng layer.
3. **Push:** đẩy image lên Container Registry (`gcr.io/$PROJECT_ID/ai-agent`).
4. **Deploy:** `gcloud run deploy` dùng image theo `$COMMIT_SHA` (biết chính xác commit nào đang chạy, rollback dễ), region `asia-southeast1`, 1–10 instance, secret lấy từ Secret Manager thay vì ghi vào code.
5. `service.yaml` mô tả cùng service dạng IaC: `livenessProbe` gọi `/health`, `startupProbe` gọi `/ready`, `containerConcurrency: 80`, `minScale: 1` để tránh cold start.

## Part 4: API Security

### Exercise 4.1-4.3: Test results

> Template: thay các chỗ `<...>` bằng output thật khi chạy. Dùng `curl -i` để thấy mã HTTP. Che token trước khi dán.

#### Exercise 4.1: API Key authentication


**Không có key**
```
{"detail":"Missing API key. Include header: X-API-Key: <your-key>"}
```
**Có key**
```text

{"question":"Hello","answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."}
```

#### Exercise 4.2: JWT authentication (`04-api-gateway/production`)

**Lấy token (`student` / `demo123`) → 200**
```text
{"access_token":"eyJhbGciOiJIUzI1NiIs...<masked>","token_type":"bearer","expires_in_minutes":60,"hint":"Include in header: Authorization: Bearer eyJhbGciOiJIUzI1NiIs..."}
```

**Gọi `/ask`**
```text
{"question":"Explain JWT","answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé.","usage":{"requests_remaining":9,"budget_remaining_usd":0.000197}}
```


#### Exercise 4.3: Rate limiting


**Vòng lặp 20 request với token `student`** (dùng token mới lấy, chưa gọi `/ask` lần nào trong 60 giây gần nhất)
```text
{"question":"Test 1","answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic.","usage":{"requests_remaining":9,"budget_remaining_usd":2.1e-05}}
{"question":"Test 2","answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé.","usage":{"requests_remaining":8,"budget_remaining_usd":3.7e-05}}
{"question":"Test 3","answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé.","usage":{"requests_remaining":7,"budget_remaining_usd":5.3e-05}}
{"question":"Test 4","answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic.","usage":{"requests_remaining":6,"budget_remaining_usd":7.4e-05}}
{"question":"Test 5","answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận.","usage":{"requests_remaining":5,"budget_remaining_usd":9.3e-05}}
{"question":"Test 6","answer":"Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận.","usage":{"requests_remaining":4,"budget_remaining_usd":0.000112}}
{"question":"Test 7","answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé.","usage":{"requests_remaining":3,"budget_remaining_usd":0.000128}}
{"question":"Test 8","answer":"Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ OpenAI/Anthropic.","usage":{"requests_remaining":2,"budget_remaining_usd":0.000149}}
{"question":"Test 9","answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé.","usage":{"requests_remaining":1,"budget_remaining_usd":0.000165}}
{"question":"Test 10","answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé.","usage":{"requests_remaining":0,"budget_remaining_usd":0.000181}}
{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
{"detail":{"error":"Rate limit exceeded","limit":10,"window_seconds":60,"retry_after_seconds":59}}
```


### Exercise 4.4: Cost guard implementation
`check_budget()` lưu tổng chi tiêu của mỗi user trong Redis với key `budget:{user_id}:{YYYY-MM}`, nên sang tháng mới key đổi và budget tự reset (key cũ có TTL 32 ngày để tự xóa). Nếu `current + estimated_cost > $10` thì trả `False` và không cộng tiền, ngược lại thì `INCRBYFLOAT` cộng chi phí rồi trả `True`.

## Part 5: Scaling & Reliability

### Toàn bộ lệnh CP4 (chạy trong WSL, từ gốc repo)

```bash
# --- Exercise 5.1: Health checks (terminal 1 chạy app, terminal 2 gọi curl) ---
cd 05-scaling-reliability/develop
pip install -r requirements.txt
python app.py                                   # terminal 1
curl -i http://localhost:8000/health            # terminal 2
curl -i http://localhost:8000/ready             # terminal 2
# Ctrl+C ở terminal 1 để tắt app trước khi sang 5.2

# --- Exercise 5.2: Graceful shutdown (gửi SIGTERM khi request đang chạy) ---
python app.py & PID=$!
sleep 2
curl -X POST "http://localhost:8000/ask?question=Long%20task" &
sleep 0.05; kill -TERM $PID
wait

# --- Exercise 5.3: Stateless design (đọc code, không có lệnh chạy riêng) ---
cd ../production

# --- Exercise 5.4: Load balancing (3 agent + Redis + Nginx, cổng 8080, POST /chat) ---
touch .env.local
docker compose -p k5-day14-scaling up -d --build --scale agent=3
docker compose -p k5-day14-scaling ps
for i in {1..10}; do
  curl -s http://localhost:8080/chat -X POST \
    -H "Content-Type: application/json" \
    -d '{"question": "Request '$i'"}' | python -c "import sys, json; print(json.load(sys.stdin)['served_by'])"
done
docker compose -p k5-day14-scaling logs agent | grep "POST /chat"

# --- Exercise 5.5: Test stateless ---
python test_stateless.py

# --- Dọn dẹp, trả cổng 8080 ---
docker compose -p k5-day14-scaling down
```

### Exercise 5.1: Health checks (`05-scaling-reliability/develop/app.py`)

`/health` (liveness) trả `status`, `uptime_seconds`, `version` và `checks.memory` để platform biết process còn sống, fail thì platform restart container. `/ready` (readiness) trả 503 khi `_is_ready = False` (đang khởi động hoặc đang shutdown) và 200 kèm `in_flight_requests` khi sẵn sàng, để load balancer chỉ route traffic vào instance đã sẵn sàng. Tách hai endpoint vì lúc khởi động hoặc đang tắt, app vẫn sống (không cần restart) nhưng chưa nên nhận request.

Kết quả
```text
date: Thu, 26 Nov 2026 12:22:02 GMT
server: uvicorn
content-length: 185
content-type: application/json

{"status":"ok","uptime_seconds":33.6,"version":"1.0.0","environment":"development","timestamp":"2026-11-26T12:22:02.805025+00:00","checks":{"memory":{"status":"ok","used_percent":5.3}}}

HTTP/1.1 200 OK
date: Thu, 26 Nov 2026 12:22:02 GMT
server: uvicorn
content-length: 37
content-type: application/json
```

### Exercise 5.2: Graceful shutdown

Khi nhận SIGTERM, `shutdown_handler` set `_is_ready = False` để `/ready` và `/ask` trả 503 (load balancer ngừng gửi request mới), rồi uvicorn chờ tối đa `timeout_graceful_shutdown=30` giây cho request đang chạy xong, chạy phần Shutdown của `lifespan()` và thoát. Handler được gắn bằng cách override `handle_exit` của `uvicorn.Server` (`GracefulServer`) thay vì `signal.signal(...)`, vì uvicorn cài signal handler riêng và sẽ ghi đè handler đó. Handler không `time.sleep` hay `sys.exit`, vì nó chạy trong event loop và sẽ làm treo các request đang chạy.

Kết quả
```text
[1] 855
kill: usage: kill [-s sigspec | -n signum | -sigspec] pid | jobspec ... or kill -l [sigspec]
{"answer":"Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé."}[1]+  Done                    curl -X POST "http://localhost:8000/ask?question=Long%20task"
```

### Exercise 5.3: Stateless design
Lưu history trong biến Python (`conversation_history = {}`) là anti-pattern, vì mỗi instance có RAM riêng nên request sau của user rơi vào instance khác sẽ mất history, và restart hay scale down cũng mất hết. Bản production lưu history vào Redis qua `save_session()` / `load_session()` / `append_to_history()` với key `session:<session_id>` (`SETEX` TTL 1 giờ, tối đa 20 message), nên instance nào cũng serve được mọi user. Nếu không kết nối được Redis, app fallback sang `_memory_store` trong RAM (không scale được), nên khi chạy nhiều instance phải kiểm tra `/health` báo `"storage": "redis"`.

### Exercise 5.4: Load balancing (3 agent + Redis + Nginx)

Kết quả
```text
NAME                       IMAGE                                                                     COMMAND                  SERVICE   CREATED          STATUS                    PORTS
k5-day14-scaling-agent-1   sha256:4f449767b53fb3050def4443404359fbb004dd46a7b86244352443745d7c2661   "python -m uvicorn a…"   agent     15 minutes ago   Up 15 minutes (healthy)   8000/tcp
k5-day14-scaling-agent-2   sha256:4f449767b53fb3050def4443404359fbb004dd46a7b86244352443745d7c2661   "python -m uvicorn a…"   agent     15 minutes ago   Up 15 minutes (healthy)   8000/tcp
k5-day14-scaling-agent-3   sha256:4f449767b53fb3050def4443404359fbb004dd46a7b86244352443745d7c2661   "python -m uvicorn a…"   agent     15 minutes ago   Up 15 minutes (healthy)   8000/tcp
k5-day14-scaling-nginx-1   nginx:alpine                                                              "/docker-entrypoint.…"   nginx     15 minutes ago   Up 54 seconds             0.0.0.0:8080->80/tcp, [::]:8080->80/tcp
k5-day14-scaling-redis-1   redis:7-alpine                                                            "docker-entrypoint.s…"   redis     15 minutes ago   Up 15 minutes (healthy)   6379/tcp
instance-fd3a12
instance-48421f
instance-e4d880
instance-fd3a12
instance-48421f
instance-e4d880
instance-fd3a12
instance-48421f
instance-e4d880
instance-fd3a12
      3 agent-1  
      3 agent-2  
      4 agent-3
```

Nhận xét: Cả 3 instance agent đều được start và ở trạng thái `healthy`, cùng Redis và Nginx (Nginx mở cổng 8080). 10 request được chia cho cả 3 instance theo vòng lặp `fd3a12 → 48421f → e4d880` (round-robin), kết quả 3 / 3 / 4 request, khớp với số dòng `POST /chat` trong log của `agent-1`, `agent-2`, `agent-3`.

Nginx (`nginx.conf`) gửi request tới `agent:8000`; Docker DNS trả về IP của cả 3 container, Nginx chia đều theo round-robin. `proxy_next_upstream error timeout http_503` làm Nginx tự thử instance khác nếu một instance lỗi hoặc đang shutdown (trả 503 từ `/ready`/`/ask`), nên 1 instance chết thì traffic chuyển sang instance còn lại.

### Exercise 5.5: Test stateless
Kết quả
```text
============================================================
Stateless Scaling Demo
============================================================

Session ID: c092cd0b-1b3c-4158-b420-612153de8218

Request 1: [instance-48421f]
  Q: What is Docker?
  A: Container là cách đóng gói app để chạy ở mọi nơi. Build once, run anywhere!...

Request 2: [instance-e4d880]
  Q: Why do we need containers?
  A: Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đi nhé....

Request 3: [instance-fd3a12]
  Q: What is Kubernetes?
  A: Đây là câu trả lời từ AI agent (mock). Trong production, đây sẽ là response từ O...

Request 4: [instance-48421f]
  Q: How does load balancing work?
  A: Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận....

Request 5: [instance-e4d880]
  Q: What is Redis used for?
  A: Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã được nhận....

------------------------------------------------------------
Total requests: 5
Instances used: {'instance-e4d880', 'instance-fd3a12', 'instance-48421f'}
✅ All requests served despite different instances!

--- Conversation History ---
Total messages: 10
  [user]: What is Docker?...
  [assistant]: Container là cách đóng gói app để chạy ở mọi nơi. Build once...
  [user]: Why do we need containers?...
  [assistant]: Agent đang hoạt động tốt! (mock response) Hỏi thêm câu hỏi đ...
  [user]: What is Kubernetes?...
  [assistant]: Đây là câu trả lời từ AI agent (mock). Trong production, đây...
  [user]: How does load balancing work?...
  [assistant]: Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã đư...
  [user]: What is Redis used for?...
  [assistant]: Tôi là AI agent được deploy lên cloud. Câu hỏi của bạn đã đư...

```

Giải thích kết quả: `<request được serve bởi những instance nào, history có đủ 10 message (5 user + 5 assistant) không, vì sao>`

Script gửi 5 câu trong cùng một `session_id` rồi đọc `/chat/{session_id}/history`; nó không tự tắt instance nào (README, lưu ý số 7). Nếu `served_by` khác nhau mà history vẫn đủ, nghĩa là state nằm trong Redis chứ không nằm trong RAM của instance nào.

## Part 6: Final Project

📋 Checklist Deliverable:
```text
🔎 Kiểm tra /mnt/d/ai_thuc_chien/class3b_lab14/K5-L3B-DAY14-NguyenVanAnhTrung-2A202603903-Deployment-Benchmark-Observability/06-lab-complete
  ⏳ Kiểm tra tĩnh: file, Dockerfile, compose, config, code...
  ⏳ Chuẩn bị Redis cho bài test stateless...
  ⏳ Khởi động agent: uvicorn app.main:app --workers 2 (Redis: container redis:7-alpine tạm thời)
  ⏳ Restart agent để kiểm tra stateless...
  ⏳ Kiểm tra readiness khi Redis mất kết nối...
  ⏳ Kiểm tra cost guard (budget ≈ 0)...
  ⏳ Kiểm tra graceful shutdown (SIGTERM)...
  ⏳ Build Docker image prod-check:833eee35 (Docker 29.9.3) — lần đầu có thể mất vài phút...

================================================================
  Production Readiness Check — Day 14 Lab
================================================================

✅ 1. Dockerfile (multi-stage, < 500 MB)
     ✅ Dockerfile tồn tại
     ✅ requirements.txt tồn tại
     ✅ Multi-stage build (≥ 2 lệnh FROM)
     ✅ Base image gọn (slim / alpine / distroless) — stage cuối dùng python:3.11-slim
     ✅ Chạy bằng user non-root
     ✅ Có HEALTHCHECK
     ✅ Docker: build image thành công — 3s
     ✅ Docker: image < 500 MB — 273 MB
     ✅ Docker: container chạy được, GET /health → 200

✅ 2. docker-compose.yml (agent + redis)
     ✅ docker-compose.yml tồn tại
     ✅ Có service agent (build từ Dockerfile) + redis — services: agent, redis — đọc bằng docker compose config
     ✅ Service agent kết nối redis (REDIS_URL + depends_on)

✅ 3. .dockerignore
     ✅ .dockerignore tồn tại và có nội dung
     ✅ .dockerignore loại trừ .env (secrets)
     ✅ .dockerignore loại trừ __pycache__, venv

✅ 4. Health check endpoint (GET /health)
     ✅ Code có route /health
     ✅ Khi chạy: GET /health → 200 — uvicorn --workers 2

✅ 5. Readiness endpoint (GET /ready)
     ✅ Code có route /ready
     ✅ Khi chạy: GET /ready → 200
     ✅ Khi chạy: Redis mất kết nối → /ready 503 (còn /health vẫn 200)

✅ 6. API Key authentication
     ✅ Code đọc header X-API-Key
     ✅ Khi chạy: thiếu / sai API key → 401
     ✅ Khi chạy: API key đúng → 200

✅ 7. Rate limiting
     ✅ Code trả HTTP 429 khi vượt giới hạn
     ✅ Khi chạy: vượt giới hạn → 429 — 429 sau 5 request thành công (RATE_LIMIT_PER_MINUTE=5)
     ✅ Khi chạy: state nằm trong Redis — restart agent vẫn bị 429

✅ 8. Cost guard
     ✅ Code trả HTTP 402 khi hết budget
     ✅ Khi chạy: hết budget → 402 — 402 ở request thứ 1

✅ 9. Config từ environment variables
     ✅ app/config.py đọc biến môi trường
     ✅ .env.example liệt kê đủ biến cấu hình
     ✅ .env nằm trong .gitignore
     ✅ Không hard-code secret trong code
     ✅ Khi chạy: agent dùng AGENT_API_KEY và RATE_LIMIT_PER_MINUTE từ env

✅ 10. Structured logging
     ✅ Code ghi log dạng JSON
     ✅ Khi chạy: mọi dòng log của app là JSON hợp lệ — 12 dòng JSON

✅ 11. Graceful shutdown
     ✅ Code xử lý SIGTERM / lifespan shutdown
     ✅ Khi chạy: SIGTERM lúc đang có request → request vẫn 200, process tự thoát — exit code 0
     ✅ Docker: `docker stop` tắt êm (exit code 0, < 10s) — exit code 0, 0.7s

✅ 12. Public URL ready (Railway / Render config)
     ✅ Có railway.toml hoặc render.yaml (không chỉ toàn comment)
     ✅ railway.toml: builder + healthcheckPath = "/health"
     ✅ App lắng nghe theo biến PORT do platform cấp

================================================================
  📋 Checklist Deliverable
     ✅ Dockerfile (multi-stage, < 500 MB)
     ✅ docker-compose.yml (agent + redis)
     ✅ .dockerignore
     ✅ Health check endpoint (GET /health)
     ✅ Readiness endpoint (GET /ready)
     ✅ API Key authentication
     ✅ Rate limiting
     ✅ Cost guard
     ✅ Config từ environment variables
     ✅ Structured logging
     ✅ Graceful shutdown
     ✅ Public URL ready (Railway / Render config)
----------------------------------------------------------------
  Result: 12/12 tiêu chí đạt · 41/41 checks passed
  🎉 PASS 12/12 — PRODUCTION READY! Deploy nào!
================================================================

```


## AI log

| # | Công cụ | Hỏi gì | Nhận gì | Tự sửa / tự kiểm tra thế nào |
|---|---------|--------|---------|------------------------------|
| 1 | Claude Code (Claude Opus 5.5) | Giải Exercise 1.3 trong `CODE_LAB.md` (so sánh `develop/app.py` với `production/app.py`) và ghi vào `MISSION_ANSWERS.md` | Bảng so sánh 4 dòng bắt buộc (Config, Health check, Logging, Shutdown) và thêm 5 dòng (Host binding, Port, Debug/reload, Input validation, CORS), mỗi dòng có lý do | Đối chiếu từng dòng với `develop/app.py`, `production/app.py` và `production/config.py`.|
| 2 | Claude Code (Claude Opus 5.5) | Sửa Exercise 1.1 nếu cần | Sửa lỗi chữ ("health checkpoint" → "health check endpoint", "grace shutdown" → "graceful shutdown"), thêm 3 anti-pattern còn thiếu (log ra secret, bind `localhost`, `reload=True`), thêm giải thích cho từng ý | Tự đọc lại `develop/app.py` để xác nhận các vấn đề; tự rút gọn ý 1 và viết lại ý 3 theo cách hiểu của mình |
| 3 | Claude Code (Claude Opus 5.5) | Thêm mục AI log vào cuối `MISSION_ANSWERS.md` theo yêu cầu trong `RULES.md` | Bảng AI log này | Kiểm tra lại nội dung khớp với những gì đã hỏi |
| 4 | Claude Code (Claude Opus 5.5) | Thêm template output cho Exercise 4.1-4.3 | Khung output curl (401/403/200, JWT, 429) dựng theo code trong `04-api-gateway/`, các chỗ `<...>` để tự điền | Đối chiếu template với kết quả chạy, nếu sai thì xóa phần sai
| 5 | Claude Code (Claude Opus 5.5) | Implement `shutdown_handler` (Exercise 5.2) và hướng dẫn làm Exercise 5.1-5.5 | `shutdown_handler` + `GracefulServer` trong `05-scaling-reliability/develop/app.py` (đã test SIGTERM trong WSL), phần giải thích 5.1-5.5 và lệnh chạy, các code block để trống cho output | Đối chiếu với kết quả trong terminal |
| 6 | Claude Code (Claude Opus 5.5) | Hướng dẫn làm CP6 (Cloud Deployment) | Phần Part 3 (các bước deploy Railway, so sánh `railway.toml` với `render.yaml`, pipeline Cloud Run) và khung `DEPLOYMENT.md`, các code block để trống cho output | Kiểm tra kết quả deploy và tìm xem tại sao web thu được lại như thế|
| 7 | Claude Code (Claude Opus 5.5) | Làm CP5 (Part 6 Final Project) | Code cho các TODO trong `06-lab-complete/` (config, auth, Redis, rate limit, cost guard, log JSON, Dockerfile, compose, `.dockerignore`, `.env.example`, `railway.toml`) và bảng giải thích trong Part 6; Claude chạy `check_production_ready.py` trong WSL ra `PASS 12/12` | Kiểm tra lại script |
| 8 | Claude Code (Claude Opus 5.5) | Chuẩn bị CP7 + CP8 (Part 7) | Sửa `KNOWLEDGE_BASE` bản production (`production/utils/mock_llm.py`, thêm entry cho `security-02`, `scaling-03`); bản `develop/utils/mock_llm.py` chưa sửa, để chạy `eval_v2.json` (baseline còn sai 2 câu) trước rồi mới sửa ở CP7 bước 4; job CI `.github/workflows/eval-quality-gate.yml`, script `print_report_tables.py` in bảng từ file JSON/CSV, khung `BENCHMARK_REPORT.md` kèm lệnh và code block trống; Claude không chạy benchmark | Kiểm chứng kết quả bằng việc deploy  |
| 9 | Claude Code (Claude Opus 5.5) | Gỡ lỗi deploy Railway CP6 và kiểm tra bài trước khi commit | Chẩn đoán lỗi build `go build` (project link ở gốc repo nên Railway build nhầm `Dockerfile` Go mẫu) và lệnh link lại trong `06-lab-complete/`; phát hiện Redis thừa; điền URL, 4 mã HTTP và các bước deploy vào Part 3 và `DEPLOYMENT.md`; xem 3 ảnh CP6 (báo `running.png` cũ ra 404 ở `/`); rà secret/thông tin cá nhân theo `RULES.md` | Tự chạy `railway up` và 4 lệnh curl (200/200/401/200), tự chụp lại `running.png` ở `/health`, tự che JWT ở Exercise 4.2 |
