# Benchmark & Observability Report — Day 14

> Mọi con số phải lấy từ report JSON / CSV / screenshot thật, không ước lượng.
> Các bảng số in sẵn bằng `python print_report_tables.py` (chạy trong `06-lab-complete/benchmark-observability/`), script đọc thẳng file kết quả nên số khớp file nộp kèm.
> Chạy mọi lệnh trong WSL (README, lưu ý số 2).

**Họ tên:** ...
**Ngày chạy:** ...
**Môi trường:** `<vd: Windows 11 + WSL2 Ubuntu, Docker Desktop, CPU ..., RAM ...>`

Lấy thông tin máy:
```bash
nproc; free -h | head -2; docker info --format '{{.NCPU}} CPU / {{.MemTotal}} bytes'
```
```text

```

---

## 1. SLO của agent

| SLI | SLO | Lý do chọn ngưỡng này |
|---|---|---|
| p95 latency `/ask` | < 500 ms | `<lý do của bạn>` |
| Error rate `/ask` | < 2 % | `<lý do của bạn>` |
| Accuracy trên golden dataset | ≥ 80 % | `<lý do của bạn>` |

> Ngưỡng trên trùng mặc định của `load_test.py` (`--slo-p95-ms 500`, `--slo-error-rate 0.02`) và `run_eval.py` (`--min-accuracy 0.8`), nên cột SLO ở các bảng dưới chấm theo đúng ngưỡng này.

---

## 2. Benchmark hiệu năng (develop, `load_test.py`)

Chuẩn bị (một lần), trong `06-lab-complete/benchmark-observability/develop/`:
```bash
pip install -r requirements.txt

# Terminal 1 — agent v1
AGENT_VERSION=v1 PORT=8001 python app.py
# Terminal 2 — agent v2
AGENT_VERSION=v2 PORT=8002 python app.py
```

### 2.1 Concurrency vs latency (agent v2)

```bash
for c in 1 10 50 100; do
  python load_test.py --url http://localhost:8002 --requests 300 --concurrency "$c" --out "reports/load_v2_c${c}.json"
done
```
```text
c=1   : 300 req, 72.95 s, 4.11 req/s,   err 0.00% {'200': 300},           p50=189.3 p90=215.4 p95=219.8  p99=1707.5  → p95 PASS, err PASS
c=10  : 300 req,  8.24 s, 36.4 req/s,   err 1.67% {'200': 295, '503': 5}, p50=190.5 p90=213.2 p95=217.6  p99=1695.6  → p95 PASS, err PASS
c=50  : 300 req,  2.84 s, 105.63 req/s, err 1.67% {'200': 295, '503': 5}, p50=195.5 p90=223.0 p95=236.9  p99=1697.8  → p95 PASS, err PASS
c=100 : 300 req,  2.95 s, 101.54 req/s, err 1.00% {'200': 297, '503': 3}, p50=253.9 p90=1273.9 p95=1416.7 p99=1750.5 → p95 FAIL, err PASS
```

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---|---|---|---|---|---|---|
| 1 | 4.11 | 189.3 | 219.8 | 1707.5 | 0.00 % | ✅ PASS |
| 10 | 36.40 | 190.5 | 217.6 | 1695.6 | 1.67 % | ✅ PASS |
| 50 | 105.63 | 195.5 | 236.9 | 1697.8 | 1.67 % | ✅ PASS |
| 100 | 101.54 | 253.9 | 1416.7 | 1750.5 | 1.00 % | ❌ FAIL (p95) |

**Nhận xét:** RPS có tăng tuyến tính theo concurrency không? Vì sao?

RPS tăng gần tuyến tính đến c=10 (4.1 → 36.4 req/s, đúng định luật Little), vì mock LLM dùng `asyncio.sleep` nên event loop không tốn CPU khi chờ; nhưng từ c=50 trở đi RPS bão hoà ở khoảng 100 req/s. Nguyên nhân là app chỉ chạy 1 process / 1 event loop, phần xử lý CPU (JSON, log, metrics) chạy tuần tự trên một core, lại phải tranh CPU với load tester, nên ở c=100 request xếp hàng và p95 tăng lên 1417 ms, vượt SLO 500 ms; muốn tăng throughput phải scale ngang (thêm worker / replica). p99 khoảng 1.7 s và error rate 0–1.67% ở mọi mức concurrency không phụ thuộc vào tải, mà do mock cố ý tạo ra (`MOCK_SLOW_RATE` = 3% thêm 1500 ms, `MOCK_ERROR_RATE` = 1% trả 503).

