# Triage summary

| Issue | Category | Severity | Top suspected deploy | Runbook | Rollback |
|---|---|---|---|---|---|
| PROD-4487 | incident | P1 | tenant-config-service v3.2.1 (0.80) | payment-service-degraded.md | yes |
| PROD-4498 | incident | P2 | - | auth-502-windows.md | no |
| PROD-4506 | feature_request | P3 | - | - | no |
| PROD-4519 | incident | P2 | signing-service v2.1.4 (0.30) | cdn-upload-latency.md | no |
| PROD-4521 | incident | P0 | payment-service v4.8.2 (0.93) | payment-service-degraded.md | yes |

## PROD-4487 — P1 (incident)

Acme Corp (2,400 seats) has been unable to complete checkout since 07:25Z. The issue is tenant-specific and affects one tenant, so it is P1 under the runbook. It most likely follows the 07:12Z tenant-config-service v3.2.1 flag change enabling guest-checkout for cohort B. That flag exposes the guest-checkout path from payment-service v4.8.2, which probably triggers the known NPE at line 142. Roll back the flag change to v3.2.0 and hotfix the null check. PROD-4519 (slow mobile image uploads) shows no evidence of a shared root cause and is not linked.

**Root cause:** Probable cause: the tenant-config-service v3.2.1 flag change enabled 'guest-checkout' for cohort B, including Acme Corp, at 07:12Z. That activated the guest checkout code path shipped in payment-service v4.8.2. The path likely hits the runbook's known unfixed NPE at PaymentService.java:142, where customer.savedPaymentMethod is null in the guest checkout flow. The result is the payment confirmation step hanging with a spinner. This is inferred from timing, tenant scope and the runbook. It has not been confirmed with a stack trace or logs. The frontend v12.4.1 pricing copy change is unrelated.

**Suspected deploys:**
- tenant-config-service v3.2.1 (confidence 0.80): Deployed 07:12:08Z, about 13 minutes before the 07:25Z onset. It enabled the 'guest-checkout' flag for cohort B, which includes Acme Corp. Other customers are unaffected, which fits a tenant-scoped activation. The timing and tenant scope both match.
- payment-service v4.8.2 (confidence 0.60): Deployed 2026-05-19T14:04Z and added guest checkout support. It is the likely carrier of the latent bug. The runbook's known NPE at PaymentService.java:142 affects customers in the guest checkout flow, where savedPaymentMethod is null. It stayed dormant until the flag turned the path on for Acme. It is not the trigger on its own, because the failure began only after the flag change and only for the flagged tenant. This is not confirmed: no stack trace is attached.

**Recommended fix:**
1. Immediately roll back tenant-config-service to v3.2.0, or disable the 'guest-checkout' flag for cohort B. This is the fastest, lowest-risk mitigation and restores Acme's checkout without touching payment-service.
2. Confirm in payment-service logs for Acme's tenant that there is an NPE at PaymentService.java:142 starting about 07:25Z. Also check for timeouts on processCharge.
3. Ship the runbook hotfix: add a null check at PaymentService.java:142 that falls back to the request's paymentMethodToken. Do this before re-enabling guest-checkout for any cohort.
4. Before re-enabling the flag, test the guest checkout flow in staging. Roll the flag out gradually, not to a whole cohort at once.
5. Have the CSM tell Acme's CTO that the cause is identified and a mitigation is in progress. Verify with Acme that checkout completes after the flag revert.
6. Do not roll back payment-service unless the flag revert fails to resolve the problem. Other tenants are unaffected.

**Runbook:** payment-service-degraded.md  
**Rollback recommended:** yes  
**Notify:** #payments-oncall, customer-success (CSM for Acme Corp), tenant-config-service owners

## PROD-4498 — P2 (incident)

Three self-resolving 25-35s 502 windows on POST /auth/login in 24h, with LB upstream timeouts, no pod restarts and no deploys. This matches the auth-502-windows.md runbook (connection pool exhaustion, auth-service → users-db). No deploy is blamed. Severity is P2 because the windows are intermittent, short and self-recovering, and the issue states no multi-region or revenue-wide scope. Escalate if the windows become longer or more frequent, or if they span regions. None of the other open issues share this root cause: PROD-4519 is upload latency, PROD-4487 and PROD-4521 are checkout/PaymentService, and PROD-4506 is a feature request.

