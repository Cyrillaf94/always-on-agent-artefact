# Triage summary

| Issue | Category | Severity | Top suspected deploy | Runbook | Rollback |
|---|---|---|---|---|---|
| PROD-4487 | incident | P1 | tenant-config-service v3.2.1 (0.80) | payment-service-degraded.md | yes |
| PROD-4498 | incident | P2 | - | auth-502-windows.md | no |
| PROD-4506 | feature_request | P3 | - | - | no |
| PROD-4519 | incident | P2 | signing-service v2.1.4 (0.40) | cdn-upload-latency.md | no |
| PROD-4521 | incident | P1 | payment-service v4.8.2 (0.92) | payment-service-degraded.md | yes |

## PROD-4487 — P1 (incident)

Acme Corp (2,400 seats) can't complete checkout since ~07:25Z. Only this tenant is affected, which makes it P1 under the runbook. The likely cause is that tenant-config-service v3.2.1 enabled the 'guest-checkout' flag for cohort B at 07:12Z. That exposed a latent NPE in payment-service v4.8.2's guest-checkout path. The same NPE is probably behind PROD-4521. Roll back tenant-config-service to v3.2.0 (or disable the flag) now, then ship the null-check hotfix at PaymentService.java:142. PROD-4498, PROD-4506 and PROD-4519 are unrelated.

