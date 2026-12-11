# Compliance Summary

| Rule | acme-data-platform | globex-messaging | sirius-storage |
|---|---|---|---|
| data_residency | ❌ | ✅ | ❌ |
| audit_rights | ✅ | ✅ | ❌ |
| termination | ✅ | ✅ | ❌ |
| liability_cap | ✅ | ✅ | ❌ |
| subprocessors | ❌ | ✅ | ❌ |
| breach_notification | ❌ | ✅ | ❌ |
| governing_law | ✅ | ✅ | ⚠️ |
| **risk_score** | 7/10 | 1/10 | 9/10 |

## Violations

- **acme-data-platform** / data_residency: The clause permits EU data to be processed in the US and Singapore. It gives only a 'reasonable efforts' commitment to keep EU data in the EU and expressly does not guarantee residency. ("Vendor may process customer data in any region where Vendor maintains infrastructure, including the United States, Ireland, and Singapore.")
- **acme-data-platform** / subprocessors: The contract has no requirement for advance written notice to the customer. The list is updated only after a change, up to 30 days later, and is posted on a website rather than notified in writing. The policy requires at least 30 days' written notice before a new subprocessor is added. ("Vendor will update the list within 30 days of any change.")
- **acme-data-platform** / breach_notification: The 96-hour window exceeds the 72-hour maximum. It also runs from 'confirming' the incident rather than detecting it, which delays the clock further. ("Vendor will notify the customer within 96 hours of confirming a security incident")
- **sirius-storage** / data_residency: Data is stored in Malaysia and Singapore, with no EU/EEA-only commitment. Sirius may also relocate data at its sole discretion. This permits EU customer data to be processed outside the EU. ("Customer data is stored in Sirius's data centres in Malaysia and Singapore.")
- **sirius-storage** / audit_rights: The policy allows at most 90 days' notice. 180 days exceeds that. The once-every-two-years limit and customer-borne costs make the right even weaker. ("on not less than 180 days' notice and not more than once every two years")
- **sirius-storage** / termination: The policy requires termination for convenience on no more than 90 days' notice. Here it is excluded during a 5-year initial term. Non-renewal also needs 365 days' notice. ("Termination for convenience is not permitted during the initial term.")
- **sirius-storage** / liability_cap: A 3-month cap is below the 12-month minimum. The clause says it covers data breach or loss, so those scenarios are capped at that low amount. ("capped at three (3) months of fees paid")
- **sirius-storage** / subprocessors: The policy requires at least 30 days' written notice before a new subprocessor is added. The contract gives no notice at all. ("without prior notice to or consent from the customer")
- **sirius-storage** / breach_notification: No specific window is stated, and the policy requires 72 hours. Notice applies only to confirmed incidents, and the timing is vague. ("notify the customer of confirmed security incidents in due course")