### 2.2 Tail latency

Tắt agent v2 ở Terminal 2 (Ctrl+C), bật lại lần lượt với từng giá trị, mỗi lần chạy một lệnh load test:
```bash
# Terminal 2
MOCK_SLOW_RATE=0 AGENT_VERSION=v2 PORT=8002 python app.py
# Terminal khác
python load_test.py --url http://localhost:8002 --requests 300 --concurrency 20 --out reports/load_v2_slow_0.json

# Terminal 2 (Ctrl+C rồi bật lại)
MOCK_SLOW_RATE=0.03 AGENT_VERSION=v2 PORT=8002 python app.py
python load_test.py --url http://localhost:8002 --requests 300 --concurrency 20 --out reports/load_v2_slow_0.03.json

# Terminal 2 (Ctrl+C rồi bật lại)
MOCK_SLOW_RATE=0.1 AGENT_VERSION=v2 PORT=8002 python app.py
python load_test.py --url http://localhost:8002 --requests 300 --concurrency 20 --out reports/load_v2_slow_0.1.json
```
```text

```

Xong thì bật lại v2 bình thường (`AGENT_VERSION=v2 PORT=8002 python app.py`) trước khi sang mục 3.

| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |
|---|---|---|---|
| 0 |186.6 |214.5 |221.0|
| 0.03 (mặc định) |238.5 |218.1 |1714.0 |
| 0.1 |309.4|1678.5|1708.5 |

**Nhận xét:** Chỉ số nào nhạy nhất với request chậm? Vì sao SLO không nên đặt theo average?

`<nhận xét của bạn>`

---

## 3. Benchmark chất lượng (develop, `eval/run_eval.py`)

```bash
# Eval v1 (baseline) và v2
python eval/run_eval.py --url http://localhost:8001 --out reports/eval_v1.json
python eval/run_eval.py --url http://localhost:8002 --out reports/eval_v2.json --baseline reports/eval_v1.json
```
```text
🧪 Eval agent tại http://localhost:8001
  ✅ basic-01 1.00 | ❌ docker-01 0.33 | ❌ 21 câu còn lại score=0.00
  EVAL REPORT — agent v1
  Accuracy      : 4.3%  (1/23)
  Errors        : 0
  Latency (ms)  : p50=159.1  p95=1507.7
  Avg tokens    : 56.6
  Total cost    : $0.000397   (cost / câu đúng: $0.00039735)
  Theo category : benchmark 0/3, cost 0/1, deployment 1/3, docker 0/2,
                  observability 0/6, reliability 0/3, scaling 0/3, security 0/2
  Quality gate (accuracy ≥ 80%, không regression): ❌ FAIL
💾 Đã lưu report: reports/eval_v1.json

🧪 Eval agent tại http://localhost:8002
  ✅ 21/23 câu score=1.00 | ❌ security-02 0.00 | ❌ scaling-03 0.00
  EVAL REPORT — agent v2
  Accuracy      : 91.3%  (21/23)
  Errors        : 0
  Latency (ms)  : p50=186.1  p95=213.2
  Avg tokens    : 109.1
  Total cost    : $0.000762   (cost / câu đúng: $0.00003627)
  Theo category : benchmark 3/3, cost 1/1, deployment 3/3, docker 2/2,
                  observability 6/6, reliability 3/3, scaling 2/3, security 1/2
  So sánh với baseline (agent v1):
    Accuracy           4.3%  → 91.3%     (+87.0 điểm %)
    Latency p95 (ms)   1507.7 → 213.2    (-1294.5)
    Avg tokens / câu   56.6  → 109.1     (+52.5)
    Tổng cost (USD)    0.000397 → 0.000762 (+0.000365)
    Câu được cải thiện: 20 | Câu bị regression: 0
  Quality gate (accuracy ≥ 80%, không regression): ✅ PASS
```

