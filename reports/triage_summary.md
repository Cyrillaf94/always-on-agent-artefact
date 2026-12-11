# Triage summary

| Issue | Category | Severity | Top suspected deploy | Runbook | Rollback |
|---|---|---|---|---|---|
| PROD-4487 | incident | P1 | tenant-config-service v3.2.1 (0.80) | payment-service-degraded.md | yes |
| PROD-4498 | incident | P2 | - | auth-502-windows.md | no |
| PROD-4506 | feature_request | P3 | - | - | no |
| PROD-4519 | incident | P2 | signing-service v2.1.4 (0.50) | cdn-upload-latency.md | no |
| PROD-4521 | incident | P0 | payment-service v4.8.2 (0.90) | payment-service-degraded.md | yes |

## PROD-4487 — P1 (incident)

Acme Corp (2,400 seats) cannot complete checkout since 07:25Z. It is tenant-specific, so P1 per the runbook. The most likely cause is tenant-config-service v3.2.1 enabling 'guest-checkout' for cohort B at 07:12Z, which exposes the guest-checkout NPE (PaymentService.java:142) shipped in payment-service v4.8.2. Recommend rolling back tenant-config-service to v3.2.0 now, then hotfixing the null check. Linked: PROD-4521 (same NPE in PaymentService at checkout). PROD-4498, PROD-4506 and PROD-4519 are unrelated.

**Root cause:** Likely a latent bug in payment-service v4.8.2 guest checkout, triggered by tenant-config-service v3.2.1 enabling the 'guest-checkout' flag for cohort B (including Acme Corp). The runbook's known NPE is at PaymentService.java:142, where customer.savedPaymentMethod is null in the guest checkout flow. The payment confirmation step would fail server-side and the UI spinner would never resolve. Timing fits: flag flipped 07:12Z, failures from 07:25Z, and only the flagged tenant is impacted. This is inferred from the deploy and runbook data. The stack trace still needs to be confirmed in payment-service logs for Acme requests.

**Suspected deploys:**
- tenant-config-service v3.2.1 (confidence 0.80): Deployed 07:12Z, ~13 min before Acme's checkout failures began (07:25Z). It enabled the 'guest-checkout' flag for cohort B, which includes Acme Corp. This explains why only this tenant is affected. It activates the guest-checkout code path for them.
- payment-service v4.8.2 (confidence 0.60): Deployed 2026-05-19 14:04Z with guest checkout support (PaymentService.java). It was dormant for Acme until the flag was flipped. The runbook names a known NPE at PaymentService.java:142 (null customer.savedPaymentMethod in the guest checkout flow). PROD-4521 (NPE in PaymentService at checkout, opened 14:18Z on 05-19, shortly after this deploy) is consistent. The latent bug is the underlying defect and the flag is the trigger. The stack trace is not yet confirmed for this issue.
- frontend v12.4.1 (confidence 0.03): Only a copy change on the pricing page. It has no link to the checkout payment confirmation step and does not explain the tenant-specific impact.

**Recommended fix:**
1. Immediately roll back tenant-config-service to v3.2.0 (last known good) to disable 'guest-checkout' for cohort B. This is the fastest, lowest-risk mitigation, and it should restore Acme checkout.
2. Confirm in payment-service logs that Acme requests show an NPE at PaymentService.java:142. Check that errors stop after the flag rollback.
3. Ship the runbook hotfix: add a null check at PaymentService.java:142 that falls back to the request's paymentMethodToken. Add a test for guest checkout without a saved payment method.
4. Do not re-enable the flag for cohort B until the hotfix is deployed and verified. Use a staged rollout (single tenant canary) next time.
5. Give CSM an update before the CTO call: cause identified, mitigation in progress.
6. Link PROD-4521 (same NPE root cause) and track the fix there.

**Runbook:** payment-service-degraded.md  
**Rollback recommended:** yes  
**Notify:** #payments-oncall, customer-success (CSM for Acme Corp), tenant-config-service owners, payment-service owners

## PROD-4498 — P2 (incident)

