# Private S3 evidence archive

## Runtime and permissions

The public Vercel replay and serverless investigation do not use the archive. Run the authenticated FastAPI backend locally or on an existing approved host. The archive is disabled when the bucket setting is empty. Enable Auth0 and use a reviewer token for the incident's organization. Reads require `incidents:read`; writes also require `incidents:write`. Anonymous demo mode cannot access either route. See [authentication](authentication.md).

```mermaid
flowchart LR
    A["Authenticated reviewer"] --> B["FastAPI and tenant check"]
    C["Investigation and stored diagnosis"] --> B
    B --> D["Versioned evidence summary"]
    D --> E["Private Amazon S3"]
```

[Archive service](../apps/api/app/services/evidence_archive.py) · [FastAPI routes](../apps/api/app/api/v1/routes.py) · [Archive tests](../apps/api/tests/test_evidence_archive.py) · [Restart drill](../scripts/check_archive_restart.py) · [Verification record](aws-archive-verification.md)

The object contains a schema version, content-derived report ID, incident ID, pseudonymous tenant scope, observation cutoff, original archive time, deterministic diagnosis decision, scores and resolvable evidence references. The export applies the existing redactor to service labels and restricts them to known synthetic labels. Raw log messages, identities, headers, tokens and remediation state are omitted. The tenant scope derives from the validated session. GET authorizes the incident before accessing storage. It works after process restart as long as the same incident database and bucket are available.

A revision covers the canonical, privacy-filtered evidence snapshot. S3's conditional create prevents replacement under concurrent retries. A same-revision retry returns the stored report and original timestamp. A changed evidence snapshot or cutoff creates a separate key. A permission denial or timeout returns a sanitized error and does not change the investigation. A concurrent S3 conflict returns a retryable 503. A missing incident or a confirmed missing object returns 404. With the Get/Put-only policy S3 can return AccessDenied for a missing object. The application treats that ambiguous response as storage denial. Invalid stored JSON, schema, references, or revision digest produce 502. Applied AWS encryption, versioning and policies require live verification.

## Provision and configure an approved AWS test

[CloudFormation template](../infra/aws/evidence-archive.yml) creates an S3 bucket with Block Public Access, SSE-S3, versioning and TLS-only transport, plus a managed IAM policy restricted to GetObject and PutObject on the archive prefix. It creates no compute or network infrastructure. S3 storage (including retained versions) and requests are billable. Choose an approved profile, region and stack name before deploying.

```bash
export AWS_PROFILE=opsassist-test
export AWS_REGION=us-east-1
stack=opsassist-archive-test
aws cloudformation deploy --stack-name "$stack" \
  --template-file infra/aws/evidence-archive.yml --capabilities CAPABILITY_IAM
aws cloudformation describe-stacks --stack-name "$stack" \
  --query 'Stacks[0].Outputs' --output table
```

Attach the output policy ARN to the backend's existing execution role. Use an instance role on EC2, a task role on ECS, or a short-lived AWS CLI profile for local testing. The SDK uses its credential chain. Set the following in the backend environment, using stack outputs for the bucket, region and prefix. Never pass AWS credentials to the browser or bake them into the image.

```bash
export OPSASSIST_ARCHIVE_S3_BUCKET='<BucketName>'
export OPSASSIST_ARCHIVE_S3_REGION='<Region>'
export OPSASSIST_ARCHIVE_S3_PREFIX='<Prefix>'
export OPSASSIST_AUTH_REQUIRED=true
export OPSASSIST_AUTH0_DOMAIN='<tenant-domain>'
export OPSASSIST_AUTH0_AUDIENCE='<api-audience>'
export OPSASSIST_DATA_DIR="$PWD/data"
export OPSASSIST_DATABASE_URL='sqlite:///./archive-test.db'
PYTHONPATH=apps/api uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Install the backend per the README first. The SQLite file lets the local process restart preserve incident authorization. For a hosted drill, reuse the intended host's durable database and migration procedure.

## Run a synthetic investigation, archive it and restart

In a second Bash terminal, supply a short-lived reviewer access token. Avoid shell tracing. The helper puts the authorization header through curl's stdin rather than into the command line.

```bash
base=http://127.0.0.1:8000/api/v1
read -rsp 'Reviewer access token: ' token; echo
api() { printf 'header = "Authorization: Bearer %s"\n' "$token" | curl -fsS --config - "$@"; }
incident=$(api -H 'Content-Type: application/json' -d '{"scenario_id":"checkout_pool_exhaustion"}' \
  "$base/incidents/simulate" | python -c 'import json,sys; print(json.load(sys.stdin)["id"])')
path="$base/incidents/$incident"
api -X POST "$path/investigate" | python -c 'import json,sys; d=json.load(sys.stdin)["incident"]["diagnosis"]; print(d["decision"], len(d["evidence"]), "evidence records")'
api -X POST "$path/archives" > archived.json
report=$(python -c 'import json; print(json.load(open("archived.json"))["report_id"])')
api -X POST "$path/archives" > retried.json
cmp archived.json retried.json
```

Expected: `ranked 4 evidence records`, HTTP 200 on both archive requests, the same report ID and an identical body. For an abstention, POST to `$path/investigate?cutoff=2026-08-29T09:38:00Z` before archiving. The result is `no_matches` with no evidence, and a distinct report ID.

Stop Uvicorn and restart it with the same settings. Then retrieve the original archive:

```bash
api "$path/archives/$report" > retrieved.json
cmp archived.json retrieved.json
sha256sum archived.json retrieved.json
curl -sS -o /dev/null -w '%{http_code}\n' "$path/archives/$report"
unset token
```

Expected: matching checksums and HTTP 401 without the token. For the live AWS check, use the authorized report scope to identify the object, then compare its JSON with the retrieved JSON.

```bash
scope=$(python -c 'import json; print(json.load(open("archived.json"))["tenant_scope"])')
key="$OPSASSIST_ARCHIVE_S3_PREFIX/v1/$scope/$incident/$report.json"
aws s3api get-object --bucket "$OPSASSIST_ARCHIVE_S3_BUCKET" --key "$key" stored.json >/dev/null
diff <(python -m json.tool --sort-keys stored.json) <(python -m json.tool --sort-keys retrieved.json)
aws s3api get-object --no-sign-request --bucket "$OPSASSIST_ARCHIVE_S3_BUCKET" --key "$key" anonymous.json
```

Expected: empty diff and AccessDenied for unsigned S3 access. Record the tested commit, date, services, restart and hashes. If the host already exports to CloudWatch, check events `archive.write` and `archive.read` using the report ID. Leave account details, credentials, bucket name and full object keys out of public evidence.

## Cleanup

Use the test administrator, rather than the backend role, to detach the stack policy and delete the disposable stack. The bucket is retained by design. If explicitly approved for deletion, empty every object version and delete marker in that specific test bucket using the S3 console and then delete the bucket. Verify the bucket name and never run cleanup on a shared archive.
