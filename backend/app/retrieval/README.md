# From an analyst's question to a cited answer

This is the whole path a question takes, from the chat box to an answer that cites SEC filings by company, year, section and printed page. Some of it is built, some is the next step, and some is planned for later milestones. Each stage says which, and names the function that does the work, so you can open the code.

| Mark | Meaning |
|---|---|
| ✅ built | in the code today; the link opens it |
| 🔨 next | being built next |
| 🔜 planned | a later milestone; the name is the one [architecture.md](../../../docs/architecture.md) plans, so the file doesn't exist yet |

## Before any question: the filings are prepared (✅ Milestone 4, offline)

Questions are answered from **chunks**: passages of ≤ 800 tokens, each labelled with its filing, section and printed page, with an embedding (1,536 numbers) and a word index. They're made once, by a script, not during a question:

```text
25 SEC filings (.htm) → pages + sections → Markdown → 2,901 chunks → embeddings → Postgres
```

How that works: [backend/ingest/README.md](../../ingest/README.md). The result is two tables: `source_documents` (one row per filing) and `document_chunks` (one row per chunk).

## The whole path, at a glance

```mermaid
sequenceDiagram
    participant A as Analyst (browser)
    participant F as Frontend (React)
    participant B as Backend (FastAPI)
    participant AG as Agent (LLM)
    participant S as Search
    participant O as OpenAI
    participant DB as Postgres

    A->>F: types a question, presses Send
    F->>B: POST /chat/stream (question + token)
    B->>B: check the token and the thread's owner
    B->>AG: the question
    AG->>S: search_filings(question, company, year)
    S->>O: embed the question
    O-->>S: 1,536 numbers
    S->>DB: vector search + keyword search (filtered)
    DB-->>S: two ranked lists of chunk ids
    S->>S: merge with RRF, keep the top 8
    S->>DB: load the 8 chunks + their filings
    S-->>AG: 8 passages (text + company, year, section, pages)
    AG-->>B: answer text + citations
    B->>B: check every citation points to a passage it was given
    B-->>F: the answer, streamed word by word
    B->>DB: save question, answer, citations
    F-->>A: answer with clickable sources
```

