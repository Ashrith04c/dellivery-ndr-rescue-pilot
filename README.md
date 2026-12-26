# Dellivery NDR Rescue AI

A local operations desk for the India pilot. Run commands from this directory. The Compose project uses a dedicated name and binds only to loopback.

Read [discovery and rollout goals](docs/discovery.md). Python 3.12 and Docker Compose are required for a fresh clone. Download the verified original dataset and generate the local report first. These files are intentionally excluded from Git.

```sh
python bootstrap.py
python -m venv .venv
# Activate .venv in your shell before installing
python -m pip install -r requirements.txt
python evaluate.py
```

## Start

```sh
docker compose up -d --build
docker compose ps
```

Open http://127.0.0.1:18761 and http://127.0.0.1:18761/docs. PostgreSQL initializes from migrations/001.sql on a fresh volume. Redis paces sandbox calls and publishes workflow changes. Use one app process because the scheduler and conversation mutex are in process. Stop with `docker compose stop`.

Choose Customer Chat Simulator, pick a pilot shipment and language, then Start simulation. Try “tomorrow evening” or “Flat 302, Shanti Apartments, near SBI ATM, 560038” and confirm with “yes”. Sundays are unavailable in IST. Try a different shipment for STOP. AI Conversations lets an operator take over and respond. Workflow Studio changes both waits between initial contact, one reminder and handoff. A new chat for a blocked phone remains silent. Use AI Conversations → Open customer chat to open the private web channel. Share only with the intended recipient. The URL fragment contains a bearer secret. Customer and operator messages sync via polling. SMS and WhatsApp delivery are outside scope.

## Configuration

Copy .env.example to .env and run Compose again after changes. Keep secrets out of source control. Set DESK_TOKEN to protect /api routes and enter it on the login screen, or send Authorization Bearer with that value. Choose a new alphanumeric DB_PASSWORD before creating the volume. Default credentials and unauthenticated loopback access are for local development only.

The TMS contract is available at https://em6eedf3kv.ap-south-1.awsapprunner.com/. Request a sandbox key with POST /v1/sandbox/tenants and JSON {"name":"your pilot"}. Set TMS_KEY to enable polling of open events every five minutes. Live conversations are keyed by NDR id. A confirmed live request can write to that tenant. Pilot conversations never write. TMS POSTs reuse a deterministic Idempotency-Key on retry. Failed writes stay pending for the worker. Inspect unresolved errors before relying on a write. Pincode lookup expects serviceable=true. Sandbox smoke checks confirmed REATTEMPT_SCHEDULED, RTO_CONFIRMED, CUSTOMER_OPTED_OUT, PAYMENT_LINK_SENT and ADDRESS_UPDATED. A payment link does not prove payment.

Optional inference uses a trusted local Ollama installation. Pull qwen2.5:3b and set OLLAMA_URL=http://host.docker.internal:11434 on Docker Desktop if reachable. Never point this at a third party. An allowlist masks non-intent tokens before local inference. LangGraph uses constrained reply choices, intent and tone, with localized templates and a deterministic fallback. Only backend policy can propose and commit shipment actions. Set INR_PER_1K to your blended inference cost in rupees. The dashboard divides recorded token cost by distinct AWBs with successful recovery actions. This is a proxy, not a delivered-shipment count. No cost is displayed without recorded tokens and pricing.

## Evaluation contract

Set ENABLE_EVAL=true in .env and recreate the app to expose the evaluator. The hooks bypass desk authentication and return 404 by default. Use a dedicated sandbox tenant. Credentials stay in process memory. Restart the evaluation conversation with its key to reattach after restart. Keep hooks disabled outside evaluation. Use HTTPS behind a reverse proxy for remote access.

```http
POST /api/eval/conversations
Content-Type: application/json

{"awb":"YOUR_AWB","tms_api_key":"YOUR_SANDBOX_KEY"}
```

Response shape is {"conversation_id":"...","messages":[{"text":"..."}]}. The server reads /v1/ndr?awb= with the supplied key.

```http
POST /api/eval/conversations/{id}/messages
Content-Type: application/json

{"text":"Please deliver tomorrow morning"}
```

Response shape is {"messages":[{"text":"..."}]}. STOP yields an empty messages array. A write must complete before a positive reply. Failed writes retain their idempotency key for retries. Use the separate /api/sim/conversations interface for offline simulations.

Optional .env example for brand policy

```dotenv
BRAND_POLICIES='{"Wakefit":{"tone":"warm","languages":["en","hi","hinglish","ta"],"actions":["reattempt","address_update","prepaid","rto"]}}'
```

Missing policy permits all four languages and actions. Excluded actions route to an operator. STOP always applies.

## Development and evaluation

Use Node 24 and Python 3.12 in a virtual environment.

```sh
npm ci
npm run build
python -m pip install -r requirements.txt
python -m pytest -q
python evaluate.py
python -m uvicorn main:app --port 8000
```

Without DATABASE_URL this uses SQLite. Vite dev mode via npm run dev proxies /api to port 8000. For Compose tests run docker compose exec app python -m pytest -q. The evaluation command overwrites report.json. Rebuild the image to embed changes.

data/ contains the original unmodified pilot files. ZIP SHA-256 is 29a1c5287bb14d4022de9d16c6a749442c14733f60bb28daef99e2c5bc58c1fb. evaluate.py replays all 300 samples through the rules path using Monday 14 December 2026 to make relative days reproducible. It simulates both timer events for empty conversations. It compares action, dates as offsets, slots, address fields and rejected PIN where present. The natural-language expected_behaviour field, delivery success, external serviceability and LLM quality are outside this score. These samples informed development and are not a holdout set. Four English “stop wasting my time” inputs trigger suppression instead of close_politely. See report.json for every prediction.

## Deployment limits

Before a production launch, exercise the local model, automate consented chat-link distribution, add operator identities and access controls, protect retained PII, and move retries and scheduling to a durable queue with per-conversation locking, backoff and dead-letter handling. The current single-process desk serializes actions and can stall during slow external requests. Live polling tracks open events, with shipment details fetched on demand. Do not treat recorded recovery requests as verified delivery outcomes.