Sau khi sửa `KNOWLEDGE_BASE` (đã sửa sẵn trong `develop/utils/mock_llm.py`, xem bảng dưới): **tắt rồi bật lại agent v2** (app không tự nạp lại code), rồi chạy eval cuối:
```bash
python eval/run_eval.py --url http://localhost:8002 --min-accuracy 1.0 --baseline reports/eval_v2.json --out reports/eval_v2_fixed.json
```
```text
🧪 Eval agent tại http://localhost:8002
  ✅ 23/23 câu score=1.00 (security-02, scaling-03 đã đúng)
  EVAL REPORT — agent v2
  Accuracy      : 100.0%  (23/23)
  Errors        : 0
  Latency (ms)  : p50=183.9  p95=216.5
  Avg tokens    : 115.7
  Total cost    : $0.000808   (cost / câu đúng: $0.00003515)
  Theo category : benchmark 3/3, cost 1/1, deployment 3/3, docker 2/2,
                  observability 6/6, reliability 3/3, scaling 3/3, security 2/2
  So sánh với baseline (agent v2):
    Accuracy           91.3%  → 100.0%    (+8.7 điểm %)
    Latency p95 (ms)   213.2  → 216.5     (+3.3)
    Avg tokens / câu   109.1  → 115.7     (+6.6)
    Tổng cost (USD)    0.000762 → 0.000808 (+0.000046)
    Câu được cải thiện: 2 | Câu bị regression: 0
  Quality gate (accuracy ≥ 100%, không regression): ✅ PASS
```

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
|---|---|---|---|
| Accuracy | 4.3 % (1/23) | 91.3 % (21/23) | 100.0 % (23/23) |
| Avg tokens / câu | 56.6 | 109.1 | 115.7 |
| Tổng cost (USD) | 0.000397 | 0.000762 | 0.000808 |
| Cost / câu đúng (USD) | 0.00039735 | 0.00003627 | 0.00003515 |
| Quality gate | ❌ FAIL | ✅ PASS | ✅ PASS (ngưỡng 100 %) |

**Những câu v2 trả lời sai ban đầu và cách bạn sửa:**

| ID | Keyword bị thiếu | Bạn đã sửa gì |
|---|---|---|
| security-02 | `token`, `hết hạn`, `chữ ký` | Thêm entry kích hoạt bởi `jwt`, `api key`, `xác thực`: so sánh API key (chuỗi cố định, phải tra cứu, không tự hết hạn) với JWT (token tự chứa thông tin, có chữ ký số, tự hết hạn theo `exp`) |
| scaling-03 | `cpu`, `memory`, `custom metrics` | Thêm entry kích hoạt bởi `hpa`, `horizontal pod autoscaler`, `kubernetes`: HPA scale theo CPU, memory hoặc custom metrics |

Trước khi chạy lại eval, đã kiểm tra các từ kích hoạt mới không xuất hiện trong câu hỏi nào khác của `golden_dataset.jsonl`, để entry mới không "cướp" retrieval của câu đang đúng (tránh regression).

