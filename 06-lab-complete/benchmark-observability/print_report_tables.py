"""
In các hàng bảng Markdown cho BENCHMARK_REPORT.md, đọc thẳng từ file kết quả đã lưu,
để số trong báo cáo khớp đúng file JSON / CSV nộp kèm (không chép tay).

Chạy từ thư mục benchmark-observability/:
    python print_report_tables.py

File nào chưa có thì hàng đó in "(chưa có file ...)".
"""
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPORTS = HERE / "develop" / "reports"
RESULTS = HERE / "production" / "benchmark-results"


def load_json(name: str):
    path = REPORTS / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def missing(path: Path) -> str:
    return f"(chưa có file {path.relative_to(HERE).as_posix()})"


def section_2_1(slo_p95_ms=500, slo_error_rate=0.02):
    print("### 2.1 Concurrency vs latency (agent v2)\n")
    print("| Concurrency | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Error rate | SLO |")
    print("|---|---|---|---|---|---|---|")
    for c in (1, 10, 50, 100):
        name = f"load_v2_c{c}.json"
        r = load_json(name)
        if r is None:
            print(f"| {c} | {missing(REPORTS / name)} | | | | | |")
            continue
        lat = r["latency_ms"]
        ok = lat["p95"] <= slo_p95_ms and r["error_rate"] <= slo_error_rate
        print(f"| {c} | {r['rps']} | {lat['p50']} | {lat['p95']} | {lat['p99']} | "
              f"{r['error_rate'] * 100:.2f}% | {'✅ PASS' if ok else '❌ FAIL'} |")
    print()


def section_2_2():
    print("### 2.2 Tail latency\n")
    print("| `MOCK_SLOW_RATE` | avg (ms) | p95 (ms) | p99 (ms) |")
    print("|---|---|---|---|")
    for rate, label in (("0", "0"), ("0.03", "0.03 (mặc định)"), ("0.1", "0.1")):
        name = f"load_v2_slow_{rate}.json"
        r = load_json(name)
        if r is None:
            print(f"| {label} | {missing(REPORTS / name)} | | |")
            continue
        lat = r["latency_ms"]
        print(f"| {label} | {lat['avg']} | {lat['p95']} | {lat['p99']} |")
    print()


def section_3():
    print("## 3. Benchmark chất lượng\n")
    files = ("eval_v1.json", "eval_v2.json", "eval_v2_fixed.json")
    reports = [load_json(f) for f in files]
    for f, r in zip(files, reports):
        if r is None:
            print(f"{missing(REPORTS / f)}")

    def cell(r, fn):
        return "" if r is None else fn(r)

    rows = [
        ("Accuracy", lambda r: f"{r['accuracy'] * 100:.1f}% ({r['passed']}/{r['total']})"),
        ("Avg tokens / câu", lambda r: str(r["avg_tokens"])),
        ("Tổng cost (USD)", lambda r: f"{r['total_cost_usd']:.6f}"),
        ("Cost / câu đúng (USD)",
         lambda r: "—" if r["cost_per_correct_usd"] is None else f"{r['cost_per_correct_usd']:.8f}"),
        ("Quality gate",
         lambda r: "PASS" if r.get("quality_gate", {}).get("passed") else "FAIL"),
    ]
    print("| Chỉ số | Agent v1 | Agent v2 | Agent v2 (sau khi sửa KB) |")
    print("|---|---|---|---|")
    for label, fn in rows:
        print(f"| {label} | " + " | ".join(cell(r, fn) for r in reports) + " |")

    v2 = reports[1]
    if v2 is not None:
        wrong = [x for x in v2["results"] if not x["passed"]]
        print("\nCâu v2 trả lời sai ban đầu (từ eval_v2.json):\n")
        print("| ID | Keyword bị thiếu |")
        print("|---|---|")
        for x in wrong:
            print(f"| {x['id']} | {', '.join(x.get('missing_keywords', [])) or x.get('error', '')} |")
    print()


def section_5():
    print("## 5. Benchmark scaling\n")
    print("| Số instance | RPS | p50 (ms) | p95 (ms) | p99 (ms) | Failures |")
    print("|---|---|---|---|---|---|")
    for n in (1, 3):
        path = RESULTS / f"scale_{n}_stats.csv"
        if not path.exists():
            print(f"| {n} | {missing(path)} | | | | |")
            continue
        with path.open(encoding="utf-8") as f:
            rows = [row for row in csv.DictReader(f) if row.get("Name") == "Aggregated"]
        if not rows:
            print(f"| {n} | (không thấy hàng Aggregated trong CSV) | | | | |")
            continue
        row = rows[0]
        rps = float(row["Requests/s"])
        print(f"| {n} | {rps:.2f} | {row['50%']} | {row['95%']} | {row['99%']} | "
              f"{row['Failure Count']} / {row['Request Count']} |")
    print()


if __name__ == "__main__":
    section_2_1()
    section_2_2()
    section_3()
    section_5()
