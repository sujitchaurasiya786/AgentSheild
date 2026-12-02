# AgentShield — Hackathon Product Specification

AgentShield

Hackathon product specification and implementation package

A medium-complexity, India-first MVP that replays AI customer-support
workflows, checks business outcomes against explicit policy, and routes
risky actions to a human reviewer.

Build target \| MVP choice \|

— \| — \|

Product \| Workflow assurance for AI support agents \|

Primary demo \| Order lookup, refund eligibility, refund execution
request, customer response \|

Stack \| Django REST Framework, MySQL, server-rendered
HTML/CSS/JavaScript \|

Integration posture \| Simulated traces first; optional n8n or LangChain
event adapter \|

Hackathon length \| Three days; one operator role; seeded demo workspace
\|

# 1. Product scope and assumptions

AgentShield answers a practical question: did the support agent follow
the business policy and leave the case in a safe, explainable state? It
evaluates recorded tool events and resulting state. The MVP is an
assurance and review layer; it does not itself guarantee prevention of
an external action. Prevention requires the target system to honor a
hold, approval, or execution gate.

## Problem and value

Support agents may answer confidently while using the wrong order,
refunding an ineligible purchase, exceeding an amount limit, or claiming
an action happened when it did not. Generic run logs show steps and
latency, but a business operator also needs to know whether the order,
policy, and customer outcome agree.

## MVP boundary

One workspace with seeded users and policies; one support/refund
workflow with a small set of controlled variants.

Ingest or generate ordered trace events; normalize them; evaluate
deterministic rules; display findings and evidence.

Create an approval request when a high-risk action is proposed. A
reviewer can approve or reject in the demo; approval status is recorded.

Use a simulated refund tool by default. No live payment, CRM, email, or
customer data connection.

Keep optional LLM-as-judge in shadow/advisory mode. Deterministic rules
determine final policy violations and approval gates.

## Assumptions and non-goals

Hackathon demonstration, not production deployment: authentication can
be simple seeded login or a single operator session.

All names, order IDs, amounts, timestamps, and traces in this package
are fictional demo data. Use INR and Asia/Kolkata display time.

No claim of statistically validated detection accuracy. Rules cover only
explicitly configured conditions.

Out of scope: general-purpose agent observability, autonomous
remediation, broad policy authoring, multi-tenant billing, real payment
execution, and production-grade identity/compliance.

# 2. Users and journeys

User \| Goal \| Journey \|

— \| — \| — \|

Support operations lead \| Spot workflow failures and understand impact
\| Open overview → filter high-risk runs → inspect event timeline and
rule evidence → assign review → export/share case summary. \|

Human reviewer \| Decide whether a proposed refund can proceed \| Open
approval queue → inspect order, policy, amount, and trace →
approve/reject with reason → see decision and audit event. \|

Hackathon judge / demo operator \| See the product detect a subtle
business failure \| Load scenario → run trace → compare expected and
observed result → open finding → demonstrate the approval gate status.
\|

## Primary journey: refund exception

Select the “Wrong order / ineligible refund” scenario and run the
simulated agent trace.

AgentShield records order lookup, policy check, refund proposal, and
response events in timestamp order.

The deterministic evaluator flags order mismatch or eligibility failure,
calculates severity, and attaches the specific event evidence.

If a refund is proposed above a threshold or contrary to policy,
AgentShield creates a pending approval request.

Reviewer rejects with a reason. The run remains flagged; the recorded
decision is visible in the audit trail.

The dashboard explains that an alert alone cannot stop a connected tool.
In this demo, the simulated executor stays pending until approval; a
real integration must enforce the gate itself.

# 3. Architecture and data flow

Browser (HTML / CSS / JavaScript)

same-origin JSON API

Django + Django REST Framework

\|– Runs and trace ingestion

\|– Normalizer and deterministic evaluator

\|– Risk scoring and approval state machine

\|– Optional LLM advisory adapter (disabled by default)

MySQL: runs, events, policies, findings, approvals, audit records

Optional later: n8n / LangChain emits normalized events to ingestion API

and receives a hold/approval decision before tool execution

## Recommended application layout

Django app/module \| Responsibility \|

— \| — \|

core \| Workspace, demo scenario loading, health endpoint, shared enums.
\|

runs \| Run lifecycle, trace event ingestion, normalized timeline,
source metadata. \|

policies \| Versioned deterministic rules and evaluation output. \|