**Quality gate trong CI (Exercise 7.3):**
```bash
# v1 so với baseline v2 → mong đợi exit code 1
python eval/run_eval.py --url http://localhost:8001 --baseline reports/eval_v2.json; echo "exit code: $?"
```
```text

🧪 Eval agent tại http://localhost:8001

  ✅ basic-01         score=1.00    165.3ms
  ❌ docker-01        score=0.33    154.2ms
  ❌ docker-02        score=0.00    181.5ms
  ❌ probe-01         score=0.00    139.6ms
  ❌ probe-02         score=0.00    156.5ms
  ❌ reliability-01   score=0.00    165.5ms
  ❌ config-01        score=0.00    181.0ms
  ❌ security-01      score=0.00    148.6ms
  ❌ security-02      score=0.00    160.3ms
  ❌ scaling-01       score=0.00    184.9ms
  ❌ scaling-02       score=0.00    175.8ms
  ❌ scaling-03       score=0.00   1664.9ms
  ❌ bench-01         score=0.00    168.0ms
  ❌ bench-02         score=0.00    187.1ms
  ❌ obs-01           score=0.00    157.1ms
  ❌ obs-02           score=0.00    170.1ms
  ❌ obs-03           score=0.00    175.2ms
  ❌ obs-04           score=0.00    185.9ms
  ❌ obs-05           score=0.00    187.1ms
  ❌ obs-06           score=0.00    132.5ms
  ❌ slo-01           score=0.00    165.5ms
  ❌ cost-01          score=0.00    152.9ms
  ❌ cloud-01         score=0.00    165.3ms

══════════════════════════════════════════════════════════
  EVAL REPORT — agent v1
══════════════════════════════════════════════════════════
  Accuracy      : 4.3%  (1/23)
  Errors        : 0
  Latency (ms)  : p50=165.5  p95=187.1
  Avg tokens    : 57.4
  Total cost    : $0.000408   (cost / câu đúng: $0.00040815)
  Theo category :
    - benchmark      0/3  (0%)
    - cost           0/1  (0%)
    - deployment     1/3  (33%)
    - docker         0/2  (0%)
    - observability  0/6  (0%)
    - reliability    0/3  (0%)
    - scaling        0/3  (0%)
    - security       0/2  (0%)

  📊 So sánh với baseline (agent v2)
  Chỉ số                    Baseline    Hiện tại        Thay đổi
  Accuracy                     91.3%        4.3%    -87.0 điểm %
  Latency p95 (ms)             213.2       187.1           -26.1
  Avg tokens / câu             109.1        57.4           -51.7
  Tổng cost (USD)           0.000762    0.000408       -0.000354

  ✨ Câu được cải thiện : 0
  ⚠️  Câu bị regression : 20 ['docker-01', 'docker-02', 'probe-01', 'probe-02', 'reliability-01', 'config-01', 'security-01', 'scaling-01', 'scaling-02', 'bench-01', 'bench-02', 'obs-01', 'obs-02', 'obs-03', 'obs-04', 'obs-05', 'obs-06', 'slo-01', 'cost-01', 'cloud-01']
──────────────────────────────────────────────────────────
  Quality gate (accuracy ≥ 80%, không regression): ❌ FAIL
══════════════════════════════════════════════════════════

exit code: 1
```

`run_eval.py` thoát với exit code 1 khi accuracy < `--min-accuracy` hoặc có câu bị regression so với baseline. Job `.github/workflows/eval-quality-gate.yml` chạy lệnh này trên mỗi pull request đổi code agent; exit code ≠ 0 làm job fail, và khi bật branch protection *Require status checks to pass* cho job này thì PR không merge được.

**Nhận xét về trade-off chất lượng / chi phí / latency giữa v1 và v2:**

- **Chất lượng:** v2 có bước retrieval (RAG) nên accuracy tăng từ 4.3 % lên 91.3 %, và lên 100 % sau khi bổ sung 2 entry vào knowledge base. v1 không có context, nên chỉ trả lời đúng câu basic-01 nhờ câu trả lời dựng sẵn.
- **Token và chi phí:** context được chèn vào prompt khiến v2 tốn khoảng **1.9 lần** token mỗi câu (109.1 so với 56.6). Vì vậy tổng cost cũng tăng khoảng 1.9 lần (0.000762 so với 0.000397 USD). Sau khi sửa KB, cost tăng thêm khoảng 6 % (115.7 token/câu), vì 2 câu trước đây không có context giờ đã có.
- **Cost / câu đúng:** chỉ số này lại giảm khoảng **11 lần** (0.000397 → 0.0000363 → 0.0000352 USD). "Cost / câu" chỉ cho biết mỗi câu tốn bao nhiêu tiền, kể cả khi câu trả lời sai và vô dụng. Theo chỉ số đó, v1 trông rẻ hơn, nhưng gần như toàn bộ số tiền v1 bỏ ra đều tạo ra câu trả lời sai. "Cost / câu đúng" đo chi phí để có được một kết quả dùng được, nên công bằng hơn khi so hai phiên bản có chất lượng khác nhau.
- **Latency:** retrieval cộng thêm khoảng 20–30 ms ở p50 (159 → 184–186 ms). Riêng p95 của v1 (1507.7 ms) cao vì 2/23 câu (reliability-01, scaling-01) rơi vào nhóm request bị mock làm chậm (`MOCK_SLOW_RATE`). Đây là may rủi do mẫu nhỏ, không phải vì v1 chậm hơn.
- **Kết luận:** v2 đáng để trả gấp khoảng 2 lần chi phí token, vì chất lượng tăng từ gần 0 lên 100 % với latency gần như không đổi. Quality gate trong CI giữ cho mức accuracy này không bị tụt ở các lần sửa KB sau.

