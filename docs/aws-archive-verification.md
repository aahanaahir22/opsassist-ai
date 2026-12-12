# S3 archive verification

Tested 4 December 2026. Starting revision: `1c718924c95a975f8a31255e29136412c6c9b065`.

| Check | Environment | Observed result |
|---|---|---|
| Original API suite | Local CPython 3.12, SQLite | 36 passed |
| Original synthetic checkout via FastAPI TestClient | Local demo profile | Full investigation ranked with four evidence records. At the 09:38:00Z cutoff it returned no matches and no evidence. |
| Archive restart drill | Local Uvicorn, SQLite, Moto S3-compatible HTTP substitute, locally signed JWT and test JWKS | POST 200. Same-revision retry matched the original bytes. A new Uvicorn process returned the same bytes via GET 200. The stored JSON matched the API report. Anonymous API GET returned 401. |
| Live AWS storage and unsigned object GET | Pending | Disposable AWS account/profile and a live reviewer token were unavailable. No AWS resources provisioned. |
| CloudWatch | Pending | Requires an existing authorized AWS-hosted backend with logging configured. |

Commands from repository root after installing `apps/api[dev]`:

```bash
PYTHONPATH=apps/api python -m pytest apps/api/tests -q
PYTHONPATH=apps/api python -m mypy apps/api/app
python -m pip install 'moto[server]>=5,<6'
python scripts/check_archive_restart.py
```

The local restart drill used a disposable database and emulator, never live AWS. It printed `process_restarted=true`, `exact_http_response_match=true` and `stored_json_equal=true`. The matching HTTP SHA-256 for that run was `0ad74444d4dcea05c3f77c2486c0daf2ede6ecb37d6c74937ae4eaabd7988b1b`. A rerun creates a new incident and archive timestamp and therefore produces a new checksum.