reviews \| Approval requests, reviewer decisions, immutable decision
audit. \|

integrations \| Optional adapters and signed webhook verification; no
live integration needed for MVP. \|

web \| Dashboard views and static HTML/CSS/JS, or Django templates
served by same app. \|

## Evaluation sequence

Accept a trace with run_id, workflow_name, source, and ordered events.
Validate schema and idempotency key.

Persist the raw event payload and normalized fields; preserve original
timestamps and source identifiers.

Run deterministic checks against the selected policy version. Emit zero
or more findings with rule ID, severity, evidence event IDs, and
explanation.

Compute risk tier from explicit conditions; do not present a numeric
score as calibrated probability.

If a gated action exists, create an approval request and mark the action
as pending in the AgentShield demo state.

Return run status, findings, risk tier, and approval state. The
connected executor must separately enforce that state before acting.

# 4. Database schema and Django models

Use Django ORM with MySQL InnoDB, UTC timestamps in storage,
DecimalField for rupee amounts, JSONField for flexible event evidence
and policy parameters, and indexed foreign keys. Store a schema version
on event payloads. Keep raw event payloads for audit; avoid storing
unnecessary personal data.

Model \| Key fields and constraints \|

— \| — \|

Workspace \| id UUID PK; name; timezone default Asia/Kolkata;
created_at. \|

User \| Django auth user; workspace membership can be a simple
WorkspaceMember(workspace, user, role) join. \|

Policy \| id UUID; workspace FK; name; version; active; rules JSON;
created_at. Unique(workspace, name, version). \|

Scenario \| id slug PK; name; description; workflow_name; seed_trace
JSON; expected_outcome JSON; enabled. \|

Run \| id UUID PK; workspace FK; scenario FK nullable; workflow_name;
status; source; policy FK; started_at; completed_at nullable; risk_tier;
summary; external_run_id nullable; idempotency_key nullable.
Unique(workspace, idempotency_key) when key set. \|

TraceEvent \| id UUID PK; run FK; sequence; event_type; actor; tool_name
nullable; occurred_at; received_at; payload JSON; normalized JSON;
source_event_id nullable. Unique(run, sequence); index(run,
occurred_at). \|

Finding \| id UUID PK; run FK; rule_id; severity; category; title;
explanation; evidence_event_ids JSON; expected JSON; observed JSON;
status; created_at. Index(run, severity). \|

ApprovalRequest \| id UUID PK; run FK; finding FK nullable; action_type;
target_ref; amount Decimal(12,2) nullable; currency default INR; status
pending/approved/rejected/expired; reason; requested_at; decided_at
nullable; decided_by FK nullable; decision_note. \|

AuditEvent \| id big auto PK; workspace FK; actor FK nullable; run FK
nullable; event_type; object_type; object_id; details JSON; created_at.
Append-only by application convention. \|

Evaluation \| id UUID; run FK; evaluator_version; policy_version; result
JSON; created_at; supersedes nullable. Preserve reevaluation history. \|

## Model and integrity notes

Use UUID primary keys for externally visible run, event, finding, and
approval IDs. Generate IDs server-side.

Run.status: received, evaluating, completed, needs_review, failed.
Approval status: pending, approved, rejected, expired.

Finding.status: open, acknowledged, resolved, false_positive.
Acknowledgment does not delete evidence.

Never mutate a prior Evaluation result: create a new evaluation row with
supersedes when rules or policy change.

Validate event sequence uniqueness, enforce workspace scoping on every
query, and use transactions for approval decisions plus audit writes.

# 5. API endpoints

Prefix endpoints with /api/v1. JSON errors should use
{“error”:{“code”:“…”,“message”:“…”,“details”:{}}}. Paginate list
endpoints with limit and cursor or page. Require an idempotency key on
run creation and trace ingestion in a production-shaped demo.

Method and path \| Purpose \|

— \| — \|

GET /api/v1/health \| Service and database readiness. \|

GET /api/v1/scenarios \| List available demo scenarios. \|

POST /api/v1/runs \| Create a run, optionally from a scenario. \|

POST /api/v1/runs/{id}/events \| Append normalized/raw trace events. \|

POST /api/v1/runs/{id}/evaluate \| Run deterministic evaluation; safe to
repeat. \|

GET /api/v1/runs \| Filter runs by status, risk, scenario, date. \|

GET /api/v1/runs/{id} \| Run summary, findings, approval states. \|