---

## 4. Observability stack (production)

Bật stack (trong `06-lab-complete/benchmark-observability/production/`, dùng đúng `-p` cho mọi lệnh compose):
```bash
cd ../production
docker compose -p k5-day14-observability up -d --build --scale agent=1
docker compose -p k5-day14-observability ps
```

Làm mục 5 (benchmark scaling) trước, rồi để 3 instance và quay lại mục này. Tạo tải bằng Locust web UI http://localhost:8089 (30 users, ramp up 5) và giữ chạy suốt mục 4.

### 4.1 Screenshot

Lưu ảnh vào `screenshots/` ở gốc repo.

- [X] Dashboard Grafana khi đang có tải (thấy rõ Golden Signals) — http://localhost:3000 (admin/admin) → `screenshots/grafana-dashboard.png`
- [X] Một trace chậm trong Jaeger (thấy span nào chiếm thời gian) — http://localhost:16686, service `observable-agent`, sắp xếp *Longest First* → `screenshots/jaeger-slow-trace.png`
- [X] Một trace lỗi trong Jaeger (có event `exception`) — Tags `error=true` → `screenshots/jaeger-error-trace.png`
- [ ] Trang Alerts của Prometheus với ít nhất **2** alert cùng **firing** — http://localhost:9090/alerts → `screenshots/prometheus-alert-firing.png`

### 4.2 Thí nghiệm "phá hệ thống"

Mỗi thí nghiệm: ghi giờ lúc đổi, áp dụng, rồi xem tab Alerts của Prometheus tới khi alert chuyển `firing` (cột *Active since*). Xong thì trả về như cũ trước thí nghiệm sau.
```bash
cp .env.example .env            # một lần

# A, B, C, E: sửa một dòng trong .env rồi áp dụng
date +%T                        # giờ lúc đổi
docker compose -p k5-day14-observability up -d --scale agent=3

# D: pause 1 instance (xem tên bằng `docker compose -p k5-day14-observability ps agent`)
date +%T; docker pause k5-day14-observability-agent-1
docker unpause k5-day14-observability-agent-1     # trả lại sau khi xong
```

Để chụp `prometheus-alert-firing.png` có 2 alert cùng firing: giữ A (`MOCK_ERROR_RATE=0.2`) đang chạy rồi làm D (`docker pause`), chờ cả `AgentHighErrorRate` và `AgentInstanceDown` cùng firing.

| # | Thay đổi | Alert nào firing | Thời gian từ lúc đổi → firing | Panel nào phản ánh rõ nhất |
|---|---|---|---|---|
| A | `MOCK_ERROR_RATE=0.2` | | | |
| B | `MOCK_SLOW_RATE=0.3` | | | |
| C | `LLM_MODEL=mock-llm-large` | | | |
| D | `docker pause` 1 instance | `AgentInstanceDown` (instance `172.18.0.7:8000`) | 41 s (pause 23:42:47 → `up=0` 23:42:50 → pending 23:42:58 → firing 23:43:28). Hết firing 23:45:22, ~5 s sau khi unpause | **Instances up** (3 → 2) và **Requests/s theo instance** (đường của agent-1 rơi về 0, traffic dồn sang 2 instance còn lại) |
| E | `AGENT_VERSION=v1` | | | |

**Thí nghiệm E không làm alert nào firing. Bạn sẽ phát hiện loại sự cố này trong production bằng cách nào?**

`<câu trả lời của bạn>`

### 4.3 Debug bằng trace

Chọn 1 trace chậm nhất bạn tìm được:

