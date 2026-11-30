# Ingestion: from SEC filings to searchable chunks

This folder turns the 25 downloaded 10-K filings (5 companies × fiscal years 2021–2025) into rows that the assistant can search and cite.

## The problem it solves

The assistant answers a question by **finding the passages of the filings that answer it** and citing them as "company, filing, section, printed page". So every passage it can find must be:

1. **small**, so a search result is one focused piece of text, not a 100-page filing;
2. **labelled** with its filing, section ("Item 7. …") and *printed* page number, so it can be cited;
3. **embedded**: turned into 1,536 numbers that capture its meaning, so we can search by meaning and not only by exact words.

The filings arrive as large HTML files (1.4–9.7 MB each) with none of that. This folder produces it.

It runs once, by hand, on a developer's machine. It isn't part of the deployed app, and its dependencies (`markdownify`, `tiktoken`) are in a separate `ingest` dependency group, so the server never installs them.

## Run it

From `backend/`:

```bash
uv run --group ingest python -m ingest.run              # all 25 filings (≈ $0.04, ≈ 1.5 min)
uv run --group ingest python -m ingest.run --only AAPL  # one company
uv run --group ingest python -m ingest.run --dry-run    # convert + chunk only: no OpenAI, no database
uv run --group ingest python -m ingest.run --preview    # also write each filing's chunks to ../data/preview/
uv run --group ingest pytest                            # unit tests (no network, no database)
```

Running it again is safe: each filing's stored data is **replaced**, never duplicated.

## The whole pipeline

```mermaid
flowchart TD
    M[manifest.json<br/>one entry per filing] --> H[the filing's .htm file]
    H --> X[remove the hidden XBRL header]
    X --> P[split into printed pages<br/><i>pages.py</i>]
    X --> T[find section starts<br/>from the table of contents<br/><i>sections.py</i>]
    P --> S[segments: one page × one section<br/><i>document.py</i>]
    T --> S
    S --> MD[clean Markdown per segment<br/><i>markdown.py</i>]
    MD --> C[chunks of ≤ 800 tokens<br/>with a header line<br/><i>chunks.py</i>]
    C --> E[embeddings from OpenAI<br/>100 chunks per request<br/><i>embed.py</i>]
    MD --> W
    E --> W[(one transaction per filing<br/>source_documents + document_chunks<br/><i>store.py</i>)]
```

`run.py` runs this for each filing in `manifest.json`, in order.

## Step by step

### 1. Read the list of filings: `manifest.py`

`data/download.py` wrote `data/downloads/manifest.json`, with one entry per filing: ticker, CIK, form, dates, the SEC's accession number (a unique ID per filing), the source URL and the local file path. `read_manifest()` turns it into `Filing` records.

### 2. Remove the hidden XBRL header: `markdown.py`

Each filing starts with a hidden block of machine-readable data (`<ix:header>…</ix:header>`). A reader never sees it, so we drop it before anything else.

### 3. Split into printed pages: `pages.py`

The HTML has no "page" element. A page ends where the filing has a page-break line (`<hr style="page-break-after: always">`), and the **printed page number** is the last text before that break ("23", "23." or "Apple Inc. | 2024 Form 10-K | 23").

- The printed number is what a reader sees and what we cite. Counting page breaks instead would be off, because the unnumbered cover pages would be counted too.
- The cover and other front matter have no number. A number is trusted only from the first page where the numbers start counting up by one, so a stray number on the cover can't fool it.

### 4. Find where each section starts: `sections.py`

Companies format their "Item 7" headings differently, but every table of contents **links** each Item to the spot where it starts (`<a href="#id">` → `<… id="id">`). So we read the table of contents' links instead of guessing headings.

- One quirk: an empty link target just before a page break means the Item starts at the top of the **next** page.
- Checked in step 12: 560 of 560 Items landed on the page the table of contents states.

### 5. Cut pages into segments: `document.py`

A **segment** is a piece of HTML with exactly **one page and one section**. A page where Item 7 starts halfway down becomes two segments: the end of Item 6, then the start of Item 7.

```mermaid
flowchart LR
    subgraph page23 [printed page 23]
        A[end of Item 6] --- B[start of Item 7]
    end
    A --> SA[segment: page 23, Item 6]
    B --> SB[segment: page 23, Item 7]
```

These pages are skipped:
- **unnumbered front matter** (the cover): it can't be cited by page;
- **the table of contents page**, even when it has a number: it's navigation, not content.

### 6. Convert each segment to clean Markdown: `markdown.py`

`markdownify` converts the HTML (paragraphs, tables, lists) to Markdown. Then we remove what would repeat in every chunk or means nothing outside the HTML:

| Removed | Why |
|---|---|
| Page footer ("Apple Inc. \| 2024 Form 10-K \| 23") | It's on every page; the page number is stored separately. |
| Running headers at the top of a page ("Table of Contents" links, "PART II", "Item 7") | Navigation repeated on hundreds of pages. |
| Internal links `[Note 5](#…)` → `Note 5` | The target only exists inside the HTML page. |
| Empty table cells and rows, `\| --- \|` separator rows | The filings use invisible spacer columns. |

The whole filing's Markdown is saved in `source_documents.content`, with a `<!-- page 23 -->` marker at each page start and a `## Item 7. …` heading at each section start. That way the stored text describes itself: you can read which page and section any line came from.

### 7. Cut into chunks: `chunks.py`

