# Cartly AI — Intelligent E-Commerce Customer Support Platform

**An end-to-end e-commerce storefront paired with a multi-agent AI customer support assistant built on FastAPI, React, MongoDB, Groq, and hybrid RAG.**

**Live Demo:** [https://cartly-agentic-chatbot.netlify.app/](https://cartly-agentic-chatbot.netlify.app/)

---

## Table of Contents

- [Project Overview](#project-overview)
- [Problem Statement](#problem-statement)
- [Key Features](#key-features)
- [System Architecture](#system-architecture)
- [AI Architecture](#ai-architecture)
- [Technology Stack](#technology-stack)
- [Application Workflow](#application-workflow)
- [Project Structure](#project-structure)
- [Installation and Setup](#installation-and-setup)
- [Environment Variables](#environment-variables)
- [Demo Account](#demo-account)
- [API Documentation](#api-documentation)
- [Testing](#testing)
- [Security and Privacy](#security-and-privacy)
- [Current Limitations](#current-limitations)
- [Future Enhancements](#future-enhancements)
- [Contributing](#contributing)
- [License](#license)
- [Author / Project Credits](#author--project-credits)

---

## Project Overview

**Cartly AI** combines a functional e-commerce web application (**Cartly**) with **Maya**, a multi-agent AI customer support executive embedded directly into the storefront.

Customers can browse products, manage a shopping cart, place orders, track deliveries, request cancellations or returns, update profile details via OTP, and manage support tickets. Through the in-app chat widget, Maya handles both informational policy questions and authenticated account/order actions by routing requests to specialized AI agents backed by server-side business rules, tool calling, and Retrieval-Augmented Generation (RAG).

---

## Problem Statement

Conventional e-commerce support systems frequently suffer from:

- **Repetitive, high-volume queries** (e.g., *"Where is my order?"*, *"How long do UPI refunds take?"*) that consume human agent capacity.
- **Delayed responses and rigid scripted bots** that cannot inspect live order state, apply eligibility rules, or execute multi-step workflows such as cancellations and OTP-verified updates.
- **Inconsistent policy enforcement** when natural-language responses diverge from actual backend rules.
- **Security risks** when LLM-based assistants are given overly broad database access or unguarded user identifiers.

Cartly AI addresses these issues by separating **conversational routing and reasoning** (LLM) from **deterministic business rules and data access** (Python service layer).

---

## Key Features

- **AI Customer Support Assistant (Maya)**: Persistent chat widget with conversation history, OTP SMS simulation display in dev mode, and per-turn lookup traces (`agents`, tool names, argument previews, character counts).
- **Multi-Agent Orchestration**: Two-stage Groq pipeline where a lightweight router model selects 1–3 specialist agents (`orders`, `profile`, `tickets`, `policy`, `chitchat`), and a tool-calling model executes only the selected agents' tools.
- **Order Tracking, Delay Detection, and Cancellation**: Real-time tracking timelines, delivery partner details when out for delivery, automatic delay detection, and rule-gated cancellations with automatic restocking and refund initiation.
- **Returns and Refund Management**: Return eligibility checks (return window and reason validation), pickup scheduling, and refund status tracking across payment methods.
- **OTP-Based Profile and Order Updates**: 6-digit OTP verification for changing account name, email, or phone number, as well as updating an order's delivery address or contact phone.
- **Smart Complaint and Ticket Management**: Duplicate-ticket prevention, SLA tracking, overdue ticket escalation, customer notes, and simulated hub responses (hold, reschedule, cancel, reply, resolve).
- **Hybrid RAG Policy Retrieval**: Searches markdown help-centre documents (`support_docs/*.md`) using combined BM25 keyword scoring and local `fastembed` vector embeddings.
- **Customer Authentication and Data Isolation**: JWT (`HS256`) authentication, `bcrypt` password hashing, and server-side `user_id` binding on all endpoints and AI tools.
- **E-Commerce Storefront**: Product search, category filtering, sorting, cart management, checkout (UPI, Card, Net Banking, COD), order history, and demo simulation controls.

---

## System Architecture

Cartly AI is organized into a React single-page frontend, a FastAPI backend with deterministic domain services, a MongoDB persistence layer (Atlas or `mongomock-motor`), and an AI orchestration + RAG subsystem.

```mermaid
flowchart TB
    subgraph Client["Frontend (React + Vite)"]
        UI["Storefront Pages & SupportChat Widget"]
    end

    subgraph API["Backend (FastAPI)"]
        Router["REST Routers (/api, /api/chat, /api/dev)"]
        Auth["JWT Auth & bcrypt Security"]
        Services["Domain Services (accounts, catalog, orders, tickets, policies)"]
    end

    subgraph AI["AI Orchestration Layer"]
        Orch["Orchestrator (Router + Tool Loop)"]
        Agents["Specialist Agents (orders, profile, tickets, policy, chitchat)"]
        Tools["ToolBox (user_id bound server-side)"]
        RAG["Hybrid RAG (BM25 + fastembed)"]
    end

    subgraph Data["Storage & External Services"]
        DB[("MongoDB Atlas / mongomock-motor")]
        Docs["support_docs/*.md"]
        Groq["Groq API (gpt-oss-20b / gpt-oss-120b)"]
    end

    UI -->|"/api/* (Vite proxy)"| Router
    Router --> Auth
    Router --> Services
    Router --> Orch
    Orch --> Agents
    Agents --> Tools
    Tools --> Services
    Tools --> RAG
    RAG --> Docs
    Services --> DB
    Orch --> Groq
```

---

## AI Architecture

### 1. Router Agent
- Implemented in `backend/app/ai/orchestrator.py` (`route()`).
- Uses a fast model (`ROUTER_MODEL`, default `openai/gpt-oss-20b`) with JSON output to classify each user message—along with the previous agents and recent turns—into **1 to 3 specialist agents** from `orders`, `profile`, `tickets`, `policy`, and `chitchat`.
- If the router call fails, `_fallback_route()` provides deterministic regex-based routing (including routing short confirmations and OTP codes back to the previous turn's agents).

### 2. Specialist Agents
Defined in `backend/app/ai/agents.py`, each agent has a focused instruction block and a strict subset of tools:

| Agent | Responsibility | Exposed Tools |
|---|---|---|
| `orders` | Tracking, delays, cancellations, returns, refunds, order address/phone updates | `list_recent_orders`, `find_order`, `get_order_tracking`, `get_order_info`, `check_order_actions`, `cancel_order`, `request_return`, `get_refund_status`, `request_order_address_change`, `request_order_phone_change`, `verify_otp`, `search_policy` |
| `profile` | Account details and OTP-verified name/email/phone updates | `get_profile`, `request_profile_update`, `verify_otp`, `search_policy` |
| `tickets` | Raising, viewing, updating, and escalating support tickets | `raise_ticket`, `get_ticket`, `list_tickets`, `add_ticket_note`, `escalate_ticket`, `get_order_tracking`, `get_refund_status`, `find_order`, `list_recent_orders` |
| `policy` | General store rules, timelines, and FAQ queries | `search_policy` |
| `chitchat` | Greetings, thanks, and polite redirection for off-topic queries | *(none)* |

### 3. Tool-Calling Mechanism
- Executed by `run_turn()` in `backend/app/ai/orchestrator.py` using `AGENT_MODEL` (default `openai/gpt-oss-120b`) for up to `MAX_TOOL_ROUNDS = 6` rounds with `parallel_tool_calls=False`.
- Only tools belonging to the routed agents are included in the schema sent to Groq.
- Every tool execution is recorded in a `trace` list (tool name, truncated arguments, payload size, and error flag) returned alongside the reply.

### 4. Retrieval-Augmented Generation (RAG)
- Implemented in `backend/app/ai/rag.py` (`KnowledgeBase`).
- Loads all markdown files from `support_docs/*.md` and splits them by `##` headings into structured chunks (`source`, `title`, `heading`, `text`).
- Performs hybrid retrieval over the top 3 sections (`search_policy`):
  - **BM25 keyword score** (weight `0.4`)
  - **Vector cosine similarity** (weight `0.6`) using `fastembed` (`BAAI/bge-small-en-v1.5`), cached under `backend/.rag_cache/`.
- Automatically falls back to BM25-only retrieval if embeddings cannot be loaded (e.g., offline environments).

### 5. Business-Rule Enforcement
- Deterministic rules live in `backend/app/services/policies.py` and the service layer—not in prompts alone.
- Examples:
  - Orders can only be cancelled in `confirmed` or `packed` status, and `cancel_order` / `request_return` require `confirmed=true`.
  - Address changes are allowed only before dispatch (`confirmed`, `packed`), at most once per order, and within the same delivery hub area.
  - Phone changes on an order are allowed up to `out_for_delivery`, at most twice per order.
  - Profile, address, and phone updates require a valid 6-digit OTP.

### 6. Data Minimisation and Security Guardrails
- `ToolBox(user_id)` binds the authenticated customer's ID server-side; the LLM can never supply or override `user_id`.
- `get_order_info(sections=[...])` and `get_profile(fields=[...])` return only the requested sections/fields, with email and phone masked by default unless explicitly requested.
- Tool responses are capped at 4,000 characters per tool message.

---

## Technology Stack

| Category | Technologies |
|---|---|
| **Frontend** | React 18 (`^18.3.1`), React Router DOM (`^6.28.0`), Vite (`^5.4.11`), `@vitejs/plugin-react` |
| **Backend** | Python, FastAPI, Uvicorn (`uvicorn[standard]`), Pydantic / `pydantic-settings`, `python-multipart` |
| **Database** | MongoDB (`pymongo>=4.10` `AsyncMongoClient` for Atlas; `mongomock-motor` for in-memory mode) |
| **AI & LLM** | Groq Python SDK (`groq` `AsyncGroq`), `openai/gpt-oss-20b` (router), `openai/gpt-oss-120b` (agent) |
| **Retrieval (RAG)** | `fastembed` (`BAAI/bge-small-en-v1.5`), NumPy, custom BM25 + cosine hybrid scorer |
| **Auth & Security** | `PyJWT` (`HS256`), `bcrypt` |
| **Testing** | `pytest` (with FastAPI `TestClient` and mocked Groq client) |

---

## Application Workflow

1. **Registration & Login**: A customer registers or logs in via `/api/auth/register` or `/api/auth/login`. The backend hashes passwords with `bcrypt` and issues a `HS256` JWT stored in `localStorage`.
2. **Shopping & Order Placement**: Customers browse products (`/api/products`), update their cart (`/api/cart`), and place orders (`/api/orders`) using a saved address and payment method (`upi`, `card`, `netbanking`, or `cod`).
3. **Interacting with Maya**: In the `SupportChat` widget, the customer sends a message to `POST /api/chat`.
4. **Agent Selection & Tool Execution**: The orchestrator routes the message to 1–3 specialist agents and runs the tool-calling loop against `ToolBox(user["_id"])`.
5. **Database Lookup & Policy Retrieval**: Tools query MongoDB (`orders`, `tickets`, `users`, `otps`) or `KnowledgeBase.search()` over `support_docs/`.
6. **Action Execution & Response**: State-changing operations (cancelling, returning, raising tickets, requesting/verifying OTPs) are validated by the service layer, persisted to MongoDB, and summarized by Maya in plain text alongside simulated SMS notifications (when `DEV_MODE=true`).

---

## Project Structure

```text
ecc/
├── backend/
│   ├── app/
│   │   ├── ai/
│   │   │   ├── agents.py          # Specialist agent definitions and tool scopes
│   │   │   ├── orchestrator.py    # Router + tool-calling loop + persona prompt
│   │   │   ├── rag.py             # Hybrid BM25 + fastembed RAG over support_docs/
│   │   │   └── tools.py           # Server-side user-bound ToolBox
│   │   ├── routers/
│   │   │   ├── shop.py            # Storefront, auth, cart, orders, tickets, and /api/dev routes
│   │   │   └── support.py         # /api/chat and /api/chat/history endpoints
│   │   ├── services/
│   │   │   ├── accounts.py        # Auth, profile, saved addresses, OTP lifecycle
│   │   │   ├── catalog.py         # Product search, sorting, cart management
│   │   │   ├── common.py          # IDs, UTC helpers, formatting, ServiceError
│   │   │   ├── orders.py          # Order lifecycle, cancel, return, refund, dev simulation
│   │   │   ├── policies.py        # Deterministic business rules & constants
│   │   │   └── tickets.py         # Ticket creation, notes, SLA escalation, hub actions
│   │   ├── config.py              # Pydantic Settings loaded from backend/.env
│   │   ├── db.py                  # Async MongoDB Atlas / mongomock-motor client & indexes
│   │   ├── main.py                # FastAPI app, lifespan seeding, CORS, /api/health
│   │   ├── security.py            # bcrypt hashing & JWT verification
│   │   └── seed.py                # Initial products, hubs, demo user, and 8 demo orders
│   ├── tests/
│   │   ├── test_flows.py          # End-to-end API & business-rule tests
│   │   └── test_orchestrator.py   # Orchestrator routing, scoping, and tool-trace tests
│   ├── .env.example               # Environment variable template
│   └── requirements.txt           # Python dependencies
├── frontend/
│   ├── src/
│   │   ├── components/            # Navbar, ProductCard, SupportChat
│   │   ├── pages/                 # Home, Product, Auth, Cart, Checkout, Orders, OrderDetail, Tickets, Profile
│   │   ├── api.js                 # Fetch wrapper with JWT header and /api prefix
│   │   ├── App.jsx                # Route configuration and protected routes
│   │   ├── main.jsx               # React entry point
│   │   ├── store.jsx              # AppProvider context (auth, cart, toast, chat state)
│   │   └── styles.css             # Application styles
│   ├── index.html
│   ├── package.json
│   └── vite.config.js             # Vite dev server (port 5173) + /api proxy to :8000
├── support_docs/                  # 10 Markdown policy/FAQ docs indexed by RAG
│   ├── 01_order_cancellation.md
│   ├── 02_returns_and_replacements.md
│   ├── 03_refund_policy.md
│   ├── 04_delivery_and_tracking.md
│   ├── 05_modifying_orders.md
│   ├── 06_account_and_profile.md
│   ├── 07_payments.md
│   ├── 08_tickets_and_escalation.md
│   ├── 09_general_faq.md
│   └── 10_agent_communication_guidelines.md
├── .gitignore
└── README.md
```

---

## Installation and Setup

### Prerequisites

- **Python** 3.10+
- **Node.js** 18+ and **npm**
- **Groq API key** (free tier available from [console.groq.com](https://console.groq.com))
- *(Optional)* **MongoDB Atlas** cluster URI (otherwise runs in-memory via `mongomock://`)

### 1. Clone the Repository

```bash
git clone https://github.com/ramyakn1907/Agentic-Customer-Support-for-e-commerce-.git
cd Agentic-Customer-Support-for-e-commerce-
```

### 2. Backend Setup

Create and activate a virtual environment, then install dependencies:

**Windows (PowerShell):**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**macOS / Linux:**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Configure Environment Variables

Copy the template and fill in your values:

**Windows (PowerShell):**
```powershell
Copy-Item .env.example .env
```

**macOS / Linux:**
```bash
cp .env.example .env
```

- **Groq API**: Create a key at [console.groq.com](https://console.groq.com) and set `GROQ_API_KEY` in `backend/.env`.
- **MongoDB Atlas (optional)**: Replace `MONGODB_URI=mongomock://` with your `mongodb+srv://<user>:<password>@<cluster>.mongodb.net/` URI for persistent storage. Leave `mongomock://` for ephemeral in-memory testing.

### 4. Start the Backend

From `backend/`:

**Windows (PowerShell):**
```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

**macOS / Linux:**
```bash
uvicorn app.main:app --reload --port 8000
```

The API will be available at `http://127.0.0.1:8000` (interactive OpenAPI docs at `http://127.0.0.1:8000/docs`).

### 5. Frontend Setup and Startup

In a second terminal, from the repository root:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies all `/api` requests to `http://127.0.0.1:8000`.

---

## Environment Variables

All backend configuration is loaded by `Settings` in `backend/app/config.py` from `backend/.env` (template: `backend/.env.example`):

| Variable | Default | Description |
|---|---|---|
| `MONGODB_URI` | `mongomock://` | MongoDB Atlas connection string, or `mongomock://` for in-memory dev storage. |
| `MONGODB_DB` | `cartly` | Target MongoDB database name. |
| `JWT_SECRET` | `change-me-in-production` | Secret key used to sign `HS256` JWTs. Replace with a strong random string. |
| `GROQ_API_KEY` | `""` | **Required for AI chat.** API key from `https://console.groq.com`. |
| `ROUTER_MODEL` | `openai/gpt-oss-20b` | Model used by the router to select specialist agents. |
| `AGENT_MODEL` | `openai/gpt-oss-120b` | Model used by specialist agents for tool calling and responses. |
| `REASONING_EFFORT` | `low` | Reasoning effort parameter passed to Groq chat completions. |
| `DEV_MODE` | `true` | Enables `/api/dev/*` simulation endpoints and displays simulated OTP SMS messages in the UI. Set to `false` in production. |

Additional optional overrides supported by `Settings` in `backend/app/config.py`: `JWT_EXPIRE_MINUTES` (`1440`), `EMBEDDING_MODEL` (`BAAI/bge-small-en-v1.5`), and `CORS_ORIGINS` (`http://localhost:5173,http://127.0.0.1:5173`).

---

## Demo Account

On first startup, `backend/app/seed.py` seeds products, delivery hubs, 8 sample orders in various states, and a demo customer account:

- **Email**: `demo@cartly.com`
- **Password**: `Demo@123`

### Demo Scenarios & Simulated Controls

All SMS/OTP delivery, courier progression, bank refund confirmations, and delivery hub actions are **simulated** for testing:

| Prompt to Try in Chat | Expected Behavior |
|---|---|
| *"Where is my smartwatch?"* | Detects late order (`OD1000000001`), apologizes, and offers to raise a ticket to Bengaluru Central Hub. |
| *"Order OD1000000002 delivery partner number?"* | Returns the assigned delivery partner's name and phone number. |
| *"Cancel my power bank order"* | Confirms intent first, then cancels and initiates refund calculation. |
| *"Cancel my smartwatch order"* | Refuses cancellation because the order has already reached the hub. |
| *"I want to return the headphones"* | Collects a return reason and creates a pickup request. |
| *"Return my running shoes"* | Refuses return because the 10-day return window has expired. |
| *"Refund for my cancelled earbuds?"* | Detects overdue refund and offers a ticket to the Refunds Desk. |
| *"Change my phone number to 98xxxxxx01"* | Sends a simulated OTP SMS in chat/profile, then applies the update after verification. |
| *"Change delivery address of OD1000000005"* | Validates Bengaluru hub coverage, verifies via OTP, and enforces the 1-change limit. |
| *"How long does a card refund take?"* | Retrieves the answer from `support_docs/` via RAG (7 days). |

You can also use the **🧪 Demo controls** on **Order Detail** (`/orders/:id`) to advance order stages, simulate a delivery delay, or mark refunds credited, and the **🧪 Hub demo** toggle on **Tickets** (`/tickets`) to hold, reschedule, or cancel orders from the hub or send custom hub replies.

---

## API Documentation

### Health

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/health` | Returns service status, AI configuration state, and DB mode (`memory` or `atlas`). |

### Authentication & Profile (`/api`)

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/auth/register` | Register a new customer account and return a JWT. |
| `POST` | `/api/auth/login` | Authenticate an existing customer and return a JWT. |
| `GET` | `/api/me` | Get the authenticated customer's profile and saved addresses. |
| `POST` | `/api/me/otp/request` | Request an OTP for profile, order address, or order phone updates. |
| `POST` | `/api/me/otp/verify` | Verify a 6-digit OTP and apply the pending update. |
| `POST` | `/api/me/addresses` | Add a saved delivery address. |
| `DELETE` | `/api/me/addresses/{address_id}` | Delete a saved delivery address. |

### Catalogue & Cart (`/api`)

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/products` | Search, filter (`category`), and sort (`relevance`, `price_asc`, `price_desc`, `rating`) products. |
| `GET` | `/api/categories` | List available product categories. |
| `GET` | `/api/products/{product_id}` | Retrieve details for a single product. |
| `GET` | `/api/cart` | Retrieve the authenticated user's cart and totals. |
| `PUT` | `/api/cart` | Set quantity (`0`–`10`) for a product in the cart. |

### Orders & Tickets (`/api`)

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/orders` | Place a new order from the current cart. |
| `GET` | `/api/orders` | List orders for the authenticated customer. |
| `GET` | `/api/orders/{order_id}` | Get full order details, timeline, return/refund info, and action eligibility. |
| `POST` | `/api/orders/{order_id}/cancel` | Cancel an eligible order (`confirmed` or `packed`). |
| `POST` | `/api/orders/{order_id}/return` | Request a return on an eligible delivered order. |
| `GET` | `/api/return-reasons` | List valid return reason codes and labels. |
| `GET` | `/api/tickets` | List support tickets for the authenticated customer. |
| `GET` | `/api/tickets/{ticket_id}` | Get full ticket details and update timeline. |

### AI Support Chat (`/api/chat`)

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/chat/history` | Retrieve the customer's recent chat messages, traces, and simulated SMS items. |
| `DELETE` | `/api/chat/history` | Clear the customer's chat session. |
| `POST` | `/api/chat` | Send a message to Maya and receive the reply, active agent labels, tool trace, and simulated SMS. |

### Dev Simulation Endpoints (`/api/dev`, active only when `DEV_MODE=true`)

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/dev/orders/{order_id}/advance` | Advance an order or return to the next workflow stage. |
| `POST` | `/api/dev/orders/{order_id}/delay` | Shift `expected_delivery` into the past to simulate a courier delay. |
| `POST` | `/api/dev/orders/{order_id}/complete-refund` | Mark an initiated refund as `completed`. |
| `POST` | `/api/dev/tickets/{ticket_id}/update` | Append a simulated support/hub update message and status. |
| `POST` | `/api/dev/tickets/{ticket_id}/hub-action` | Execute a simulated hub action (`hold`, `reschedule`, `cancel`) on the linked order and update the ticket. |

---

## Testing

The backend includes automated tests in `backend/tests/` covering:
- **`test_flows.py`**: Registration, product search, cart, order placement, cancellation, cross-user order isolation, delay/partner tracking, ticket creation/escalation, return/cancellation policy rules, OTP verification flows, and RAG policy search.
- **`test_orchestrator.py`**: Router + specialist tool scoping, minimal-section retrieval, confirmation gates, OTP SMS forwarding, and keyword fallback when the router fails (using a mocked Groq client so no `GROQ_API_KEY` is required).

Run the test suite from `backend/`:

**Windows (PowerShell):**
```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

**macOS / Linux:**
```bash
pytest tests -q
```

---

## Security and Privacy

- **JWT Authentication**: Protected routes require a valid `HS256` bearer token (`backend/app/security.py`).
- **Password & OTP Hashing**: Passwords and OTP codes are hashed with `bcrypt`.
- **OTP Verification**: Account edits and order address/phone updates require a time-limited 6-digit OTP with attempt limits.
- **Customer Data Isolation**: All order, ticket, cart, and AI tool queries filter by the server-verified `user["_id"]`; users cannot access another user's records.
- **Backend-Enforced Business Rules**: Eligibility checks for cancellations, returns, delays, and modifications run in Python services regardless of LLM output.
- **Environment Variable Protection**: Secrets (`GROQ_API_KEY`, `JWT_SECRET`, `MONGODB_URI`) are loaded from `backend/.env`, which is excluded from version control via `.gitignore`.

---

## Current Limitations

This project is a functional prototype for demonstrating agentic customer support and is **not production-ready**:

- **No Real SMS Gateway**: OTPs are returned in API responses and displayed as simulated SMS messages in the UI when `DEV_MODE=true`.
- **Simulated Payments & Logistics**: Payment processing, courier tracking updates, bank refund settlements, and hub hold/reschedule/cancel actions are simulated via seed data and `/api/dev/*` endpoints.
- **Ephemeral Default Database**: When `MONGODB_URI=mongomock://`, all data resets whenever the backend restarts.
- **Unsecured Dev Endpoints**: `/api/dev/*` routes have no authentication guard and must be disabled in non-local environments by setting `DEV_MODE=false`.
- **Mocked AI Tests**: Orchestrator tests use a fake LLM client and do not evaluate live Groq model accuracy or latency.

---

## Future Enhancements

- **Real SMS / Email OTP Provider**: Integrate Twilio, AWS SNS, or a transactional email/SMS gateway when `DEV_MODE=false`.
- **Human Support Dashboard**: Build an authenticated internal portal for support agents and hub staff to manage tickets and order holds.
- **Live Payment & Logistics Webhooks**: Connect Razorpay/Stripe and courier webhooks for real payment capture, refunds, and tracking events.
- **Automated LLM Evaluation**: Add an evaluation harness measuring routing accuracy, tool-call precision, and hallucination rates against live models.
- **Multilingual Support**: Expand `support_docs/` retrieval and prompt evaluation for regional languages beyond English and Hinglish.

---

## Contributing

Contributions are welcome:

1. Fork the repository.
2. Create a feature branch (`git checkout -b feature/your-feature`).
3. Make your changes and run the backend test suite (`pytest tests -q`) and frontend build (`npm run build`).
4. Commit your changes and open a pull request with a clear description.

---

## License

No license file has been specified in this repository. All rights reserved by the project author unless a license is added.

---

## Author / Project Credits

- **Author**: [ramyakn1907](https://github.com/ramyakn1907)
- **Repository**: [Agentic-Customer-Support-for-e-commerce-](https://github.com/ramyakn1907/Agentic-Customer-Support-for-e-commerce-)
