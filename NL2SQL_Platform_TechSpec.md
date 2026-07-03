# NL-to-SQL AI Platform — Technical Specification

**Version:** 1.0 | **Status:** Draft for build

---

## 1. Overview

A web app that converts natural language into ready-to-run SQL. Two operating modes per chat, one selectable target dialect, voice input, persistent chat history with a 6-day sliding TTL, and a per-chat "Schema View" screen showing the DB structure inferred so far.

**Primary output:** ready-to-run SQL (DDL + DML + queries).
**Secondary output:** a sandboxed sample-data demo run so the user can see what the SQL actually does before taking it away.

---

## 2. Core Modes (selected per chat, locked at chat creation)

| Mode | Input | Behavior |
|---|---|---|
| **Connect Mode** | User uploads/pastes an existing schema (DDL, or connects a read-only live DB to introspect) | NL question → RAG retrieves relevant tables/columns/FKs → generates SQL that matches the *real* schema |
| **Design Mode** | User describes a system/app in plain English, no schema exists yet | LLM designs a normalized schema incrementally (tables, columns, types, keys, relationships) as the conversation progresses, then generates DDL + sample DML/queries against it |

Both modes share the same chat UI, RAG engine, gap-filling layer, and demo-execution sandbox — they differ only in *where the schema truth comes from* (user-provided vs. LLM-designed-and-persisted).

---

## 3. High-Level Architecture

```
┌─────────────────────────────────────────────────────────────┐
│  React Frontend (Chat UI, Sidebar, Schema View, Voice Input) │
└───────────────┬─────────────────────────────┬───────────────┘
                │ REST/WS                    │ WebSpeech/Whisper
┌───────────────▼─────────────────────────────▼───────────────┐
│                    FastAPI Backend (API Gateway)              │
│  Auth │ Chat Service │ Schema Service │ Generation Service    │
└───────┬───────────────┬───────────────┬───────────────┬──────┘
        │               │               │               │
┌───────▼──────┐ ┌──────▼──────┐ ┌──────▼───────┐ ┌─────▼──────┐
│ Orchestrator │ │ Vector Store │ │ Dialect       │ │ Sandbox    │
│ (LangGraph)  │ │ (pgvector)   │ │ Transpiler    │ │ Execution  │
│ - Intent     │ │ - schema     │ │ (sqlglot)     │ │ Engine     │
│ - Gap-fill   │ │   embeddings │ │               │ │ (ephemeral │
│ - SQL gen    │ │ - design     │ │               │ │  SQLite/   │
│ - Verify     │ │   patterns   │ │               │ │  Postgres  │
└───────┬──────┘ └─────────────┘ └──────────────┘ └────────────┘
        │
┌───────▼─────────────────────────────────────────────────────┐
│  App Metadata DB (Postgres): users, chats, messages, schemas, │
│  connections, generated_artifacts                              │
└─────────────────────────────────────────────────────────────┘
```

---

## 4. Tech Stack