A **chunk** is the unit we search and cite: at most **800 tokens** (OpenAI's own default chunk size, and about one of our pages).

```mermaid
flowchart TD
    G[segments of one section] --> B[cut at blank lines into blocks:<br/>paragraphs and tables]
    B --> BIG{block too big<br/>for one chunk?}
    BIG -- table --> TR[split by rows,<br/>repeat the header rows in each piece]
    BIG -- text --> SE[split at sentence ends,<br/>then between words if needed]
    BIG -- no --> PK
    TR --> PK[pack blocks into the chunk<br/>while it stays ≤ 800 tokens]
    SE --> PK
    PK --> NEW[start the next chunk with:<br/>headings that ended the last one,<br/>or its last sentences, up to ~100 tokens]
    NEW --> PK
```

The rules, and why:
- **A chunk never crosses a section.** "Item 1A. Risk Factors" text never mixes with Item 2.
- **A chunk may cross a page.** That's what `page_start` and `page_end` record. If a chunk starts with overlap from page 22, `page_start` is 22, because that text really is on page 22.
- **Overlap** (up to ~100 tokens of the previous chunk's last sentences) keeps a sentence that depends on the one before it from being stranded. There's none after a table, because table rows aren't sentences.
- **A split table repeats its header rows** ("Years ended" / the dates) in every piece. A row like "Total net sales | 391,035 | 383,285" means nothing without them.
- **A heading at the end of a chunk moves to the next one**, where its content is, e.g. "CONSOLIDATED BALANCE SHEETS".
- **Every chunk starts with a header line**, e.g. `Apple Inc. (AAPL) · Form 10-K, fiscal year ended 2024-09-28 · Item 7. … · pages 23–24`. A passage like "Net sales increased 2%" doesn't say which company or year; the header does, for both search methods.
- **Tokens are counted with `tiktoken`**, OpenAI's tokenizer. The 800 limit covers the whole chunk, header and overlap included. Measured: OpenAI's own count matched ours exactly (1,783,399 tokens).
- Text before Item 1 (e.g. a forward-looking statements notice) is kept with `section = NULL`: 31 of 2,901 chunks.

### 8. Embed: `embed.py`

Each chunk's full text, header included, goes to OpenAI's `text-embedding-3-small`, which returns 1,536 numbers per chunk. Texts with similar meaning get similar numbers.

- It sends **100 chunks per request**, one request at a time: 45 requests for all 25 filings.
- Before using the answer, it checks one embedding per chunk, each exactly 1,536 numbers, matched to its chunk by OpenAI's `index` field.
- The OpenAI SDK retries temporary errors (rate limits, server errors) up to 5 times, waiting longer each time.

### 9. Save, in one transaction per filing: `store.py`

```mermaid
sequenceDiagram
    participant R as run.py
    participant O as OpenAI
    participant DB as Postgres
    R->>O: embed the filing's chunks (100 per request)
    O-->>R: embeddings
    R->>DB: BEGIN
    R->>DB: insert or update the source_documents row (matched by accession_number)
    R->>DB: delete that document's old chunks
    R->>DB: insert the new chunks
    R->>DB: COMMIT (or, on any error, ROLLBACK: the filing keeps its previous state)
```

- **Network first, database second:** no database transaction stays open while waiting for OpenAI.
- **All or nothing:** a filing's Markdown and its chunks always come from the same run.
- **Stop at the first error:** filings already finished stay saved, so you just run it again.
- Postgres fills `document_chunks.search_vector` (for keyword search) by itself, from `content`.

## What it produces (measured, 2026-11-30)

| | |
|---|---|
| `source_documents` | 25 rows, one per filing, with the whole filing as Markdown |
| `document_chunks` | 2,901 rows, 87–134 per filing, the largest exactly 800 tokens |
| Tokens embedded | 1,783,399 (≈ $0.036 per full run, at $0.02 per 1M tokens) |
| Database space | 64 MB for `document_chunks` and its indexes (23 MB of it is the vector search index) |

## Files

| File | Job |
|---|---|
| `manifest.py` | read `manifest.json` → `Filing` records |
| `pages.py` | split HTML into pages, read printed page numbers |
| `sections.py` | table-of-contents links → where each Item starts |
| `markdown.py` | HTML → clean Markdown (XBRL header, footers, navigation, empty cells) |
| `document.py` | pages + section starts → segments, and the filing's whole Markdown |
| `chunks.py` | segments → chunks with header, pages and token count |
| `embed.py` | chunk texts → checked OpenAI embeddings, in batches |
| `store.py` | one transaction per filing |
| `run.py` | ties it together; the command-line flags |

Tests are in `backend/tests/ingest/`, one file per module. They use small handmade HTML and Markdown, a word counter instead of `tiktoken`, and a fake OpenAI client, so they need no network and no database.

## Where the decisions come from

Each number and rule here was decided in a plan, with its reasons:

- [step 12: conversion experiment](../../docs/plans/step-12-conversion-test.md): why `markdownify`, how pages and sections are found ([findings](../../docs/data-notes.md))
- [step 13: ingestion plan](../../docs/plans/step-13-ingestion.md): chunk size, overlap, header, `tiktoken`, re-run = replace
- [step 15: chunking](../../docs/plans/step-15-chunking.md): page ranges, table headers, moving headings
- [step 16: embeddings](../../docs/plans/step-16-embeddings.md): transaction order, failure handling, retries