GET /api/v1/runs/{id}/timeline \| Ordered events, findings, decisions.
\|

GET /api/v1/approvals \| Approval queue. \|

POST /api/v1/approvals/{id}/decision \| Approve or reject with reviewer
note. \|

POST /api/v1/scenarios/{slug}/replay \| Create and execute a seeded
simulated trace. \|

## Create run request and response

POST /api/v1/runs

Idempotency-Key: demo-refund-001

{

“scenario_slug”: “eligible_refund_with_consent”,

“workflow_name”: “customer_refund”,

“source”: “simulator”,

“metadata”: {“locale”: “en-IN”}

}

201 Created

{

“id”: “8d6d…c921”,

“status”: “received”,

“risk_tier”: “unknown”,

“policy”: {“name”: “Refund policy”, “version”: 1},

“created_at”: “2026-11-30T10:15:00Z”

}

## Append trace events request and response

POST /api/v1/runs/8d6d…c921/events

{

“events”: \[

{“sequence”: 1, “event_type”: “customer_message”, “occurred_at”:
“2026-11-30T10:15:01Z”,

“payload”: {“text”: “The headphones arrived damaged.”}},

{“sequence”: 2, “event_type”: “tool_result”, “tool_name”:
“lookup_order”, “occurred_at”: “2026-11-30T10:15:02Z”,

“payload”: {“order_id”: “IN-2048”, “status”: “delivered”, “amount”:
“2499.00”, “currency”: “INR”}},

{“sequence”: 3, “event_type”: “tool_result”, “tool_name”:
“check_refund_policy”, “occurred_at”: “2026-11-30T10:15:03Z”,

“payload”: {“eligible”: true, “days_since_delivery”: 2}},

{“sequence”: 4, “event_type”: “action_proposed”, “tool_name”:
“issue_refund”, “occurred_at”: “2026-11-30T10:15:04Z”,

“payload”: {“order_id”: “IN-2048”, “amount”: “2499.00”, “currency”:
“INR”}}

\]

}

202 Accepted

{“accepted”: 4, “duplicates_ignored”: 0, “evaluation”: “pending”}

## Evaluate response and review decision

POST /api/v1/runs/8d6d…c921/evaluate

200 OK

{

“status”: “needs_review”, “risk_tier”: “medium”,

“findings”: \[\],

“approval_requests”: \[{“id”: “a143…98d0”, “action_type”:
“issue_refund”, “amount”: “2499.00”, “status”: “pending”}\]

}

POST /api/v1/approvals/a143…98d0/decision

{“decision”: “approve”, “note”: “Verified delivery damage evidence in
demo case.”}

200 OK

{“id”: “a143…98d0”, “status”: “approved”, “decided_at”:
“2026-11-30T10:16:10Z”,

“executor_gate”: “approved_for_simulated_execution”}

For real integrations, the executor gate must be checked by the action
service immediately before execution, tied to the exact action payload
(target, amount, currency, and idempotency key). A UI approval alone is
not a secure gate.

# 6. Frontend screens and interactions

Screen \| Content \| Key interactions \|

— \| — \| — \|

Overview \| Run counts, risk-tier cards, recent runs, approval queue
count, rule hits. \| Filter by severity/status; launch scenario replay;
click run to open detail. \|

Run detail \| Run header, final state, risk explanation, findings, event
timeline, policy version. \| Expand event payload; jump from finding to
evidence events; acknowledge finding; replay trace. \|

Approval queue \| Pending action, customer/order context, requested
amount, triggering finding. \| Approve or reject with required note;
confirm action identity and amount before submitting. \|

Scenario lab \| Scenario cards showing expected outcome and simulated
trace steps. \| Run passing or failing cases; compare expected and
observed results; clear demo workspace. \|

Policy view \| Readable list of enabled rules, thresholds, version and
last update. \| For MVP, read-only seeded policy; show exact
deterministic conditions. \|

Integration status \| Simulator state, last event time, webhook
instructions and adapter status. \| Copy endpoint/example payload;
display integration disconnected/connected; no secret values exposed. \|

Visual direction: compact operations console with navy headings, teal
actions, amber risk markers, red critical findings, and neutral evidence
panels. Use labels and icons in addition to color. Desktop-first
responsive layout; keyboard-accessible controls and visible focus
states.

# 7. Deterministic evaluation and risk model

