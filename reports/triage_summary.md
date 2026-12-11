# Triage summary

| Issue | Category | Severity | Top suspected deploy | Runbook | Rollback |
|---|---|---|---|---|---|
| PROD-4487 | incident | P1 | tenant-config-service v3.2.1 (0.85) | payment-service-degraded.md | yes |
| PROD-4498 | incident | P2 | - | auth-502-windows.md | no |
| PROD-4506 | feature_request | P3 | - | - | no |
| PROD-4519 | incident | P2 | signing-service v2.1.4 (0.30) | cdn-upload-latency.md | no |
| PROD-4521 | incident | P0 | payment-service v4.8.2 (0.92) | payment-service-degraded.md | yes |

## PROD-4487 — P1 (incident)

P1, one tenant affected: no Acme Corp user (2,400 seats) can complete checkout since 07:25 UTC. The likely trigger is tenant-config-service v3.2.1 (07:12 UTC), which enabled the 'guest-checkout' flag for cohort B, including Acme. That exposes the known NPE at PaymentService.java:142 in the guest-checkout path from payment-service v4.8.2, which is also tracked in PROD-4521. Roll back the flag (tenant-config v3.2.0) now, confirm in Acme-scoped logs, and ship the null-check hotfix before re-enabling.

**Root cause:** Probable cause (not yet confirmed with Acme-specific logs): tenant-config-service v3.2.1 turned on the 'guest-checkout' feature flag for cohort B, which includes Acme Corp, at 07:12 UTC. That sends Acme's checkouts down the guest-checkout path added in payment-service v4.8.2. That path has a known unfixed NPE at PaymentService.java:142 (customer.savedPaymentMethod is null), so the payment confirmation step fails or hangs, which shows up as a spinner that never resolves. The same bug appears in open issue PROD-4521.

**Suspected deploys:**
- tenant-config-service v3.2.1 (confidence 0.85): Deployed 2026-05-20T07:12:08Z, 13 min before Acme's 07:25 UTC onset. Only change is feature-flags/cohort-b.yaml enabling 'guest-checkout' for cohort B, which explicitly includes Acme Corp. This matches the tenant-specific scope (other customers unaffected).
- payment-service v4.8.2 (confidence 0.65): 'Add guest checkout support' (2026-05-19T14:04Z) introduced the guest-checkout code path. Runbook step 4 documents an unfixed NPE at PaymentService.java:142 where customer.savedPaymentMethod is null in the guest flow; PROD-4521 shows that exact NPE starting 14 min after this deploy. The flag deploy likely exposed Acme to this latent bug.

**Recommended fix:**
1. Immediate mitigation: roll back tenant-config-service to v3.2.0, or turn off the 'guest-checkout' flag for cohort B/Acme Corp. This should restore Acme's checkout without touching other tenants.
2. Verify: check payment-service logs filtered to Acme's tenant ID for NullPointerException at PaymentService.java:142 since 07:12 UTC. Then confirm Acme's checkout success rate recovers after the flag is off.
3. Per runbook step 2/3, quickly rule out a Stripe status problem and DB connection pool exhaustion.
4. Permanent fix (runbook step 4): add a null check at PaymentService.java:142 that falls back to the request's paymentMethodToken when customer.savedPaymentMethod is null. Ship it as a payment-service hotfix before turning guest-checkout back on for any cohort.
5. Link this ticket with PROD-4521 (same NPE/guest-checkout root cause) and pause any further guest-checkout cohort rollouts until the hotfix ships.
6. Give the CSM a status update before the 25-minute call with Acme's CTO: mitigation is in progress via flag rollback.

**Runbook:** payment-service-degraded.md  
**Rollback recommended:** yes  
**Notify:** payments-oncall, Acme Corp CSM / customer-success@bts-synthetic.example, tenant-config-service owners, tom.bryce@bts-synthetic.example

## PROD-4498 — P2 (incident)

