# Deployment and rollback ledger

| Environment | URL or configuration | Scope and evidence |
|---|---|---|
| Public replay | https://opsassist-ai-fawn.vercel.app/ | Existing production deployment dpl_33sMEKeJoE7Fp2cP35pvDHyR83gX. No candidate promotion. |
| Protected candidate | https://opsassist-g24vzf106-aahana-ahir-s-projects.vercel.app/sandbox | Deployment dpl_7Gu9oH4ntFgtFa38kAQ5wzqEZGaw. Direct frontend and Python function upload from local source revision 1edc514fb6c2d616ce75ffd81db6b943b3712de5. Fresh, disposable server inference. Authentication to Vercel may be required. |
| Durable staging drill | Local Uvicorn, one worker, disposable PostgreSQL 16.2 | Auth-disabled loopback operator profile. Full simulated lifecycle, approval, retry, verification, audit and restore were tested here. No cloud-persistence claim. |

Preview evidence is under evidence/final-hosted-response.json. Code and evidence are versioned separately so recording a deployment ID does not change the deployed source. The packaged Git bundle preserves the reviewed-baseline and sandbox-candidate branches, including upstream history. To inspect it, run git clone -b sandbox-candidate OpsAssist-history.bundle OpsAssist. For changes since the reviewed version use git diff reviewed-baseline..sandbox-candidate. The archive includes a working source tree as well.

The configured Railway API previously returned an application-not-found response. Use authenticated backend credentials and a durable staging database on the intended host before enabling hosted approvals. The preview uses the standard-library diagnostic function so it cannot change infrastructure. No hosting account secrets are included.

Rollback: retain the existing production alias. If promotion is later approved, verify the chosen candidate revision, run the authenticated durable workflow and record its incident ID before promotion. For a regression, assign production back to the known public deployment above. Use the database drill to rehearse the migration downgrade and restore before changing real data.

Final hosted test: a Chromium session loaded the real deployed page and JavaScript through an HTTP transport relay for Vercel preview protection. Clicking Run investigation returned a fresh server-generated incident with an observation cutoff and inspectable logs. Interrupting the next API request displayed an error and cleared stale results. A separate authenticated POST returned ten evidence records. This validates the hosted diagnosis path only.