Three brief (25-35s) self-resolving 502 windows on POST /auth/login in 24h, with no deploys and no pod restarts. This matches the auth-502-windows.md runbook, which points to auth-service → users-db connection pool exhaustion. It is not yet confirmed with db_pool_idle metrics. No deploy is implicated and no rollback is needed. The fix is to confirm via metrics, then raise DB_POOL_SIZE from 30 to 60. Severity is P2 because the runbook has no severity guide, the windows are short, intermittent and self-resolving, and the issue doesn't state multi-region or sustained impact. Raise to P1/P0 if windows lengthen or become more frequent, or if the impact is confirmed across regions. None of the other open issues share this root cause. PROD-4487 and PROD-4521 are checkout/payment issues, PROD-4519 is upload latency, and PROD-4506 is a feature request.

**Root cause:** Probable connection pool exhaustion on the auth-service → users-db link, per the auth-502-windows.md runbook. Connections are held for the duration of the intentionally slow bcrypt check, so load spikes drain the pool faster than it refills. Evidence: three self-resolving 25-35s 502 windows on POST /auth/login, upstream timeouts in LB logs, no pod restarts, and no deploys in the windows. The candidate deploy list is empty, so no deploy is blamed. This is not yet confirmed: db_pool_idle has not been checked during a window.

**Recommended fix:**
1. Confirm the cause: on an auth-service pod run `curl localhost:9090/metrics | grep db_pool` and check whether db_pool_idle is 0 during a 502 window. Correlate with the synthetic monitor timestamps, and ideally add an alert on db_pool_idle == 0.
2. Short-term: raise DB_POOL_SIZE in auth-service/config/prod.yaml from 30 to 60 and redeploy. Confirm the users-db max connections can handle the larger pool across all pods.
3. Long-term: switch from bcrypt to argon2id, tracked in PROD-4221.
4. Do NOT scale up auth-service pods, because more pods drain the same DB pool faster.
5. Do NOT increase the load balancer timeout, because that only hides the symptom.
6. If db_pool_idle is not 0 during the windows, reopen the investigation, since the runbook cause would not hold. Then check users-db latency and LB upstream health.

**Runbook:** auth-502-windows.md  
**Rollback recommended:** no  
**Notify:** auth-service-oncall, platform-db-team

## PROD-4506 — P3 (feature_request)

Feature request, not an incident: add configurable parallelism (max_concurrency, default 1) and back-pressure to WorkerPool for the new ingestion pipeline. No deploy correlation and no runbook applies. It shares no root cause with PROD-4487, PROD-4498, PROD-4519 or PROD-4521. Triaged as P3 backlog work.

**Root cause:** Not an incident. This is a feature request to add a max_concurrency setting (default 1) to WorkerPool, with dispatcher support and a back-pressure signal, so the new ingestion pipeline can run up to 8 concurrent batches. The current serialisation of batch jobs is existing design, not a regression. The candidate deploy (auth-service v6.0.0, Redis session storage) touches unrelated code, and the payment-service runbook (matched on keywords) doesn't apply. No deploy is implicated.

**Recommended fix:**
1. Route to the worker-pool/platform team backlog for design review.
2. Add WorkerPool max_concurrency (default 1, so existing behaviour is preserved) and make the dispatcher honour it.
3. Define a back-pressure signal, e.g. a queue depth threshold or a blocking/rejecting submit, and document it.
4. Add concurrency tests and load-test at 8 concurrent batches, checking for shared-state and DB connection pool limits, before the ingestion pipeline depends on it.
5. Label the issue as a feature request and assign an owner.

**Runbook:** -  
**Rollback recommended:** no  
**Notify:** priya.shah@bts-synthetic.example

## PROD-4519 — P2 (incident)

Mobile image uploads (iOS and Android) take 30-60s, and POST /uploads/images latency has tripled. There are no backend errors and CDN traffic looks normal, which matches the cdn-upload-latency runbook. The only candidate deploy is signing-service v2.1.4 (2026-05-17), which shortened the signed-URL TTL. I rate it a moderate-confidence suspect (0.5) because the intermittent onset predates it and it falls outside the runbook's 6h window. The runbook has no severity guide. I set P2 for degraded, non-erroring upload latency affecting both mobile platforms. Raise it to P1 or P0 if the regional check shows impact is wide and tied to a revenue path. Rollback is available (v2.1.3) but I'm not recommending it until the TTL and regional data are checked, since the change was made for a security review. None of the other open issues share this root cause: PROD-4487 and PROD-4521 are checkout/payment, PROD-4498 is login 502s, and PROD-4506 is a feature request.