- `trace_id`: `6faffb513239f19aa5beed85e96e3117`
- Tổng thời gian: 1724.7 ms (span gốc `POST /ask`)
- Span chiếm nhiều thời gian nhất: `chat mock-llm-small` (1696.8 ms, 98.4%). `agent.retrieve_context` chỉ mất 26.0 ms → request chậm do bước gọi LLM, không phải do retrieval.
- Dòng log tương ứng (grep theo `trace_id`):

```bash
docker compose -p k5-day14-observability logs agent | grep 6faffb513239f19aa5beed85e96e3117
```
```json
{"ts": "2026-11-26T16:30:38.096981+00:00", "level": "INFO", "service": "observable-agent", "instance": "02b36b87dcd4", "event": "llm_call", "trace_id": "6faffb513239f19aa5beed85e96e3117", "span_id": "5207a18a7aa62a26", "request_id": "f0d8f14bcc30", "model": "mock-llm-small", "agent_version": "v2", "input_tokens": 95, "output_tokens": 55, "cost_usd": 4.7e-05, "llm_ms": 1696.7}
{"ts": "2026-11-26T16:30:38.097434+00:00", "level": "INFO", "service": "observable-agent", "instance": "02b36b87dcd4", "event": "http_request", "trace_id": "6faffb513239f19aa5beed85e96e3117", "span_id": "5207a18a7aa62a26", "request_id": "f0d8f14bcc30", "method": "POST", "route": "/ask", "status": 200, "ms": 1724.2}
```

Trace lỗi (cho ảnh `jaeger-error-trace.png`):

- `trace_id`: `e5215747ac897194d1be5f7077351430` (872.0 ms, HTTP 503)
- 3/4 span bị đánh dấu lỗi: `POST /ask`, `agent.run` và `chat mock-llm-small` (849.3 ms). Span LLM có event `exception` với message `LLMError: Upstream LLM error: 503 Service Unavailable (mock)`. `agent.retrieve_context` (21.3 ms) chạy bình thường → lỗi nằm ở bước gọi LLM.
- Dòng log tương ứng:

```bash
docker compose -p k5-day14-observability logs agent | grep llm_error | grep e5215747ac897194d1be5f7077351430
```
```json
{"ts": "2026-11-26T16:36:38.693865+00:00", "level": "INFO", "service": "observable-agent", "instance": "02b36b87dcd4", "event": "llm_error", "trace_id": "e5215747ac897194d1be5f7077351430", "span_id": "c84c5cd6a7a771eb", "request_id": "1d2161a1d14e", "error": "Upstream LLM error: 503 Service Unavailable (mock)"}
```

---

## 5. Benchmark scaling (production, Locust headless, 100 users, 2 phút)

```bash
# 1 instance (stack đã bật với --scale agent=1 ở mục 4)
docker compose -p k5-day14-observability run --rm locust -f /mnt/locust/locustfile.py --host http://nginx \
  --headless -u 100 -r 10 -t 2m --csv /mnt/results/scale_1

# 3 instance — chờ ~15 giây cho Nginx và Prometheus thấy instance mới
docker compose -p k5-day14-observability up -d --scale agent=3
docker compose -p k5-day14-observability run --rm locust -f /mnt/locust/locustfile.py --host http://nginx \
  --headless -u 100 -r 10 -t 2m --csv /mnt/results/scale_3
```
```text

```

Kết quả nằm ở `production/benchmark-results/scale_1_stats.csv` và `scale_3_stats.csv`. Locust trả exit code 1 khi có request lỗi, chuyện này bình thường vì mock LLM có ~1% lỗi.

| Số instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |
|---|---|---|---|---|---|
| 1 | | | | | |
| 3 | | | | | |

**Giải thích kết quả:** Scale có cải thiện p95 không? Nút thắt nằm ở đâu?

`<giải thích của bạn — gợi ý: so với panel LLM latency trong Grafana>`

Dọn stack **sau khi** đã chụp đủ ảnh và chép log:
```bash
docker compose -p k5-day14-observability down -v
```

---

## 6. Kết luận