**Root cause:** Most likely connection pool exhaustion on the auth-service → users-db link. This is not yet confirmed. The evidence fits the runbook: 25-35s self-resolving 502 windows on POST /auth/login, upstream timeouts in LB logs, no pod restarts, and no deploys in the windows. The runbook says auth-service holds DB connections for the full duration of the intentionally slow bcrypt check, so load spikes can drain the pool (default DB_POOL_SIZE 30) faster than it refills. Confirmation requires db_pool_idle metrics during a window. No deploy or config change is implicated, since the candidate deploy list is empty and the reporter states there were no deploys.

**Recommended fix:**
1. Confirm the cause: on an auth-service pod run `curl localhost:9090/metrics | grep db_pool` and check whether db_pool_idle is 0 during a 502 window. Check historical metrics for the 3 windows if they are available.
2. Short-term, if confirmed: raise DB_POOL_SIZE in auth-service/config/prod.yaml from 30 to 60 and redeploy. First confirm that users-db can handle the extra connections.
3. Long-term: migrate password hashing from bcrypt to argon2id, tracked in PROD-4221, to shorten connection hold time.
4. Do NOT scale up auth-service pods, because more pods drain the same DB pool faster.
5. Do NOT increase the load balancer timeout, because that only hides the symptom.
6. Add an alert on db_pool_idle == 0 so the next window is captured with evidence.

**Runbook:** auth-502-windows.md  
**Rollback recommended:** no  
**Notify:** auth-service on-call, platform/database team (users-db)

## PROD-4506 — P3 (feature_request)

PROD-4506 is a feature request, not an incident. It asks for configurable concurrency (max_concurrency, default 1) in WorkerPool, plus dispatcher support and a back-pressure signal, for the ingestion pipeline. No deploy is implicated, because the auth-service v6.0.0 candidate is unrelated. No runbook applies. Other open issues (PROD-4519, PROD-4487, PROD-4521) have different root causes and are not linked. Triaged as P3 backlog.

**Root cause:** Not an incident. This is a feature proposal to add a max_concurrency setting (default 1) to WorkerPool, with dispatcher support and a back-pressure signal, so the new ingestion pipeline can run up to 8 concurrent batches. The issue describes no failure, error or degradation. The auth-service v6.0.0 candidate deploy is only a time-proximity heuristic match. It touches session storage and has no connection to the worker pool. Neither runbook applies: one covers payment-service degradation and the other covers login 502 windows.

**Recommended fix:**
1. Route to the owning team's backlog for design review of WorkerPool max_concurrency (default 1 to preserve current behaviour).
2. Update the dispatcher to honour max_concurrency.
3. Define the back-pressure signal, e.g. queue depth or a rejected/blocked callback.
4. Add tests for concurrency up to 8 and for the default of 1.
5. Check downstream limits such as DB connection pools before enabling higher concurrency for the ingestion pipeline.

**Runbook:** -  
**Rollback recommended:** no  
**Notify:** priya.shah@bts-synthetic.example

## PROD-4519 — P2 (incident)

Mobile product-photo uploads (iOS and Android) take 30-60s, and POST /uploads/images latency has tripled. There are no backend errors and the CDN dashboard looks normal. This is a degradation, not an outage, so I set P2 pending the regional breakdown. Raise to P1/P0 if all regions are affected and uploads start failing. signing-service v2.1.4 (TTL reduced via config) is a low-confidence suspect (0.3) because the slowness began before that deploy and the deploy is outside the runbook's 6-hour window. Rollback is not recommended yet. Next step is to compare latency by region and check signing and CDN config drift. No other open issues are linked.

**Root cause:** Not confirmed. Upload latency on POST /uploads/images has tripled, with no backend errors and a normal CDN dashboard. This matches the cdn-upload-latency runbook pattern. Candidates are (a) CDN config drift or a vendor update, (b) an ISP routing issue, or (c) the signed-URL TTL change in signing-service v2.1.4. The onset (~2 days ago, intermittent) predates the v2.1.4 deploy, and the deploy falls outside the runbook's 6-hour window. The TTL change is therefore at most a contributing factor to the 'now consistent' phase. The runbook's first check (latency by region) has not been done, so the cause cannot yet be assigned.

