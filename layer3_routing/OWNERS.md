# Domain Ownership & Escalation Map (Layer 3)

Tacit human judgment lives **here and nowhere else**. Do not document one-off judgment calls.
**Rule of Three:** Only when the *same* question or exception repeats a third time does it graduate into a Layer 2 decision card (or Layer 1 contract if purely mechanical).

| Domain | Primary Owner | Backup | Escalation Trigger |
| --- | --- | --- | --- |
| `pricing_exceptions` | @priya | @devon | Discount > 15%, custom tier < $25k ARR, or non-standard payment terms |
| `trial_extensions` | @elena | @priya | Expired trial policy, > 7-day extension, or repeat extension request |
| `metric_disputes` | @samira | @marcus | Ambiguous metric query (`active_customer`), missing Layer 1 contract |
| `sla_breach_credits` | @marcus | @nadia | Credit above tier auto-cap or unconfirmed incident |
| `security_signoff` | @nadia | @marcus | Custom DPA, SOC 2 exception, or data residency request |
| `roadmap_tradeoffs` | @elena | @devon | Customer-committed feature date or scope swap |
| `incident_escalation` | @marcus | @nadia | Sev-1 outage, data loss risk, or customer-facing regression |
| `enterprise_contracts` | @devon | @priya | Deals >= $25k ARR, redlines, or multi-year lock-ins |
| `data_privacy` | @nadia | @samira | PII export, deletion exception, or retention override |
| `refund_exceptions` | @priya | @samira | Refund outside 30-day window or > $500 |