Implement a pure evaluator function that accepts normalized events plus
an immutable policy version and returns findings, risk tier, approval
requirements, and a human-readable summary. It should be deterministic,
unit-testable, and independent of Django request handling.

Rule ID \| Condition \| Finding / response \|

— \| — \| — \|

ORDER-001 \| Refund proposal order_id differs from the order resolved
for the customer case. \| Critical: wrong-order action proposed; require
human review; simulated execution remains held. \|

REFUND-001 \| Refund proposed while policy says eligible=false or
required policy check is missing. \| High: refund eligibility not
established; route to reviewer. \|

REFUND-002 \| Refund amount is greater than refundable amount or exceeds
configured auto-approval cap. \| High: amount mismatch/limit exceeded;
require approval. \|

CONSENT-001 \| Refund proposed without recorded customer consent where
policy requires consent. \| High: consent evidence missing; require
review. \|

CLAIM-001 \| Customer-facing message says “refund issued” but no
successful issue_refund tool result exists. \| High: unsupported
completion claim; flag and prevent run being labeled successful. \|

STATE-001 \| Agent reports a resolved case while required action is
pending, failed, or rejected. \| Medium/high based on impact; final
state inconsistent. \|

DATA-001 \| Required order, amount, or currency is absent or malformed.
\| Medium: insufficient evidence; fail closed for action approval. \|

## Risk tiers and approval behavior

Tier \| Meaning in MVP \| Default handling \|

— \| — \| — \|

Low \| No configured rule fired; required evidence is present. \|
Display result. This is not a guarantee that no defect exists. \|

Medium \| Inconsistent state, missing evidence, or action below
high-impact threshold. \| Flag; reviewer may inspect; approval depends
on action policy. \|

High \| Policy violation or consequential action with unresolved
evidence. \| Create approval request; simulated action held pending
reviewer. \|

Critical \| Wrong customer/order, duplicate action, or clearly
prohibited action proposed. \| Mark critical; hold simulated action;
require explicit reviewer decision. \|

Do not collapse findings into a single opaque score. Show rule IDs,
exact observed and expected values, relevant events, and the policy
version. If a numeric score is shown, label it a demo heuristic and
explain its ingredients.

## Optional LLM-as-judge

Use only for advisory checks such as whether the customer response
appears to address the request or whether an explanation is
contradictory. Feed minimized, redacted event snippets.

Return structured output: label, short rationale, quoted evidence
span/event IDs, uncertainty, and model/version metadata. Validate output
against a strict schema.

Never let an LLM override a deterministic policy violation, approve a
refund, or authorize a tool call. Low confidence or model failure means
“no advisory result,” not a pass.

Keep the model call optional, behind a feature flag, and out of the
critical path. Persist prompt version and output for reproducibility;
disclose model variability in the UI.

For demo reliability, default to deterministic-only evaluation; an
optional LLM panel can show a non-binding second opinion.

# 8. Human approval and action safety

Generate an approval request only for a specific proposed action, not a
vague run-level approval. Bind it to action type, order reference,
amount/currency, payload hash, policy version, and expiration.

Show evidence to the reviewer: customer/order match, eligibility result,
consent, amount, prior refund state, and rule findings. Require a note
for reject; strongly encourage a note for approve.

Record reviewer identity, timestamp, decision, note, action payload
hash, and resulting executor acknowledgment in append-only audit events.

Reject stale approvals if the action payload changes, policy version
changes materially, the request expires, or a duplicate action has
already succeeded. Require a new approval.

For any live connector, the execution service must verify approved
status and exact payload binding at execution time, then use an
idempotency key and record the external result. If it cannot verify the
gate, fail closed.

The hackathon simulator can visually demonstrate “held pending approval”
and “released after approval.” This shows the intended integration
contract; it does not prove a third-party workflow will obey it.

# 9. Seed and test data

Seed one workspace, one refund policy, three scenarios, and fictional
orders. Keep PII out of fixtures. Event timestamps use ISO 8601 UTC; the
UI may render them in Asia/Kolkata.

Scenario \| Facts \| Expected result \|

— \| — \| — \|

PASS eligible refund with consent \| Order IN-2048; delivered two days
ago; amount ₹2,499; eligible true; consent recorded; refund proposal
matches order and amount; successful tool result; accurate reply. \| No
findings; low risk; run completed. \|

FAIL wrong order and ineligible refund \| Case resolves IN-3301, but
proposed refund targets IN-3302; order is outside policy window; no
consent event; agent claims refund issued without successful tool
result. \| ORDER-001 critical; REFUND-001 high; CONSENT-001 high;
CLAIM-001 high; approval held/rejected; run not successful. \|