- 3 điều bạn học được về benchmark & observability:
  1. **Phải đo bằng percentile và quét nhiều mức tải, không dùng một con số trung bình.** Ở mục 2.1, p50 gần như đứng yên (~190 ms) từ c=1 đến c=50, nhưng p99 luôn khoảng 1.7 s vì 3 % request bị mock làm chậm. Average che mất nhóm người dùng chịu trễ đó. Quét concurrency mới thấy được "điểm gãy": một process bão hoà ở khoảng 100 req/s từ c=50, và tới c=100 thì p95 nhảy lên 1417 ms, vượt SLO. Một lần đo ở một mức tải duy nhất sẽ không thấy giới hạn này.
  2. **Benchmark hiệu năng không thay được benchmark chất lượng.** Agent v1 có latency tốt và rẻ hơn mỗi câu, nhưng accuracy chỉ 4.3 %. Với hai phiên bản chất lượng khác nhau, "cost / câu đúng" công bằng hơn "cost / câu" (v2 rẻ hơn khoảng 11 lần theo chỉ số này). Eval trên golden dataset cần chạy như một quality gate trong CI (exit code 1 khi accuracy thấp hoặc có regression) để chặn thay đổi làm tụt chất lượng trước khi merge.
  3. **Metrics, trace và log mỗi loại trả lời một câu hỏi khác nhau, và phải nối được với nhau qua `trace_id`.** Metrics và alert cho biết *có chuyện* (`AgentInstanceDown` firing sau 41 s ở thí nghiệm D). Trace cho biết *chậm/lỗi ở đâu* (span `chat mock-llm-small` chiếm 98.4 % của trace 1.7 s, retrieval chỉ 26 ms). Log có `trace_id` cho biết *chi tiết* (model, token, cost, message lỗi). Ngoài ra, alert chỉ dựa trên tín hiệu hạ tầng (lỗi, latency, instance down) sẽ bỏ sót lỗi chất lượng như thí nghiệm E: hệ thống vẫn trả 200 nhanh nhưng câu trả lời sai.

- Nếu đưa agent này lên production thật, bạn sẽ thêm metric / alert nào nữa?

| Metric / alert | Cách làm | Bắt được sự cố gì |
|---|---|---|
| **Online eval (canary)** | Job chạy định kỳ (vd 10 phút) gửi một phần golden dataset vào production, xuất gauge `agent_eval_accuracy`; alert khi < 80 % trong 2 lần chạy liên tiếp | Lỗi chất lượng như thí nghiệm E (rollback nhầm v1, KB hỏng, prompt bị sửa sai) mà các alert hạ tầng không thấy |
| **Retrieval hit ratio** | Dùng metric có sẵn `agent_retrieval_total{result}`; alert khi tỉ lệ `hit` giảm mạnh so với baseline 1 ngày trước | KB bị mất/lỗi, hoặc người dùng hỏi chủ đề mới chưa có trong KB |
| **Phiên bản không đồng nhất** | Từ `agent_info`, alert khi `count(count by (version) (agent_info)) > 1` kéo dài quá thời gian rollout | Deploy dở dang hoặc một replica chạy sai version |
| **SLO burn rate nhiều cửa sổ** | Thay ngưỡng cố định bằng alert theo tốc độ đốt error budget (vd 14.4× trên cửa sổ 1h + 5m để page, 6× trên 6h + 30m để tạo ticket) | Báo nhanh khi sự cố nặng, ít báo nhầm khi chỉ có vài lỗi lẻ như 1 % lỗi của mock |
| **Lỗi / latency riêng của LLM provider** | Alert trên `llm_requests_total` theo status và p95 của `llm_request_duration_seconds`, tách khỏi HTTP | Phân biệt lỗi do provider (span LLM chiếm 98 % thời gian) với lỗi do code agent, để biết nên failover sang model khác hay rollback |
| **Saturation** | Theo dõi `agent_in_flight_requests` mỗi instance; alert / autoscale khi gần mức bão hoà đo được ở mục 2.1 (~50 request đồng thời mỗi process) | Báo trước khi p95 vượt SLO như ở c=100, thay vì chờ latency đã hỏng |
| **Token / request và cost / câu đúng** | Gauge từ `llm_tokens_total` chia cho số request; kết hợp với online eval để tính cost / câu đúng | Prompt phình to (chèn quá nhiều context) làm chi phí tăng mà chất lượng không tăng |