Short, self-resolving 502 windows (25-35s, 3 in 24h) on POST /auth/login, caught by synthetic monitoring, with LB upstream timeouts and no pod restarts. No deploys in the previous 7 days. This matches runbook auth-502-windows.md, which points to auth-service → users-db connection pool exhaustion caused by connections held during bcrypt. Not related to the open upload-latency (PROD-4519) or checkout NPE (PROD-4521) tickets. Next: check the db_pool_idle metric to confirm, then raise DB_POOL_SIZE from 30 to 60. No rollback, since no deploy is involved. Severity P2: logins fail for everyone during each window, but the failures are short and fix themselves, and the ticket doesn't say how many regions or tenants are affected. Raise to P1 if windows become more frequent or longer.

**Root cause:** Suspected (not yet confirmed) connection pool exhaustion on the auth-service → users-db link. The auth service keeps a DB connection open during the slow bcrypt hash check, so during load spikes the pool (DB_POOL_SIZE=30) runs out. Requests then wait, the load balancer times out and returns 502s, and the problem clears once the spike passes. Evidence: the symptoms match auth-502-windows.md exactly (502 bursts of 20-60s on POST /auth/login, upstream timeouts in LB logs, no deploys, no pod restarts). The runbook says this is the cause 95% of the time. No deploys were found in the 7 days before the ticket was opened, so no deploy is suspected.

**Recommended fix:**
1. Confirm: during or right after a 502 window, run `curl localhost:9090/metrics | grep db_pool` on auth-service pods. If db_pool_idle == 0, pool exhaustion is confirmed. Compare the times of the 3 synthetic 502 windows with login traffic spikes.
2. Short-term: raise DB_POOL_SIZE in auth-service/config/prod.yaml from 30 to 60 and redeploy. First check that users-db max_connections can handle (pods × 60).
3. Long-term: move password hashing from bcrypt to argon2id so connections are held for less time (tracked in PROD-4221). Also consider releasing the DB connection before the hash check.
4. Do NOT scale up auth-service pods: that drains more of the same DB. Do NOT raise the LB timeout: that only hides the symptom.
5. If db_pool_idle is not 0 during the windows, look at other causes: users-db latency/locks and LB health check settings.

**Runbook:** auth-502-windows.md  
**Rollback recommended:** no  
**Notify:** auth-service on-call, users-db / database on-call

## PROD-4506 — P3 (feature_request)

PROD-4506 is a feature request, not an incident. It proposes WorkerPool.max_concurrency (default 1) and dispatcher changes to allow up to 8 concurrent batches, plus a back-pressure signal. No recent deploy, runbook, or open issue relates to the worker pool. The only deploy in the 72h window (auth-service v6.0.0, Redis session storage) is unrelated. Open issues PROD-4519, 4521, 4498, and 4487 have different symptoms and no shared cause with this ticket.

**Root cause:** Not an incident. The ticket asks for a new capability: the worker pool currently serialises batch jobs, and the new ingestion pipeline needs up to 8 concurrent batches. No production fault is described.

**Recommended fix:**
1. Add a max_concurrency setting to WorkerPool, defaulting to 1 so current behaviour is unchanged.
2. Update the dispatcher to honour max_concurrency, capping in-flight batches at the configured value.
3. Add a simple back-pressure signal (for example, a queue-depth or saturation metric, or a blocking/rejecting submit when all slots are busy).
4. Add tests covering the default of 1, a value of 8, and back-pressure when slots are full.
5. Confirm with the ingestion pipeline owners that batch jobs are safe to run concurrently (shared resources, ordering, idempotency) before raising the value above 1 in production.

**Runbook:** -  
**Rollback recommended:** no  
**Notify:** priya.shah@bts-synthetic.example

## PROD-4519 — P2 (incident)

Mobile image uploads on iOS and Android now take 30-60s, and POST /uploads/images latency has tripled. There are no backend errors and CDN traffic looks normal, which matches the cdn-upload-latency.md runbook. The only recent deploy is signing-service v2.1.4, a config-only change that cut the signed-URL TTL. It is a weak suspect (confidence 0.3) because the symptoms began about 2 days ago, before that deploy, and the runbook's 6-hour window is not met. Rollback is not recommended yet. Check latency by region and the exact onset time first. A config revert is a low-risk follow-up if the data points at the TTL change. The runbook has no severity guide. I rated this P2 because it degrades a user-facing feature across platforms without errors or a stated outage.

