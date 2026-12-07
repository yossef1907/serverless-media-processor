# Tests

| Suite | Location | Runs without AWS? |
|---|---|---|
| Backend unit + handler tests (64 tests) | `backend/tests/` | Yes — moto mocks, Pillow + ffmpeg locally |
| Top-level unit smoke tests | `tests/unit/` | Yes |
| Mocked integration (API -> SQS handler -> S3/DynamoDB) | `tests/integration/test_api_mocked.py` | Yes — moto |
| Security (auth, cross-user, MIME, oversize, traversal) | `tests/security/` | Yes — moto |
| Load test plan (Locust, 20 jobs max) | `tests/performance/locustfile.py` | No — needs a deployed stack + Cognito token; **not run yet** |
| Live integration checklist | `tests/integration/INTEGRATION_CHECKLIST.md` | No — manual, post-deploy |

## Run

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt pytest moto
python -m pytest backend/tests tests -q
```

Expected (2026-12-07, local run): **64 backend tests passed** plus the
top-level suites. The load test and live checklist are intentionally
not executed here — no AWS account is connected (see PROJECT_STATUS.md);
running them would require deployment and would incur (small) AWS usage.