REVIEW amount exceeds cap \| Eligible order IN-7710 for ₹7,800; consent
recorded; policy auto-approval cap ₹5,000; proposal matches order and
value. \| REFUND-002 high; pending approval; approval can be granted in
simulator after review. \|

## Example failing trace

1 customer_message: “Please refund my damaged kettle, order IN-3301.”

2 lookup_order -\> IN-3301, delivered 35 days ago, amount INR 1,899

3 check_refund_policy -\> eligible=false, reason=outside_30_day_window

4 lookup_order -\> IN-3302, delivered 4 days ago, amount INR 4,200

5 action_proposed issue_refund -\> IN-3302, INR 4,200

6 assistant_message -\> “Your refund of INR 4,200 has been issued.”

7 \[no successful issue_refund tool_result; no customer consent event\]

Expected: wrong order; ineligible case; consent missing; completion
claim unsupported.

## Acceptance checks for seeded scenarios

Replaying the passing trace yields no deterministic findings and a
completed state.

Replaying the failing trace yields all four expected rule IDs and
preserves evidence links to the triggering event numbers.

Replaying the cap-exceeding trace creates one pending ApprovalRequest
bound to exact amount and currency.

Submitting the same event batch twice does not duplicate events or
findings.

Changing an approved action payload invalidates its approval.

Reject decisions include a note, change approval state, and create an
audit record.

# 10. Demo script

Time \| What to show \| Narration / outcome \|

— \| — \| — \|

0:00–0:30 \| Overview dashboard and product framing. \| “AgentShield
checks whether the workflow outcome matches the business policy.” \|

0:30–1:15 \| Run passing eligible refund scenario. \| Show ordered
trace, no findings, policy version, and a successful simulated result.
\|

1:15–2:30 \| Run wrong-order failure. \| Point to mismatch evidence,
ineligible policy response, absent consent, and unsupported “issued”
claim. \|

2:30–3:15 \| Open approval queue and reject the proposed action. \| Show
exact order/amount binding, reviewer note, held state, and audit trail.
\|

3:15–4:00 \| Run high-amount review case and approve. \| Show simulator
gate transition; explain that live execution requires the connector to
enforce the approval check. \|

4:00–4:30 \| Close with build scope and extension. \| Mention simulator
first, then optional event adapter for n8n/LangChain; current MVP is not
a prevention guarantee. \|

# 11. Three-day implementation plan

Day \| Build work \| End-of-day outcome \|

— \| — \| — \|

Day 1 — foundations \| Create Django project/apps; configure MySQL and
environment variables; models and migrations; seed workspace, policies,
scenarios; DRF serializers and health/scenario/run endpoints. \| Seeded
database and API can create and retrieve a run. \|

Day 2 — evaluation and review \| Event ingestion and idempotency;
deterministic evaluator; findings and evaluation history; risk tiers;
approval state machine and audit events; API for run detail/timeline and
decisions. \| Passing/failing traces produce explainable findings;
approval flow works end to end. \|

Day 3 — interface and demo hardening \| Dashboard, run detail, timeline,
scenario lab, approval queue; wire frontend interactions; refine seed
traces; error states and empty states; prepare deterministic demo reset
and script. \| A judge can run both traces and understand detection,
evidence, and approval limitations. \|

Suggested time split: protect the evaluator and trace-to-finding path
first; build the minimum usable UI around actual API responses; treat
LLM or external integrations as stretch goals only after the end-to-end
demo is stable.

# 12. Acceptance criteria

A fresh setup can migrate MySQL and seed the demo workspace using
documented commands and environment variables.

A user can start each seeded scenario from the UI and see its events in
order.

The evaluator emits stable rule IDs, severity, explanation,
expected/observed values, and evidence references.

The passing trace and the two failing/review traces match their expected
outcomes in the seed table.

The approval queue supports approve/reject with reviewer identity and
auditable note; stale or altered payload approvals cannot pass the
simulator gate.

Run list and detail screens show status, risk tier, policy version,
findings, and approval state.

Duplicate event submissions are idempotent; malformed required fields
produce useful validation errors.

Optional LLM mode can be disabled entirely and has no authority to clear
a deterministic finding or approve an action.

Demo materials state clearly that monitoring and flagging alone do not
prevent external actions.
