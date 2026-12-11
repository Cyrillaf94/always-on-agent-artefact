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

- **acme-data-platform** / data_residency: The contract permits processing in the US and Singapore and expressly does not guarantee EU residency, so EU data may leave the EU. ("Vendor may process customer data in any region where Vendor maintains infrastructure, including the United States, Ireland, and Singapore.")
- **acme-data-platform** / subprocessors: The vendor only updates a published list up to 30 days after a change. There is no written notice to the customer and no advance notice of 30 days before a new subprocessor is added. ("Vendor will update the list within 30 days of any change.")
- **acme-data-platform** / breach_notification: The 96-hour window exceeds the 72-hour maximum. It also runs from confirmation of the incident rather than detection, which makes the effective window longer. ("Vendor will notify the customer within 96 hours of confirming a security incident")
- **sirius-storage** / data_residency: Data is stored only in APAC (Malaysia and Singapore), with no EU/EEA commitment. Sirius may also relocate data at its sole discretion. This breaches the requirement that EU customer data stay in the EU. ("Customer data is stored in Sirius's data centres in Malaysia and Singapore.")
- **sirius-storage** / audit_rights: Required notice is 180 days, above the 90-day maximum. Audits are also limited to once every two years, and the customer bears all costs. ("on not less than 180 days' notice and not more than once every two years")
- **sirius-storage** / termination: Termination for convenience is excluded during the 5-year initial term. Non-renewal also needs 365 days' notice, well over the 90-day maximum. ("Termination for convenience is not permitted during the initial term.")
- **sirius-storage** / liability_cap: The cap is 3 months of fees, below the 12-month minimum. It also applies to data breach claims, so it does not carve them out. ("capped at three (3) months of fees paid")
- **sirius-storage** / subprocessors: Sirius may add subprocessors with no notice. The policy requires at least 30 days' written notice. ("without prior notice to or consent from the customer")
- **sirius-storage** / breach_notification: No specific notification window is stated. 'In due course' is not a 72-hour commitment, and it covers only confirmed incidents. ("will notify the customer of confirmed security incidents in due course")
