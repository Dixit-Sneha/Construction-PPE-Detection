# Testing & Quality Verification Guide — SiteGuard

---

## 1. Running the Automated Test Suite

```bash
# Full unit + integration + security test suite
pytest tests/ -q

# With coverage report
pytest tests/ --cov=app --cov-report=term-missing
```

All HTTP integration suites run via `httpx.AsyncClient` + `ASGITransport` against isolated in-memory SQLite (`sqlite+aiosqlite:///:memory:`) with mocked detector fixtures ([tests/conftest.py](../tests/conftest.py)). Camera lifecycle and reconnect tests run against an in-memory `_FakeCameraSource` exercising the real `CameraManager`.

---

## 2. Static Analysis, Dependency Audit & Benchmarks

```bash
ruff check app/ scripts/ tests/
bandit -r app/ -ll -q
pip-audit --local
python scripts/benchmark.py --frames 20
```

---

## 3. Verified Latest Test Results (2026-12-06)

- **`pytest tests/ -q`**: **`87 passed in 13.06s`** (`0` failed, `0` skipped) across 14 unit and integration test modules.
- **`ruff check`**: All active checks passed on modified/core Python modules.
- **`bandit -r app/ -ll -q`**: Exit `0` (zero Medium or High severity findings).
- **`pip-audit --local`**: No known vulnerabilities found.
- For full per-suite breakdowns and ONNX vs. PyTorch benchmark tables, see [testing/TESTING_AND_EVALUATION.md](testing/TESTING_AND_EVALUATION.md).

---

## 4. Known Untested Areas

- Real physical LAN RTSP IP cameras and physical USB webcams (verified via SSRF/TCP preflight, local `.avi` decoding, and `_FakeCameraSource` lifecycle isolation).
- Quantitative `mAP@50`, Precision, and Recall metrics on a held-out locally labeled multi-site dataset.
- Automated Playwright end-to-end UI tests covering interactive polygon drawing and modal camera submission flows.
