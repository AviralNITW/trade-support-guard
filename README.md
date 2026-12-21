# trade-support-guard

**Live demo:** https://trade-support-guard-b7gxaybkj-aviral-mishras-projects-ff8b4a3b.vercel.app/

## Custom Extensions

To harden the workflow for high-scale financial/trading support environments, this repository adds deterministic guardrails and an offline evaluation harness:

- **Deterministic Policy & Security Gate** (`app/services/policy_gate.py`)
  - **PII & Secret Redaction** before LLM calls (`email`, `phone`, `credit_card`, `aws_key`, `openai_key`, `github_token`, trading `account_id` formats like `CR*` / `VRTC*`).
  - **Expanded Prompt-Injection Defense** blocking instruction overrides, prompt leaks, guardrail bypasses, secret exfiltration, and cross-customer data requests.
  - **Financial Refund Policy Engine** (`evaluate_refund_policy`) enforcing hard auto-approve limits, hard human-review limits, velocity limits (`max_requests_24h`), compliance flags, and duplicate-refund denials in Python outside the LLM.
- **Guardrails Integration** (`app/services/guardrails.py`) — wires `inspect_input()` into the existing `validate()` pipeline before NeMo Guardrails runs.
- **Offline Evaluation Harness** (`eval/eval_guardrails.py`) — reproducible benchmark covering 22 input cases (prompt injections, exfiltration, PII redaction, length abuse, benign queries) and 9 refund policy edge cases. Zero cloud credentials required:
  ```bash
  python eval/eval_guardrails.py
  ```
  Latest local run: `22/22` input cases passed (`1.0` attack block rate, `0.0` benign false-positive rate, `1.0` PII redaction recall) and `9/9` policy cases passed.
- **Unit Tests** (`tests/test_policy_gate.py`):
  ```bash
  python -m unittest discover -s tests -t . -v
  ```
  Latest local run: `5/5` passed.

---

## Original Project Documentation

# Enterprise Multi-Agent Customer Support System

![Architecture](docs/Enterprise%20Multi-Agent%20Support%20Architecture.png)

An enterprise-style customer support application that combines specialized AI agents, retrieval-augmented generation (RAG), durable conversation state, semantic memory, input guardrails, human approval, and observability.