**Suspected deploys:**
- signing-service v2.1.4 (confidence 0.30): Config-only deploy (config/prod.yaml) that reduced the pre-signed URL TTL, which the cdn-upload-latency runbook lists as a possible cause of upload stalls. However, the evidence is weak. The issue says slowness began intermittently about 2 days ago, which is before this deploy (2026-05-17T11:22Z, ~22h before the report). The deploy is also well outside the runbook's 6-hour correlation window. It could explain the shift to 'consistent' slowness, but that is not established.

**Recommended fix:**
1. Run the runbook's first check: compare POST upload latency by region in the CDN dashboard (Uploads → POST). If only one region is bad, file with the CDN vendor. If all regions are bad, it is our problem and the severity should be raised.
2. Check for a CDN vendor update or config drift starting around 2026-05-16, which is when the intermittent slowness began.
3. Check signing-service signature-validation latency and the URL TTL expiry/retry rate for upload requests since 2026-05-17T11:22Z. If uploads are stalling on signature validation or retrying after expiry, v2.1.4 is contributing.
4. If the TTL is implicated, set URL_TTL_SECONDS in signing-service/config/prod.yaml to 3600 (or roll back to v2.1.3) in coordination with security. v2.1.4 was a deliberate security-review change, so do not revert it before evidence supports it.
5. Collect client-side timing (mobile app upload traces) to separate time spent on signing, on the CDN edge, and on the origin.

**Runbook:** cdn-upload-latency.md  
**Rollback recommended:** no  
**Notify:** mobile-oncall, platform-oncall, signing-service-owners, cdn-vendor-liaison, customer-support

## PROD-4521 — P0 (incident)

P0: /checkout p99 rose from 800ms to 8.2s and the error rate is up 340% in us-east-1 and eu-west-2, affecting about 2,400 active checkouts. The cause is an NPE at PaymentService.java:142, introduced by payment-service v4.8.2 (guest checkout, deployed 14 minutes before the alert). Roll back to v4.8.1 and hotfix with a null check. PROD-4487 (Acme Corp checkout failure) very likely shares this root cause. PROD-4519 (slow image uploads) is unrelated.

**Root cause:** The payment-service v4.8.2 guest checkout change introduces guest flows where customer.savedPaymentMethod is null. PaymentService.processCharge dereferences it at line 142 without a null check, which throws an NPE. This is the known bug described in the runbook. The errors are in two regions (us-east-1 and eu-west-2) with about 2,400 active checkouts affected, so it is a code regression and not a regional or upstream problem. Stripe status and DB pool exhaustion were not checked and should be quickly ruled out, but the trace and deploy timing point strongly at the deploy.

**Suspected deploys:**
- payment-service v4.8.2 (confidence 0.93): Deployed 14:04:11Z, about 14 minutes before the alert at 14:18:23Z, which matches the 14-minute latency ramp. The release is 'Add guest checkout support' and changes PaymentService.java, PaymentController.java and CheckoutRequest.java, the same classes in the stack trace (PaymentService.processCharge:142, PaymentController.charge:67). The runbook documents the NPE at line 142 as the known bug where customer.savedPaymentMethod is null in the guest checkout flow. It is the only candidate deploy and a rollback target (v4.8.1) is available.

**Recommended fix:**
1. Roll back payment-service from v4.8.2 to the last known good v4.8.1 immediately.
2. Page #payments-oncall now.
3. Ship a hotfix: add a null check at PaymentService.java:142 that falls back to the request's paymentMethodToken when customer.savedPaymentMethod is null. Add a regression test for the guest checkout path, then redeploy.
4. After rollback, confirm that /checkout p99 returns to about 800ms and the error rate returns to baseline in both us-east-1 and eu-west-2.
5. Quickly confirm status.stripe.com and the payment-service connection pool metrics are healthy to rule out secondary causes.
6. Link PROD-4487 (Acme Corp cannot complete checkout) to this incident and have the CSM notify Acme once the fix is confirmed. PROD-4519 (slow image uploads) is unrelated: it has a different symptom, opened before the deploy, and matches the cdn-upload-latency runbook.

**Runbook:** payment-service-degraded.md  
**Rollback recommended:** yes  
**Notify:** #payments-oncall, payment-service owners, incident commander, CSM for Acme Corp (PROD-4487)