**Root cause:** Not confirmed. Upload latency on POST /uploads/images has tripled on iOS and Android, with no backend errors and normal CDN traffic. This matches the cdn-upload-latency.md pattern. The possible causes are a CDN config drift or vendor update, an ISP routing issue, or a signed-URL TTL problem. The signing-service v2.1.4 TTL reduction (config-only) is the only recent deploy and may have worsened the problem. The onset about 2 days ago predates that deploy, so a separate cause, such as CDN path drift, probably started the intermittent slowness.

**Suspected deploys:**
- signing-service v2.1.4 (confidence 0.30): Only deploy in the 96h window. It changed config/prod.yaml to reduce the signed-URL TTL, and the runbook cdn-upload-latency.md names a signed-URL TTL problem as a possible cause. However, it went out 2026-05-17T11:22Z, about 22h before the ticket. The ticket says symptoms started intermittently about 2 days ago, which is before this deploy. The runbook's 6-hour deploy-to-onset window is also not met. The deploy cannot explain the earlier intermittent onset, though it could have made things worse (now consistent).

**Recommended fix:**
1. Follow the runbook's first check: compare upload latency by region on the CDN dashboard (Uploads → POST). If only one region is bad, open a case with the CDN vendor. If all regions are bad, treat it as our problem.
2. Pin down the exact onset time from POST /uploads/images latency metrics and compare it with the signing-service v2.1.4 deploy at 2026-05-17T11:22Z. Check whether latency stepped up at the deploy or was already elevated.
3. Check for recent CDN vendor config or edge changes around 2026-05-16.
4. Check signing-service logs and metrics for signature validation time, expired-URL retries and re-signing rates after v2.1.4.
5. If latency stepped up at the deploy, or the signing metrics show retries, restore URL_TTL_SECONDS to 3600 in signing-service/config/prod.yaml (runbook fix) or roll back to v2.1.3. Confirm the fix by watching upload latency.

**Runbook:** cdn-upload-latency.md  
**Rollback recommended:** no  
**Notify:** signing-service on-call, mobile platform team, CDN/infrastructure on-call, customer-support

## PROD-4521 — P0 (incident)

P0 checkout outage in us-east-1 and eu-west-2: NPE at PaymentService.java:142 after the payment-service v4.8.2 guest checkout deploy 14 minutes before the alert. This matches a known bug in the runbook. Roll back to v4.8.1, then ship a null-check hotfix.

**Root cause:** payment-service v4.8.2 (commit 9f4a1c8) added guest checkout. Guest customers have no saved payment method, so PaymentService.processCharge dereferences a null customer.savedPaymentMethod at PaymentService.java:142. That throws NullPointerException on /checkout, raises errors by 340% and pushes p99 latency from 800ms to 8.2s in us-east-1 and eu-west-2.

**Suspected deploys:**
- payment-service v4.8.2 (confidence 0.92): Deployed 2026-05-19T14:04:11Z, about 14 minutes before the ticket opened. That matches the '14 minutes' degradation window in the ticket. The deploy is 'Add guest checkout support' and changed PaymentService.java and PaymentController.java, the two frames in the stack trace. The runbook says an NPE at PaymentService.java:142 is the known bug where customer.savedPaymentMethod is null in the guest checkout flow, and this deploy added that flow. Rollback to v4.8.1 is available.

**Recommended fix:**
1. Page #payments-oncall now (P0: revenue path, multiple regions, ~2,400 checkouts affected).
2. Roll back payment-service from v4.8.2 to v4.8.1 (last known good; rollback available).
3. Watch /checkout p99 latency and error rate until they return to baseline (~800ms p99).
4. Prepare a hotfix before redeploying guest checkout: add a null check at PaymentService.java:142 that falls back to the request's paymentMethodToken when customer.savedPaymentMethod is null, plus tests for the guest flow.
5. If metrics don't recover after rollback, work through the rest of the runbook: Stripe status, then DB connection pool exhaustion (db.pool.max).
6. Not linked to PROD-4519 (slow mobile image uploads, opened earlier, different path).

**Runbook:** payment-service-degraded.md  
**Rollback recommended:** yes  
**Notify:** #payments-oncall, tom.bryce@bts-synthetic.example
