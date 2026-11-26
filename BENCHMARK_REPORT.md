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

```

| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |
|---|---|---|---|---|---|---|
| 1 | | | | | | |
| 10 | | | | | | |
| 50 | | | | | | |
| 100 | | | | | | |

**Nhận xét:** RPS có tăng tuyến tính theo concurrency không? Vì sao?

`<nhận xét của bạn>`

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
| 0 | | | |
| 0.03 (mặc định) | | | |
| 0.1 | | | |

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

```

Sau khi sửa `KNOWLEDGE_BASE` (đã sửa sẵn trong `develop/utils/mock_llm.py`, xem bảng dưới): **tắt rồi bật lại agent v2** (app không tự nạp lại code), rồi chạy eval cuối:
```bash
python eval/run_eval.py --url http://localhost:8002 --min-accuracy 1.0 --baseline reports/eval_v2.json --out reports/eval_v2_fixed.json
```
```text

```

| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |
|---|---|---|---|
| Accuracy | | | |
| Avg tokens / câu | | | |
| Tổng cost (USD) | | | |
| Cost / câu đúng (USD) | | | |
| Quality gate | PASS / FAIL | PASS / FAIL | PASS / FAIL |

**Những câu v2 trả lời sai ban đầu và cách bạn sửa:**

| ID | Keyword bị thiếu | Bạn đã sửa gì |
|---|---|---|
| security-02 | `<lấy từ eval_v2.json>` | Thêm entry kích hoạt bởi `jwt`, `api key`, `xác thực`: so sánh API key (chuỗi cố định, phải tra cứu, không tự hết hạn) với JWT (token tự chứa thông tin, có chữ ký số, tự hết hạn theo `exp`) |
| scaling-03 | `<lấy từ eval_v2.json>` | Thêm entry kích hoạt bởi `hpa`, `horizontal pod autoscaler`, `kubernetes`: HPA scale theo CPU, memory hoặc custom metrics |

Trước khi chạy lại eval, đã kiểm tra các từ kích hoạt mới không xuất hiện trong câu hỏi nào khác của `golden_dataset.jsonl`, để entry mới không "cướp" retrieval của câu đang đúng (tránh regression).

**Quality gate trong CI (Exercise 7.3):**
```bash
# v1 so với baseline v2 → mong đợi exit code 1
python eval/run_eval.py --url http://localhost:8001 --baseline reports/eval_v2.json; echo "exit code: $?"
```
```text

```

`run_eval.py` thoát với exit code 1 khi accuracy < `--min-accuracy` hoặc có câu bị regression so với baseline. Job `.github/workflows/eval-quality-gate.yml` chạy lệnh này trên mỗi pull request đổi code agent; exit code ≠ 0 làm job fail, và khi bật branch protection *Require status checks to pass* cho job này thì PR không merge được.

**Nhận xét về trade-off chất lượng / chi phí / latency giữa v1 và v2:**

`<nhận xét của bạn: v2 tốn bao nhiêu token/câu so với v1, cost/câu đúng thay đổi thế nào, vì sao "cost / câu đúng" công bằng hơn "cost / câu">`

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

- [ ] Dashboard Grafana khi đang có tải (thấy rõ Golden Signals) — http://localhost:3000 (admin/admin) → `screenshots/grafana-dashboard.png`
- [ ] Một trace chậm trong Jaeger (thấy span nào chiếm thời gian) — http://localhost:16686, service `observable-agent`, sắp xếp *Longest First* → `screenshots/jaeger-slow-trace.png`
- [ ] Một trace lỗi trong Jaeger (có event `exception`) — Tags `error=true` → `screenshots/jaeger-error-trace.png`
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
| D | `docker pause` 1 instance | | | |
| E | `AGENT_VERSION=v1` | | | |

**Thí nghiệm E không làm alert nào firing. Bạn sẽ phát hiện loại sự cố này trong production bằng cách nào?**

`<câu trả lời của bạn>`

### 4.3 Debug bằng trace

Chọn 1 trace chậm nhất bạn tìm được:

- `trace_id`: ...
- Tổng thời gian: ... ms
- Span chiếm nhiều thời gian nhất: ... (... ms, ...%)
- Dòng log tương ứng (grep theo `trace_id`):

```bash
docker compose -p k5-day14-observability logs agent | grep <trace_id>
```
```json

```

Trace lỗi (cho ảnh `jaeger-error-trace.png`):

- `trace_id`: ...
- Dòng log tương ứng:

```bash
docker compose -p k5-day14-observability logs agent | grep llm_error | grep <trace_id>
```
```json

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
  1. ...
  2. ...
  3. ...
- Nếu đưa agent này lên production thật, bạn sẽ thêm metric / alert nào nữa?

...