**Root cause:** Most likely cause: the signing-service v2.1.4 config change shortened the pre-signed URL TTL (reportedly to 300s). Uploads then stall on signature validation or re-signing, which would explain high latency with no backend errors. This is not confirmed. The intermittent slowness began about 2 days ago, before the deploy, so a separate CDN or ISP issue may have started it, with the deploy making it consistent. The per-region check from the runbook has not been done yet.

**Suspected deploys:**
- signing-service v2.1.4 (confidence 0.50): Config-only deploy (config/prod.yaml) on 2026-05-17T11:22Z that reduced the pre-signed URL TTL. The cdn-upload-latency runbook lists a TTL bug in signed URLs (TTL cut to 300 in PR #4189) as a known cause of upload stalls with no backend errors. This matches the symptoms: POST /uploads/images latency tripled, no errors, CDN traffic normal. Caveats: the report says the slowness began intermittently ~2 days ago, before this deploy, and the deploy was ~22h before the ticket, outside the runbook's 6-hour window. The deploy may explain the shift to consistent slowness, but an earlier or separate cause (CDN drift or ISP routing) is not ruled out.

**Recommended fix:**
1. Run the runbook's first check: compare upload latency by region on the CDN dashboard (Uploads → POST panel). If only one region is bad, file with the CDN vendor. If all regions are bad, it is our problem.
2. Check signing-service v2.1.4 config/prod.yaml and confirm URL_TTL_SECONDS is 300. Look for signature-validation or expired-URL retries in upload client and edge logs.
3. If confirmed, set URL_TTL_SECONDS to 3600 in signing-service/config/prod.yaml per the runbook, or revert to v2.1.3 (last known good). Coordinate with the security reviewers who requested the shorter TTL and agree an interim value.
4. Check the CDN vendor status page for config drift or vendor updates around 2026-05-16, to explain the earlier intermittent onset.
5. After the change, confirm POST /uploads/images p50/p95 latency returns to baseline on iOS and Android.

**Runbook:** cdn-upload-latency.md  
**Rollback recommended:** no  
**Notify:** signing-service-oncall, mobile-platform-team, cdn-infra-oncall, security-review-owners, customer-support

## PROD-4521 — P0 (incident)

PROD-4521 is a production regression on the /checkout revenue path in us-east-1 and eu-west-2, so it is P0 under the runbook's severity guide. The cause is an NPE at PaymentService.java:142 that started right after payment-service v4.8.2 (guest checkout) deployed at 14:04Z. Roll back to v4.8.1 or hotfix the null check. PROD-4487 (Acme Corp cannot complete checkout, opened 2026-05-20) is very likely the same root cause and should be linked. PROD-4498, PROD-4506 and PROD-4519 are unrelated.

**Root cause:** The v4.8.2 guest checkout change introduced a code path where customer.savedPaymentMethod is null. PaymentService.processCharge dereferences it at line 142 without a null check and throws an NPE. This matches the runbook's known NPE bug. Checkouts fail or retry, which pushes p99 latency on /checkout from 800ms to 8.2s and raises the error rate by 340%. The issue reports the impact in both us-east-1 and eu-west-2, on about 2,400 active checkouts.

**Suspected deploys:**
- payment-service v4.8.2 (confidence 0.90): Deployed 2026-05-19T14:04:11Z, about 14 minutes before the issue was opened (14:18:23Z), which matches the 14-minute latency regression window. It adds guest checkout support and changes PaymentService.java, PaymentController.java and CheckoutRequest.java, the same classes in the stack trace. The runbook ties the NPE at PaymentService.java:142 to savedPaymentMethod being null in the guest checkout flow. Rollback target v4.8.1 is available.

**Recommended fix:**
1. Roll back payment-service from v4.8.2 to last known good v4.8.1 now to restore checkout.
2. Alternatively, ship a hotfix: add a null check at PaymentService.java:142 that falls back to the request's paymentMethodToken.
3. Add a regression test for guest checkout requests with no saved payment method before re-releasing guest checkout.
4. Confirm after rollback that /checkout p99 returns to about 800ms and the NPE rate falls to zero in both regions.
5. Rule out the other runbook causes: check status.stripe.com and the DB connection pool. The evidence points to the deploy, so these are lower priority.

**Runbook:** payment-service-degraded.md  
**Rollback recommended:** yes  
**Notify:** #payments-oncall, payment-service owners, incident commander, CSM team (Acme Corp is affected per PROD-4487)