**Today** the backend skips the agent and search: it streams a fixed stub answer. Milestone 5 built **Search** (the chat doesn't call it yet), Milestone 6 the **Agent**, Milestone 7 the citation checks and the sources in the UI.

## Stage by stage

### 1. The analyst asks (✅ built, Milestone 3)

The analyst types in the chat box. The AI SDK's `useChat` sends the whole conversation to the backend, with the user's login token added on every request.

| What | Where |
|---|---|
| Chat box | `ChatInput` in [ChatInput.tsx](../../../frontend/src/components/chat/ChatInput.tsx) |
| Sends the question, receives the stream | `useChat(...)` / `sendMessage` in `ChatView` ([ChatView.tsx](../../../frontend/src/components/chat/ChatView.tsx)) |
| URL + token on every send | `createChatTransport` in [chat.ts](../../../frontend/src/lib/chat.ts), `accessToken` in [http.ts](../../../frontend/src/lib/http.ts) |

**Data out:** `POST /chat/stream` with `{ id: <thread id>, messages: [... , {role: "user", parts: [{type: "text", text: "How did AWS sales change compared to the prior year?"}]}] }` and `Authorization: Bearer <token>`.

### 2. The backend checks who's asking (✅ built, Milestone 2–3)

Before any search or LLM work: is the token valid, and does this thread belong to this user? Then it takes the question's text from the last message.

| What | Where |
|---|---|
| The route | `stream_chat` in [api/chat.py](../api/chat.py) |
| Token → user (401 if invalid) | `get_current_user` in [auth/dependencies.py](../auth/dependencies.py) |
| Someone else's thread → 404 | `belongs_to_someone_else` in [database/chats.py](../database/chats.py) |
| The question's text | `_question_text` in [api/chat.py](../api/chat.py) |

**Data out:** the user, the thread id, and the question as a string.

### 3. The agent decides what to search for (🔜 Milestone 6)

The LLM agent reads the question and calls the search tool with the right filters. "How did AWS sales change in 2023?" → `search_filings(question, tickers=["AMZN"], fiscal_years=[2023])`. Search never guesses filters itself (step 18, decision 1). The agent may search more than once, e.g. to compare two years.

| What | Where (planned) |
|---|---|
| The agent and its instructions | `app/assistant/agent.py`, `app/assistant/instructions.md` |
| The search tool it calls | `search_filings`, which calls stage 4's `search` |

**Today:** the stub (`stub_answer` in [chat/stub.py](../chat/stub.py)) stands in for stages 3–6.

### 4. Search finds the best chunks (✅ Milestone 5)

This folder. Five steps, walked through with an example in [notes/rag/search-step-by-step.md](../../../notes/rag/search-step-by-step.md):

| Step | What it does | Function | Status |
|---|---|---|---|
| 4a | Question → 1,536 numbers (same model as the chunks) | `embed_question` in [embeddings.py](embeddings.py) | ✅ |
| 4b | Chunks closest **in meaning**, top 50, filtered | `vector_search` in [queries.py](queries.py) | ✅ |
| 4c | Chunks with the most of the question's **words**, top 50, filtered | `keyword_search` in [queries.py](queries.py) | ✅ |
| 4d | Merge the two lists by rank (RRF, k = 60) | `reciprocal_rank_fusion` in [fusion.py](fusion.py) | ✅ |
| 4e | All of the above, then load the top 8 chunks with their filing's details | `search` (and `fuse_and_load`) in [retriever.py](retriever.py) → list of `Passage` | ✅ |

Filters (`Filters` in [queries.py](queries.py): companies, fiscal years) are applied inside 4b and 4c, before ranking.

**Data out:** 8 `Passage`s, each with: ticker, company, fiscal year, form, section, `page_start`–`page_end`, the SEC URL, the chunk's text, and how it ranked (vector rank, keyword rank, RRF score).

### 5. The agent writes the answer (🔜 Milestone 6)

The LLM gets the question and the passages, with instructions: answer **only** from the passages, cite every claim, and say "not enough evidence" if they don't contain the answer. It returns typed output, not free text: the answer plus a list of citations, each pointing at one passage.

| What | Where (planned) |
|---|---|
| Typed output: `GroundedAnswer`, `Citation`, `SourcePassage` | `app/assistant/outputs.py` |
| What the agent gets (user, thread, retriever) | `DocumentAgentDeps` in `app/assistant/deps.py` |

### 6. The backend checks the citations (🔜 Milestone 7)

The product promise is "every claim is cited", so the backend checks rather than trusts: every citation must point to a passage that search returned *for this question*. If not, the user gets a clear failure instead of a polished, unsupported answer.

| What | Where (planned) |
|---|---|
| Citation checks | `app/grounding/validator.py` |

### 7. The answer streams back and is saved (✅ built with the stub; citations 🔜 Milestone 7)

The answer goes to the browser in pieces (Server-Sent Events, in the AI SDK's format), so the analyst sees it appear word by word. Once complete, the question and answer are saved. A new chat's thread is created at that moment.

| What | Where |
|---|---|
| One stream event | `sse` in [chat/streaming.py](../chat/streaming.py) |
| The event sequence (start, text-delta…, finish) | `events()` inside `stream_chat` in [api/chat.py](../api/chat.py) |
| Save question + answer (+ create the thread) | `save_turn` in [database/chats.py](../database/chats.py) |
| Save citations (🔜) | `message_citations` table, written alongside `save_turn` |

### 8. The analyst reads the answer and its sources (✅ text; sources 🔜 Milestone 7)

The answer appears as it streams. Later, each citation is shown as a source the analyst can open: company, filing, section, printed page, and a link to the filing on sec.gov.

| What | Where |
|---|---|
| Showing the messages | `ChatView` in [ChatView.tsx](../../../frontend/src/components/chat/ChatView.tsx) |
| Sources under the answer (🔜) | Milestone 7 (architecture step 13) |

## Where each milestone fits

| Milestone | Stages | Status |
|---|---|---|
| 3: chat end to end | 1, 2, 7, 8 (text) | ✅ with a stub answer |
| 4: ingestion | the chunks everything reads | ✅ |
| 5: search | 4 | ✅ (measured: [step-22-search-results.md](../../../docs/plans/step-22-search-results.md)) |
| 6: the agent | 3, 5 | 🔜 |
| 7: citations + grounding + final UI | 6, 7 (citations), 8 (sources) | 🔜 |
