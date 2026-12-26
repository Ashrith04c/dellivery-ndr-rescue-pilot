# Dellivery NDR pilot discovery

## Who needs what

Customers need to recognize the failed delivery, correct the issue in their language and retain control over returns and contact. A courier needs one authoritative instruction in the transport system. The 40-person Gurugram desk needs a prioritized queue, history and a way to interrupt automation. Operations and brand leads need verified recovery and cost figures.

Today about 18% of COD shipments fail on the first attempt. Agents work a spreadsheet and reach about 35% by phone. Each return costs the brand ₹150–200. A missed call can become a return before the desk reaches the customer. Duplicate bookings also penalize couriers.

## Proposed pilot

Poll open NDRs with pagination, identify each incident by tenant and NDR ID and start a reason-specific web chat. Offer another slot, a validated address correction, a TMS-issued payment link, or a confirmed return. Require a separate affirmative reply. Suppress STOP immediately and persist the opt-out. Remind silent customers once and assign them to the desk. Operators can inspect the timeline and take over. Keep the courier system authoritative for fulfillment.

In scope are English, Hindi, Hinglish and Tamil text conversations, per-brand policy, human handoff and sandbox write-back. Out of scope are refunds, discounts, collecting payment credentials, carrier routing changes, outbound telephony and production WhatsApp delivery. The customer needs the private chat link. Opening a thread does not prove receipt.

## Four-week decision

Measure by unique AWB and brand for mature cohorts, comparing matched pre-pilot weeks and a holdout where feasible. Report pending shipments separately. Target RTO below 24% from 31% of pilot shipments. Target successful delivery above 70% of completed reattempts. Target median resolution under two hours from failure to accepted outcome. Monitor first outreach within 30 minutes, reply rate, opt-outs, rejected writes, and model spend per verified recovery against ₹10. Use TMS terminal delivery and return events for final outcomes. The dashboard currently measures created threads and accepted interventions as leading indicators, with latency from thread creation.

## Risks and gates

Sandbox failures include lost acknowledgments. Persist proposed writes before dispatch and reuse idempotency keys on retry. Reconcile stuck writes against shipment history. A serviceable PIN alone cannot prove an address. Confirm the whole address. Treat unclear requests as questions. Suppression overrides simulation and operator sends within a tenant. Restrict access to contact data, avoid raw prompts and scrub secrets. Before a public rollout require authenticated staff accounts, consented link distribution, TLS, retention limits and load-tested scheduling. Pause automation on duplicate booking or a post-STOP contact.