| Layer | Choice | Notes |
|---|---|---|
| Frontend | React + TypeScript | Matches existing stack |
| Backend | FastAPI (Python) | Matches existing stack |
| Orchestration | LangChain / LangGraph | Multi-step agent: intent → retrieve → gap-fill → generate → verify |
| Vector store | pgvector (inside app's Postgres) | Avoids a second DB system for MVP; swappable for a dedicated vector DB later |
| App metadata DB | PostgreSQL | Users, chats, schemas, connections |
| SQL dialect transpilation | `sqlglot` | Validates/transpiles generated SQL into the user-selected target dialect |
| Sandbox execution | Ephemeral SQLite (default) or containerized Postgres/MySQL (per dialect) | Spun up per demo-run, seeded with synthetic sample data, torn down after |
| Voice input | Web Speech API (browser-native) for MVP → Whisper API backend as an upgrade path | Web Speech = zero infra cost, real-time; Whisper = better accuracy/multilingual |
| Containerization | Docker | Matches existing stack |
| Hosting | AWS (ECS/Fargate + RDS Postgres + S3 for exported files) | Matches existing stack |
| Auth | JWT + OAuth (Google) | Standard |

---

## 5. App Metadata Data Model

```
users
  id, email, password_hash, oauth_provider, created_at

chats
  id, user_id, title, mode (connect|design), dialect, 
  created_at, last_visited_at, expires_at, status (active|archived|deleted)

messages
  id, chat_id, role (user|assistant), content, 
  input_type (text|voice), created_at

schema_state
  id, chat_id, version, tables_json (current inferred/connected schema snapshot), 
  updated_at
  -- tables_json: [{name, columns:[{name,type,constraints}], 
  --   primary_key, foreign_keys:[...], notes}]

connections           -- Connect Mode only
  id, chat_id, source_type (upload_ddl|live_readonly), 
  encrypted_credentials (nullable), raw_ddl_ref (S3 path), 
  introspected_at

generated_artifacts
  id, chat_id, message_id, sql_type (ddl|dml|query), 
  sql_text, dialect, demo_run_result_json (nullable)

schema_embeddings      -- pgvector table
  id, chat_id, source (table|column|design_pattern), 
  ref_id, embedding_vector, text_content
```

---

## 6. RAG Pipeline

**Connect Mode — retrieval corpus:**
- Table/column names, types, constraints, FK relationships
- Column comments/business glossary if provided
- A small sample of real row values (for value-format grounding, e.g. date formats, enum values) — capped and anonymizable

**Design Mode — retrieval corpus:**
- A curated library of schema design patterns per domain (e-commerce, fintech, SaaS, healthcare, social/content) — pre-embedded, static, ships with the app
- Naming convention and normalization best-practice snippets
- The chat's own evolving `schema_state` (so far-designed tables), re-embedded on each update so later turns stay consistent with earlier ones

**Retrieval flow (both modes):** embed the NL query → top-k retrieval from the relevant corpus → inject retrieved context + running `schema_state` into the generation prompt.

---

## 7. NLU & Gap-Filling Logic

Ambiguity is classified into two tiers by the orchestrator:

| Tier | Example | Behavior |
|---|---|---|
| **Low-risk / conventional** | "users table" for "get all users" when a `users` table already exists; default `created_at` for "recent" | Auto-fill using the most common convention or existing schema match. Response states the assumption inline: *"Assumed `created_at` for 'recent' — say if you meant something else."* |
| **High-risk / multiple plausible interpretations** | "get top customers" — by revenue? by order count? by recency? No matching table exists yet | Orchestrator asks a single, targeted clarifying question in-chat before generating final SQL, rather than guessing |

This keeps the tool fast for the common case (silent, transparent defaulting) while avoiding silently-wrong SQL on genuinely ambiguous requests.

---

## 8. SQL Generation Pipeline

1. Parse intent (DDL/schema-design vs. DML/query) from the NL message
2. Retrieve RAG context (Section 6) + current `schema_state`
3. Gap-fill (Section 7) — auto-fill or ask
4. Generate SQL in a canonical internal dialect
5. Transpile to the chat's selected target dialect via `sqlglot`
6. **Self-verify:** run the generated SQL through a syntax/semantic linter (`sqlglot` parse + FK/column existence check against `schema_state`) before returning it
7. If Design Mode: update `schema_state`, re-embed changed tables
8. Return SQL to chat + offer "Run demo" action

---

## 9. Sample Demo Execution Engine

- On "Run demo": spin up an ephemeral sandbox instance matching the target dialect (SQLite for fast default; containerized Postgres/MySQL for dialect-specific behavior when needed)
- Auto-generate small synthetic sample data conforming to the current schema (respecting types, FKs, uniqueness)
- Execute the DDL to build the schema, then the DML/query
- Return a results preview (table view) in the Schema View or inline in chat
- Sandbox is destroyed immediately after the run — no persistence of demo data

---

## 10. Voice-to-Text

- **MVP:** Web Speech API in-browser, streaming transcription into the chat input box, editable before send
- **Upgrade path:** backend Whisper API call for users needing higher accuracy or non-English input; toggle in settings
- Transcribed text is treated identically to typed text by the NLU pipeline

---

## 11. Frontend UI/UX Spec

**Sidebar**
- Chat list, most recent first
- Each chat shows title (auto-generated from first message), mode badge (Connect/Design), dialect badge
- Chats visually fade/flag as they approach TTL expiry (see Section 12)
- New Chat button → mode + dialect selector modal before first message

**Main Chat Interface**
- Standard chat: user/assistant bubbles, streaming responses
- Mic icon in input bar for voice input
- Each assistant SQL response rendered in a code block with: Copy, Run Demo, "View Schema" buttons
- Inline assumption/clarification flags rendered distinctly (e.g. subtle callout style) from normal response text

**Schema View (per-chat, separate screen)**
- Accessible via a tab/button from the chat header
- ER-diagram-style visualization of `schema_state`: tables as cards, columns with types/keys, relationship lines for FKs
- Read-only in Connect Mode (reflects the real connected/uploaded schema)
- Editable/annotatable in Design Mode — user can rename/adjust a field, which re-triggers schema versioning
- Version history dropdown (schema evolves turn by turn in Design Mode)

---

## 12. Chat Lifecycle & Retention

- **Sliding 6-day TTL:** `expires_at = last_visited_at + 6 days`, refreshed on every visit to that chat
- At expiry: chat status → `archived` (hidden from sidebar, not yet deleted), grace period of 48h
- After grace period: nightly cron job hard-deletes archived chats (messages, schema_state, generated_artifacts, embeddings) past their grace window
- User can pin a chat to exempt it from TTL expiry (optional nice-to-have, flagged in roadmap)

---

## 13. API Endpoints (representative, not exhaustive)

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/auth/login`, `/auth/oauth/google` | Auth |
| POST | `/chats` | Create chat (mode, dialect) |
| GET | `/chats` | List active chats (sidebar) |
| GET | `/chats/{id}` | Get chat + message history |
| POST | `/chats/{id}/messages` | Send NL message (text or transcribed voice) → streamed SQL response |
| GET | `/chats/{id}/schema` | Get current `schema_state` |
| POST | `/chats/{id}/connections` | Upload DDL / connect live read-only DB (Connect Mode) |
| POST | `/artifacts/{id}/run-demo` | Execute in sandbox, return result preview |
| GET | `/artifacts/{id}` | Get generated SQL artifact |
| DELETE | `/chats/{id}` | Manual delete |

WebSocket channel per chat for streaming assistant responses + voice transcription updates.

---

## 14. Security Considerations

- Live DB connections (Connect Mode) are **read-only**, credentials encrypted at rest, never logged, never sent to the LLM raw — only introspected schema metadata is used for RAG
- Sandbox execution is fully isolated/ephemeral, network-disabled, resource-capped, auto-destroyed
- Generated SQL is linted (Section 8, step 6) before being shown as "ready-to-run" to catch injection-shaped or destructive patterns (e.g. warn on `DROP`/`TRUNCATE` in Connect Mode responses)
- JWT auth on all endpoints, per-user row-level scoping on chats/schemas/connections

---

## 15. Non-Functional Requirements

- Streaming responses target <2s to first token
- RAG retrieval scoped per-chat to keep embedding search fast even with many total chats
- Sandbox spin-up target <3s (SQLite default; containerized dialects may take longer — set expectation in UI)
- Nightly TTL-cleanup job must be idempotent and safe to re-run

---

## 16. Suggested Build Phases

1. **MVP:** Design Mode only, single dialect (Postgres), text input, generate-only output, basic chat UI + sidebar, 6-day TTL
2. **+Connect Mode:** DDL upload/paste, schema-aware RAG, live read-only DB connection
3. **+Demo Execution:** sandbox engine, synthetic data generation, results preview
4. **+Voice Input:** Web Speech API integration
5. **+Schema View screen:** ER visualization, versioning
6. **+Multi-dialect:** dialect selector, sqlglot transpilation layer
7. **Hardening:** SQL linting/safety checks, Whisper upgrade path, pin-chat exemption from TTL