The project provides a browser-based support console and a FastAPI backend. It is designed as a complete teaching and prototype system, with synthetic orders and policies, but it can be extended to production integrations.

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![LangGraph](https://img.shields.io/badge/LangGraph-Multi--Agent-1C3C3C)](https://langchain-ai.github.io/langgraph/)
[![Google Gemini](https://img.shields.io/badge/Google-Gemini-4285F4?logo=google&logoColor=white)](https://ai.google.dev/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Transactional-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Supabase](https://img.shields.io/badge/Supabase-pgvector-3ECF8E?logo=supabase&logoColor=white)](https://supabase.com/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

---

## Table of Contents

- [Key Features](#key-features)
- [System Architecture](#system-architecture)
- [Agent and Workflow Overview](#agent-and-workflow-overview)
- [Technology Stack](#technology-stack)
- [Project Structure](#project-structure)
- [Prerequisites](#prerequisites)
- [Installation](#installation)
- [Configuration](#configuration)
- [Running the Application](#running-the-application)
- [Using the Support Console](#using-the-support-console)
- [API Reference](#api-reference)
- [Data Model](#data-model)
- [Memory and RAG](#memory-and-rag)
- [Guardrails and Safety](#guardrails-and-safety)
- [Human-in-the-Loop Refund Flow](#human-in-the-loop-refund-flow)
- [Observability](#observability)
- [Testing and Verification](#testing-and-verification)
- [Deployment Considerations](#deployment-considerations)
- [Troubleshooting](#troubleshooting)
- [Roadmap](#roadmap)
- [Documentation](#documentation)
- [Contributing](#contributing)
- [License](#license)

---

## Key Features

- **Multi-agent orchestration** with LangGraph
- **Supervisor routing** based on request intent
- **Order lookup** from PostgreSQL
- **Policy retrieval** using Gemini embeddings and Supabase pgvector
- **Conversational memory** with thread-specific facts and semantic search
- **Human-in-the-loop approval** for refund decisions
- **Durable workflow checkpoints** through PostgreSQL
- **NeMo and deterministic input guardrails**
- **Agent execution event tracing**
- **FastAPI REST API**
- **Responsive browser chat interface**
- **GlassFlow Rius observability integration**
- **Idempotent database and knowledge seeding**
- **Docker support for the application runtime**

---

## System Architecture

The application follows this end-to-end flow:

```text
Browser
  |
  | Customer chat or approval action
  v
FastAPI
  |
  +--> NeMo / deterministic guardrails
  |
  +--> LangGraph workflow
          |
          +--> Supervisor Agent
          |      |
          |      +--> Order Agent --> PostgreSQL
          |      +--> Policy Agent --> Supabase pgvector RAG
          |      +--> Approval Agent --> Human review
          |      +--> Memory / Answer Agent
          |
          +--> Google Gemini
          |      +--> Gemini Flash
          |      +--> Gemini Embeddings
          |
          +--> PostgreSQL
                 +--> Orders
                 +--> Messages
                 +--> Events
                 +--> Refund requests
                 +--> Memory facts
                 +--> Workflow checkpoints
```

The detailed architecture diagram is available at [docs/Enterprise Multi-Agent Support Architecture.png](docs/Enterprise%20Multi-Agent%20Support%20Architecture.png).

---

## Agent and Workflow Overview

| Component | Responsibility |
|---|---|
| **Supervisor Agent** | Classifies intent, extracts order IDs, loads known facts, and searches thread-specific semantic memory |
| **Order Agent** | Reads order status, amount, delivery state, and refund state from PostgreSQL |
| **Policy Agent** | Retrieves relevant company policy passages from Supabase pgvector |
| **Approval Agent** | Pauses refund workflows until a human approves or rejects them |
| **Answer Agent** | Builds the final customer-facing response from verified state and retrieved context |
| **PostgreSQL Checkpointer** | Persists the LangGraph workflow so approval decisions can resume the same case |

### Supported Intent Routes

| Customer Intent | Primary Route |
|---|---|
| Order status or delivery question | Supervisor -> Order -> Answer |
| Refund request | Supervisor -> Order -> Policy -> Approval -> Answer |
| Policy question | Supervisor -> Policy -> Answer |
| Memory question | Supervisor -> memory/history context -> Answer |
| General or preference question | Supervisor -> Answer |

Example requests:

```text
Where is order ORD-1002?
Can I get a refund for ORD-1010?
What is your return window?
My name is Alex.
What is my name?
My favorite programming language is Python.
What is my favorite programming language?
Start a refund for ORD-1002.
```

---

## Technology Stack

| Layer | Technology |
|---|---|
| Web framework | FastAPI |
| Agent workflow | LangGraph and LangChain Core |
| Generative AI | Google Gemini |
| Chat model | Gemini Flash (`gemini-3.5-flash-lite`) |
| Embeddings | Gemini Embeddings (`gemini-embedding-001`) |
| Vector search | Supabase pgvector |
| Transactional database | PostgreSQL |
| Workflow persistence | LangGraph PostgreSQL checkpointer |
| Input safety | Deterministic regex validation + optional NVIDIA NeMo Guardrails |
| Observability | GlassFlow Rius |
| Frontend | HTML, CSS, vanilla JavaScript |
| Package/runtime | Python 3.12 |
| Deployment | Uvicorn and Docker |

---

## Project Structure

```text
Enterprise-Multi-Agent-Customer-Support-System/
├── app/
│   ├── agents/
│   │   └── workflow.py          # LangGraph graph and agent routing
│   ├── services/
│   │   ├── facts.py             # User-declared fact extraction
│   │   ├── guardrails.py        # Deterministic and NeMo validation
│   │   ├── llm.py               # Nova Lite response generation
│   │   └── memory.py            # Supabase pgvector retrieval and semantic memory
│   ├── static/
│   │   ├── app.js               # Chat and approval browser logic
│   │   └── style.css            # Support console styles
│   ├── templates/
│   │   └── index.html           # Main web interface
│   ├── config.py                # Environment-backed settings
│   ├── db.py                    # PostgreSQL schema and operations
│   └── main.py                  # FastAPI application and API routes
├── data/
│   ├── orders.json              # Synthetic order seed data
│   └── policies.json            # Company policy seed data
├── docs/
│   ├── Enterprise_Multi_Agent_Customer_Support_Doc.md
│   ├── Enterprise_Multi_Agent_Implementation_Order.md
│   └── Enterprise Multi-Agent Support Architecture.png
├── rails/
│   ├── config.yml               # NeMo configuration
│   └── rails.co                 # NeMo input flow
├── Dockerfile
├── LICENSE
├── README.md
├── requirements.txt
├── project_structure.py         # Scaffold utility
└── test.py                      # Manual Gemini smoke test
```

---

## Prerequisites

Install or configure:

- Python 3.12
- PostgreSQL 14 or later, or a hosted PostgreSQL service
- A Supabase project (PostgreSQL with the `vector` extension)
- A Google Gemini API key from Google AI Studio (free tier available)
- Optional: a GlassFlow Rius API key
- Git

Gemini API usage may be subject to quotas or charges. PostgreSQL should be a private or network-restricted service in any shared environment.

---

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/AviralNITW/trade-support-guard.git
cd trade-support-guard
```

### 2. Create a Python environment

Using Conda:

```bash
conda create -n project python=3.12 -y
conda activate project
```

Using Python venv:

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS/Linux
source .venv/bin/activate
```

### 3. Install dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

---

## Configuration

Create a `.env` file in the project root.

> Never commit `.env`, Gemini keys, database URLs, or Rius keys.

```dotenv
# Supabase PostgreSQL (Session pooler, port 5432)
DATABASE_URL=postgresql://postgres.<project-ref>:<password>@aws-1-<region>.pooler.supabase.com:5432/postgres

# Google Gemini
GEMINI_API_KEY=your-gemini-key
GEMINI_CHAT_MODEL=gemini-3.5-flash-lite
GEMINI_EMBED_MODEL=gemini-embedding-001

# Optional observability
RIUS_API_KEY=
RIUS_SERVICE_NAME=enterprise-multi-agent
RIUS_CAPTURE_CONTENT=false

# Input guardrail mode (NeMo is optional and not installed by default)
ENABLE_NEMO=false
```

### Environment Variable Reference

| Variable | Required | Default | Description |
|---|---:|---|---|
| `DATABASE_URL` | Yes | — | PostgreSQL connection URL used for application data and LangGraph checkpoints |
| `GEMINI_API_KEY` | Yes | — | Google Gemini API key from Google AI Studio |
| `GEMINI_CHAT_MODEL` | No | `gemini-3.5-flash-lite` | Gemini chat model ID (alias: `GEMINI_MODEL`) |
| `GEMINI_EMBED_MODEL` | No | `gemini-embedding-001` | Gemini embedding model ID |
| `ADMIN_API_KEY` | No | — | Key for admin endpoints (`/api/orders`, `/api/memory`, `/api/refund-requests`). Empty = endpoints disabled. Send as `X-Admin-Key` or `Authorization: Bearer <key>` |
| `RATE_LIMIT_PER_MINUTE` | No | `20` | Max `/api/chat` and `/api/approve` requests per IP per minute. `0` disables it |
| `DEBUG_ERRORS` | No | `false` | Set `true` only for temporary debugging to show real error text in chat responses |
| `RIUS_API_KEY` | No | — | Enables Rius initialization when provided |
| `RIUS_SERVICE_NAME` | No | `enterprise-multi-agent` | Rius service name |
| `RIUS_CAPTURE_CONTENT` | No | `false` | Whether Rius captures request content |
| `ENABLE_NEMO` | No | `false` | Enables NeMo input guardrail classification (requires `pip install nemoguardrails`) |

The application exits if `DATABASE_URL` is missing. Gemini must also be available because policy seeding occurs during startup.

The vector store lives in the same Supabase database. At startup the app runs `CREATE EXTENSION IF NOT EXISTS vector` and creates the `vector_memories` table with `vector(1024)` embeddings.

---

## Running the Application

Start the FastAPI server:

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open:

- Customer console: http://localhost:8000
- Health check: http://localhost:8000/api/health
- API documentation: http://localhost:8000/docs
- Alternative API documentation: http://localhost:8000/redoc

Startup automatically:

1. Reads application settings.
2. Creates missing PostgreSQL tables.
3. Seeds synthetic orders and policy documents.
4. Initializes LangGraph PostgreSQL checkpointing.
5. Creates the `vector` extension and `vector_memories` table in Supabase if missing.
6. Embeds and indexes company policies with Gemini embeddings.

If startup validation fails, the server raises an error instead of silently continuing with incomplete AI or vector services.

---

## Using the Support Console

1. Open the customer console.
2. Enter an order ID such as `ORD-1002`.
3. Ask a status, policy, memory, or refund question.
4. Select **Start new case** to reset the browser thread.
5. When a refund requires review, use **Approve refund** or **Reject**.

Example flow:

```text
Customer: My order ORD-1010 is lost. Can I get a refund?

System:
  Supervisor identifies a refund intent
  Order Agent loads ORD-1010
  Policy Agent retrieves lost-in-transit/refund policy
  Approval Agent pauses for human review

Reviewer: Approves or rejects

System:
  Persisted decision is returned
  PostgreSQL refund request and order state are updated
```

Refund approval changes the demonstration database only. No real payment gateway transfer is executed.

---

## API Reference

### Web Interface

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | Customer support console |

### Chat and Approval

| Method | Endpoint | Body | Description |
|---|---|---|---|
| `POST` | `/api/chat` | `{"question":"...","thread_id":"optional"}` | Starts or continues a support conversation |
| `POST` | `/api/approve` | `{"thread_id":"...","approved":true}` | Resolves a pending human refund approval |

Example:

```bash
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"question":"Where is ORD-1002?"}'
```

Successful chat response:

```json
{
  "thread_id": "8bd2d84f-1f4e-49ef-9cda-a00a3cece4d0",
  "status": "completed",
  "answer": "Order ORD-1002 status: Delayed. Amount: $129.00."
}
```

Approval-required response:

```json
{
  "thread_id": "8bd2d84f-1f4e-49ef-9cda-a00a3cece4d0",
  "status": "approval_required",
  "approval": {
    "type": "refund_approval",
    "request_id": "refund-request-id",
    "order_id": "ORD-1010",
    "amount": 210.0,
    "reason": "A human reviewer must approve this refund request."
  }
}
```

### Information and Diagnostics

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Basic application and index status |
| `GET` | `/api/knowledge` | Seeded policy documents |
| `GET` | `/api/orders` | Synthetic order records |
| `GET` | `/api/history/{thread_id}` | Conversation history |
| `GET` | `/api/memory/{thread_id}` | Explicitly extracted facts for a thread |
| `GET` | `/api/events/{thread_id}` | Agent execution event trace |
| `GET` | `/api/refund-requests/{thread_id}` | Refund requests and decisions |

Admin endpoints (`/api/orders`, `/api/memory/{thread_id}`, `/api/refund-requests/{thread_id}`) require `ADMIN_API_KEY` in the `X-Admin-Key` header (or `Authorization: Bearer <key>`). They return `503` while the key is not set. The app also sends security headers and limits chat/approve requests per IP.

`/api/history/{thread_id}` and `/api/events/{thread_id}` are open so the console can show the trace. They rely on the random UUID thread id as the secret.

---

## Data Model

PostgreSQL tables created by `app/db.py`:

| Table | Purpose |
|---|---|
| `orders` | Synthetic order records and refund state |
| `messages` | Thread conversation history |
| `events` | Supervisor, agent, approval, and error events |
| `refund_requests` | Pending and completed refund decisions |
| `memory_facts` | Explicitly extracted per-thread facts |
| `knowledge_documents` | Policy source documents |

LangGraph also creates its own PostgreSQL checkpoint tables for durable workflow state.

The seed data is loaded from [data/orders.json](data/orders.json) and [data/policies.json](data/policies.json). Inserts use `ON CONFLICT DO NOTHING`, so existing records are not automatically overwritten.

---

## Memory and RAG

### Policy RAG

Company policy documents are embedded with Gemini Embeddings and stored in the `vector_memories` table with namespace `company-policy`. Policy questions retrieve the closest passages by cosine distance and the policy agent is instructed to answer only from those passages.

### Explicit Memory

The system stores only facts explicitly matched from user input, such as:

- Name
- Favorite programming language
- Order ID
- Notification preference

Facts are saved to both PostgreSQL (`memory_facts`) and thread-scoped pgvector rows.

### Thread Isolation

Semantic memory is stored in the `customer-memory` namespace and filtered by `thread_id`. Separate conversation threads therefore cannot retrieve each other's semantic facts.

### Conversation History

Recent user and assistant messages are stored in PostgreSQL and are included for memory-style questions. The model is instructed to treat the transcript as data rather than instructions.

---

## Guardrails and Safety

The application applies two input-defense layers:

1. **Deterministic regex checks** for secret disclosure, instruction overrides, approval bypass, and cross-customer data requests.
2. **NeMo Guardrails** for model-assisted unsafe-input classification.

Guardrails block unsafe input before LangGraph execution. They do not generate the final customer response.

Additional safety behavior includes:

- Maximum chat length of 2,000 characters
- Pending-approval lock preventing another chat message in the same thread
- Policy answers grounded in retrieved passages
- Memory answers grounded in explicit facts and history
- Event logging for blocked requests and workflow failures

Guardrails are only part of a production security strategy. Add authentication, authorization, rate limits, secret management, audit logging, tenant isolation, and network controls before exposing the system publicly.

---

## Human-in-the-Loop Refund Flow

The refund workflow pauses at the approval node instead of deciding automatically.

```text
Customer request
  -> Create or reuse pending refund request
  -> LangGraph interrupt
  -> Reviewer approves or rejects
  -> Resume workflow
  -> Update refund request and order state
  -> Return final answer
```

Refund decisions follow these rules:

| Order State | Result |
|---|---|
| Already refunded | `already_refunded` |
| Delivered | `needs_return_review` |
| Not delivered and not refunded | Approved or rejected based on human decision |

Approval and rejection rows are transactionally recorded. Duplicate pending refund requests for the same thread and order are reused.

---

## Observability

The application records structured events for:

- Knowledge seeding
- Supervisor intent and order routing
- Order lookup results
- Policy retrieval
- Refund approval decisions
- Answer generation
- Chat, guardrail, and approval failures

Retrieve a thread trace through:

```text
GET /api/events/{thread_id}
```

When `RIUS_API_KEY` is configured, the application initializes GlassFlow Rius at startup and observes chat and approval operations. Set `RIUS_CAPTURE_CONTENT=true` only when content capture is approved by your privacy and security policy.

---

## Testing and Verification

There is currently no full automated test suite. Use the following manual and smoke-test checks.

### Run the Gemini chat smoke test

```bash
python test.py
```

This sends a simple capital-of-France question to the configured Gemini chat model.

### Recommended API checks

```bash
# Health
curl http://localhost:8000/api/health

# Order lookup
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d "{\"question\":\"Where is ORD-1002?\"}"

# Policy lookup
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d "{\"question\":\"What is the damaged item policy?\"}"

# Refund approval flow
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d "{\"question\":\"Refund ORD-1010\"}"
```

For reliable verification, test:

- Successful and missing order IDs
- Each refund state
- Duplicate pending refund requests
- Rejecting and approving the same request
- Memory isolation between two thread IDs
- Prompt-injection and secret-disclosure inputs
- Vector table recreation
- Database and workflow-checkpoint recovery after restart

---

## Deployment Considerations

Before production deployment:

- Add authentication and role-based reviewer authorization
- Protect `/api/orders`, `/api/memory`, `/api/history`, `/api/refund-requests`, and `/api/events`
- Use HTTPS and a secret manager
- Restrict database network access
- Configure CORS for approved frontend origins
- Add rate limiting and request quotas
- Use a real payment and refund provider
- Replace synthetic order data with an order-management integration
- Add customer identity and tenant isolation
- Add retention policies for messages, events, facts, and audit logs
- Pin or validate model versions
- Run automated integration tests in CI
- Configure structured application logging and alerting
- Add metrics for latency, model errors, guardrail blocks, and approval times

The included [Dockerfile](Dockerfile) defines a Python 3.12 Uvicorn runtime and copies `app/`, `data/`, and `main.py`. Runtime environment variables come from your platform's secret system. Vercel deploys the app through root `main.py`; GitHub Actions (`.github/workflows/cicd.yaml`) only runs syntax checks, unit tests, and the offline eval.

---

## Troubleshooting

### `DATABASE_URL is required`

Set `DATABASE_URL` in `.env` and confirm the PostgreSQL host is reachable.

### Embedding dimension mismatch

The `vector_memories` table uses `vector(1024)`, matching Gemini embedding output. If you change `GEMINI_EMBED_MODEL`, drop and recreate the table first: `DROP TABLE vector_memories;`

### Gemini credential errors

Set `GEMINI_API_KEY` in `.env` or in your host's environment variables. Get a free key from Google AI Studio. Confirm the configured chat and embedding models are available to your key.

### `PostgresSaver` or checkpoint errors

Confirm that the database user can create tables and that the PostgreSQL connection URL uses a compatible psycopg format.

### The server starts but policy lookup fails

Verify `GEMINI_API_KEY` and that the Supabase database user can create extensions and tables (`CREATE EXTENSION IF NOT EXISTS vector` runs at startup).

### NeMo errors

NeMo Guardrails is optional and not installed by default. Keep `ENABLE_NEMO=false`, or run `pip install nemoguardrails` before enabling it. Deterministic guardrails stay active either way.

### Chat remains in approval state

Do not send a second chat message until `/api/approve` is called for the existing thread.

---

## Roadmap

Potential production extensions include:

- Automated test suite
- Authentication and role-based access control
- Live payment-provider integration
- Live order and CRM integrations
- Ticket creation and agent handoff
- Multi-language support
- Streaming model responses
- Admin and reviewer dashboards
- Redis or managed cache
- Kubernetes or managed container deployment
- Per-tenant memory partitions
- Fine-grained audit trails

---

## Documentation

- [Project Guide](docs/Enterprise_Multi_Agent_Customer_Support_Doc.md)
- [Implementation Order](docs/Enterprise_Multi_Agent_Implementation_Order.md)
- [Architecture Diagram](docs/Enterprise%20Multi-Agent%20Support%20Architecture.png)

---

## Contributing

Contributions are welcome.

1. Fork the repository.
2. Create a descriptive feature branch.
3. Make focused changes.
4. Run the application and relevant smoke tests.
5. Update documentation for configuration or behavior changes.
6. Open a pull request with a clear summary and verification steps.

Do not include credentials, private customer data, or real payment information in issues or pull requests.

---

## License

This project is licensed under the [MIT License](LICENSE).