**Root cause:** Probable interaction of two deploys. payment-service v4.8.2 added a guest-checkout code path with a null-handling bug (runbook step 4: NPE at PaymentService.java:142, savedPaymentMethod null, no fallback to the request's paymentMethodToken). tenant-config-service v3.2.1 enabled the 'guest-checkout' flag for cohort B at 07:12Z, which routed Acme's checkouts into that path. The payment confirmation step then fails and the UI spinner never resolves. Not yet confirmed: the Acme stack trace showing line 142. Verify in payment-service logs for the Acme tenant since 07:25Z. The frontend v12.4.1 copy change is unlikely to be involved because it touched only the pricing page.

**Suspected deploys:**
- tenant-config-service v3.2.1 (confidence 0.80): Deployed 07:12:08Z, enabling the 'guest-checkout' flag for cohort B (includes Acme). Acme's checkout broke at ~07:25Z, 13 min later, and only this tenant is affected. This matches a tenant-scoped activation trigger. Other customers are unaffected, which fits a flag-gated path.
- payment-service v4.8.2 (confidence 0.65): Deployed 2026-05-19 14:04Z with guest checkout support (PaymentService.java etc.). PROD-4521, an NPE in PaymentService at checkout, was opened 14 min later. The runbook describes a known unfixed NPE at PaymentService.java:142, where customer.savedPaymentMethod is null in the guest-checkout flow. This is likely a latent bug that was dormant until the flag turned the path on for Acme. The stack trace for Acme's failures has not been confirmed.

**Recommended fix:**
1. Check payment-service logs for Acme's tenant ID from 07:25Z for an NPE at PaymentService.java:142 (about 2 min). This confirms the diagnosis but should not delay the mitigation.
2. Mitigate now: roll back tenant-config-service to v3.2.0, or turn off 'guest-checkout' for cohort B. This is fast and low risk, and it removes the trigger without touching payment-service. Then have Acme retry checkout and confirm the error rate falls.
3. Permanent fix: hotfix PaymentService.java:142 with a null check on customer.savedPaymentMethod that falls back to the request's paymentMethodToken. Add a test for guest-checkout customers with no saved payment method.
4. Keep the flag off for cohort B until the hotfix ships. Check whether other cohort B tenants were enabled and are affected. Consider rolling payment-service back to v4.8.1 only if the NPE also affects non-flagged traffic.
5. Link PROD-4521, which has the same NPE signature and likely the same root cause. Give the CSM an ETA before the CTO call with Acme.

**Runbook:** payment-service-degraded.md  
**Rollback recommended:** yes  
**Notify:** #payments-oncall, customer-success (Acme CSM), tenant-config-service owners, payment-service owners, incident commander

## PROD-4498 — P2 (incident)

Login 502s come in self-resolving windows of about 30s, 3 in 24h. No deploys correlate. The pattern matches the auth-502-windows.md runbook (pool exhaustion between auth-service and users-db). Confirm with the db_pool_idle metric, then raise DB_POOL_SIZE. Don't scale pods or raise the LB timeout. This is not linked to PROD-4487, PROD-4521, PROD-4519 or PROD-4506, which are checkout/payment, upload-latency and feature-request issues with no evidence of a shared cause.

**Root cause:** Likely connection pool exhaustion on the auth-service → users-db link, not yet confirmed. The evidence fits the auth-502-windows.md runbook: 25-35s 502 windows on POST /auth/login, no related deploys, no pod restarts, upstream timeouts in LB logs, and the reporter suspects pool exhaustion. bcrypt holds DB connections for a long time, so load spikes can drain the pool. No deploy is implicated: the candidate list is empty and the report says there were no deploys in the windows. Not verified: db_pool_idle has not been checked during a window.

**Recommended fix:**
1. Confirm the cause: on an auth-service pod, run `curl localhost:9090/metrics | grep db_pool` during or right after a 502 window. If db_pool_idle is 0, pool exhaustion is confirmed. Consider alerting on db_pool_idle==0 to catch the next window.
2. Short-term, once confirmed: raise DB_POOL_SIZE in auth-service/config/prod.yaml from 30 to 60 and redeploy. First check that users-db can handle the extra connections.
3. Long-term: move from bcrypt to argon2id, tracked in PROD-4221.
4. Don't scale up auth-service pods, because more pods drain the same DB pool faster.
5. Don't increase the load balancer timeout, because that only hides the symptom.
6. If db_pool_idle is not 0 during a window, the pool theory is wrong. Then look at users-db latency or locks, and at upstream health checks.

**Runbook:** auth-502-windows.md  
**Rollback recommended:** no  
**Notify:** auth-service on-call, platform/database team

## PROD-4506 — P3 (feature_request)

Feature request, not an incident: add a configurable max_concurrency (default 1) to WorkerPool, with dispatcher support and back-pressure, for the new ingestion pipeline. No deploy is implicated, no runbook applies, and it shares no root cause with the other open issues. Triaged as P3 backlog work.

**Root cause:** Not an incident. This is a feature request to add a max_concurrency setting (default 1) to WorkerPool, with dispatcher support and a back-pressure signal, so the new ingestion pipeline can run up to 8 concurrent batches. The current serialisation of batch jobs is existing behaviour, not a regression. The candidate deploy (auth-service v6.0.0, Redis session storage) is unrelated to the worker pool. The payment-service-degraded and auth-502-windows runbooks also don't apply. The other open issues (PROD-4487, PROD-4498, PROD-4519, PROD-4521) have different symptoms and no shared root cause with this request.

**Recommended fix:**
1. Treat as a normal backlog item and route it to the worker-pool/platform team for design review.
2. Add a max_concurrency option to WorkerPool, default 1, so existing behaviour is unchanged.
3. Update the dispatcher to honour max_concurrency, and bound it to the 8 concurrent batches the ingestion pipeline needs.
4. Design a simple back-pressure signal, e.g. a queue-depth or saturation metric, or a blocking or rejecting submit when all slots are busy.
5. Add tests for concurrency limits and back-pressure, and roll out behind a default of 1 before enabling 8 for the ingestion pipeline.

**Runbook:** -  
**Rollback recommended:** no  
**Notify:** priya.shah@bts-synthetic.example, worker-pool-owners

## PROD-4519 — P2 (incident)

Mobile image uploads (iOS and Android) take 30-60s, and POST /uploads/images latency has tripled with no backend errors. The only candidate is signing-service v2.1.4, a config-only change that shortened the signed-URL TTL, which matches a cause listed in the cdn-upload-latency.md runbook. The timeline is imperfect: the deploy was about 22h before the ticket (the runbook window is 6h), and the intermittent onset appears to predate it. Rollback is not recommended yet. Confirm first with the regional latency breakdown and a latency-versus-deploy timeline, since rolling back or raising the TTL reverses a deliberate security change. I found no other open issue with the same root cause. PROD-4487 and PROD-4521 are checkout/payment problems, PROD-4498 is login 502s, and PROD-4506 is a feature request.

**Root cause:** Not confirmed. The leading hypothesis is that the signing-service v2.1.4 config change shortened the pre-signed URL TTL, so slower mobile uploads hit signature expiry or re-sign/retry and POST /uploads/images latency roughly triples. The timeline does not fit cleanly. The reporter says the slowness began intermittently about 2 days ago (around 2026-05-16), before the 2026-05-17T11:22Z deploy, and the deploy was about 22h before the ticket, outside the runbook's 6-hour window. The deploy may have turned an intermittent problem into a consistent one, or a separate pre-existing factor (CDN vendor config drift or ISP routing, both listed in the runbook) may be involved. The runbook's region-comparison check has not been done yet. Both platforms being affected and normal CDN traffic are consistent with a server-side or all-region cause.

**Suspected deploys:**
- signing-service v2.1.4 (confidence 0.40): Config-only change to config/prod.yaml that reduces the pre-signed URL TTL. It is the only candidate, and the cdn-upload-latency runbook names the signed-URL TTL as a known cause of this symptom (30+ s uploads, no backend errors, normal CDN dashboard). A short TTL could make slow mobile uploads outlive their signature and retry or re-sign. Caveats: the deploy was at 2026-05-17T11:22Z, about 22h before the issue was opened, which is outside the runbook's 6-hour window. The report says the slowness began intermittently about 2 days ago, which may be before this deploy. The deploy may explain why it became consistent but not how it started. Also, expired signatures would normally produce 403s or errors, and the logs show none. Confidence is moderate, not high.

**Recommended fix:**
1. Run the runbook's first check: compare POST upload latency by region in the CDN dashboard (Uploads → POST). If only one region is bad, file with the CDN vendor. If all regions are bad, it is our problem.
2. Plot p50/p95 latency of POST /uploads/images against the 2026-05-17T11:22Z deploy time, and look back to 2026-05-16 for the intermittent onset. If there is a step change at the deploy, v2.1.4 is confirmed. If latency was already elevated before it, look at CDN vendor changes or config drift.
3. Check signing-service logs and metrics for signature-expiry rejections, repeated signed-URL requests per upload, and client retries. These would show a TTL problem even though the logs show no errors.
4. If v2.1.4 is confirmed, raise URL_TTL_SECONDS in signing-service/config/prod.yaml (the runbook suggests 3600, but 300 was set deliberately in PR #4189 for a security review). Agree the value with security, or roll back to v2.1.3. Pick an intermediate TTL that fits the p99 mobile upload duration if security objects to 3600.
5. After any change, verify that mobile upload latency returns to baseline on iOS and Android, then update this ticket.

**Runbook:** cdn-upload-latency.md  
**Rollback recommended:** no  
**Notify:** signing-service-oncall, mobile-platform-oncall, security-team (owner of the TTL reduction review), customer-support (reporter)

## PROD-4521 — P1 (incident)

Checkout in us-east-1 and eu-west-2 is degraded: p99 went from 800ms to 8.2s and the error rate is up 340%, with an NPE at PaymentService.java:142. Onset matches payment-service v4.8.2 (guest checkout), deployed 14:04Z, and the runbook's known NPE. Roll back to v4.8.1, then hotfix the null check. PROD-4487 (Acme Corp) likely shares the root cause. Severity is P1, pending confirmation of how many customers are affected, and escalates to P0 if all customers are affected.

**Root cause:** payment-service v4.8.2 (guest checkout support) causes an NPE at PaymentService.processCharge (PaymentService.java:142). Guest-flow customers have a null customer.savedPaymentMethod, and the code does not fall back to the request's paymentMethodToken. Failing requests drive up the error rate, and p99 on /checkout went from 800ms to 8.2s. Timing and stack trace match the runbook's 'known NPE bug' (step 4). Caveat: the data has no feature-flag or config deploy, so which tenants or users are routed into the guest flow is not confirmed. Stripe status and DB pool metrics were not provided, but neither is needed to explain the line-142 NPE. Related issue: PROD-4487 (Acme Corp, 2400 users, cannot complete checkout) was opened later, on 2026-05-20, and very likely shares this root cause. Its 2,400 count matches this alert's ~2,400 affected checkouts. Verify that Acme's failures are NPEs at line 142 before closing it as a duplicate. PROD-4498 (login 502s), PROD-4506 (feature request) and PROD-4519 (slow image uploads, CDN/signing runbook) are unrelated.

**Suspected deploys:**
- payment-service v4.8.2 (confidence 0.92): Deployed 14:04:11Z. Latency and error regression began about 14 minutes before the 14:18:23Z alert, which matches the deploy time. The NPE is at PaymentService.java:142, a file this deploy changed along with PaymentController.java and CheckoutRequest.java. The deploy summary is 'Add guest checkout support'. The runbook describes the PaymentService.java:142 NPE as caused by a null customer.savedPaymentMethod in the guest checkout flow. A rollback target (v4.8.1) is available.

**Recommended fix:**
1. Roll back payment-service from v4.8.2 to v4.8.1 (last known good) now to restore checkout.
2. After rollback, confirm /checkout p99 returns to about 800ms and the NPE count at PaymentService.java:142 drops to zero in us-east-1 and eu-west-2.
3. Ship a hotfix: add a null check at PaymentService.java:142 that falls back to the request's paymentMethodToken when customer.savedPaymentMethod is null. Add a guest-checkout test case before redeploying.
4. Gate guest checkout behind a feature flag for the re-release, with a staged rollout.
5. Check whether Acme Corp (PROD-4487) hit the same NPE. If so, link or close it as a duplicate and tell the customer once the fix is verified.
6. Escalate to P0 if the error rate shows all customers affected, not just guest-flow or specific-tenant traffic.

**Runbook:** payment-service-degraded.md  
**Rollback recommended:** yes  
**Notify:** #payments-oncall, payment-service owners, CSM for Acme Corp (PROD-4487), incident commander
