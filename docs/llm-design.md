# How we talk to LLMs, and how the GAIA baseline works

This document explains the code from PR #5: how we call a model, how one call becomes a database record, and how the chapter 2 benchmark runs on top of that. It follows one question from the command line to the screen and stops at every design decision.

It's written for studying, so each section says what the code does, why it's built that way, and where it can break.

- [1. The big picture](#1-the-big-picture)
- [2. The vocabulary: provider-neutral types](#2-the-vocabulary-provider-neutral-types)
- [3. Providers: translating to and from one API](#3-providers-translating-to-and-from-one-api)
- [4. One LLM interaction, step by step](#4-one-llm-interaction-step-by-step)
- [5. Retries, failures and recording](#5-retries-failures-and-recording)
- [6. Conversations: why the API forgets](#6-conversations-why-the-api-forgets)
- [7. The benchmark design](#7-the-benchmark-design)
- [8. Concurrency](#8-concurrency)
- [9. The data model](#9-the-data-model)
- [10. Reading the debug pages](#10-reading-the-debug-pages)
- [11. Known limits and where it breaks](#11-known-limits-and-where-it-breaks)
- [12. Anthropic documentation](#12-anthropic-documentation)

---

## 1. The big picture

Three Django apps, stacked. Each may import only the ones below it, and an import-linter contract in `pyproject.toml` fails the build if one reaches up.

```mermaid
flowchart TD
    subgraph web["web: shows things"]
        views["views.py<br/>3 pages"]
        tree["json_tree.py<br/>foldable JSON"]
    end
    subgraph benchmarks["benchmarks: the GAIA experiment"]
        cmd["run_gaia / load_gaia<br/>CLI commands"]
        runner["runner.py<br/>concurrent loop"]
        gaia["gaia.py<br/>prompt, schema, grading"]
        reports["reports.py<br/>table 2.1"]
    end
    subgraph llm["llm: talks to providers, records every call"]
        client["client.py<br/>HTTP, retries, recording"]
        providers["providers/<br/>one adapter per provider"]
        types["types.py<br/>neutral vocabulary"]
        model[("LlmCall")]
    end
    anthropic(["api.anthropic.com"])
    hf(["Hugging Face<br/>datasets-server"])

    web --> benchmarks
    web --> llm
    benchmarks --> llm
    client --> providers
    client --> model
    client -- "POST /v1/messages" --> anthropic
    cmd -- "GET /rows" --> hf
```

The rule of thumb: **`llm` knows nothing about GAIA, and `benchmarks` knows nothing about Anthropic.** The benchmark speaks our neutral vocabulary, and only the Anthropic adapter knows Anthropic's field names.

---

## 2. The vocabulary: provider-neutral types

`llm/types.py` defines the shapes every caller uses. None of them carries a provider-specific field name.

```mermaid
classDiagram
    class ModelRef {
        provider: ProviderName
        name: str
        parse(value) ModelRef
    }
    class CompletionRequest {
        model: ModelRef
        system: str
        messages: tuple~Message~
        max_tokens: int
        output_schema: OutputSchema or None
    }
    class Message {
        role: user or assistant
        text: str
    }
    class OutputSchema {
        name: str
        schema: JsonObject
    }
    class Completion {
        text: str
        stop_reason: StopReason
        usage: Usage
    }
    class StopReason {
        <<enum>>
        COMPLETE
        MAX_TOKENS
        REFUSAL
        OTHER
    }
    class Usage {
        input_tokens: int
        output_tokens: int
    }
    CompletionRequest --> ModelRef
    CompletionRequest --> Message
    CompletionRequest --> OutputSchema
    Completion --> StopReason
    Completion --> Usage
```

Design choices:

- **`ModelRef` is `provider:model`.** The provider part routes the request to an adapter; the model part is what the provider sees. `anthropic:claude-haiku-5-5` sends `"model": "claude-haiku-5-5"`.
- **`system` is a separate field, not a message.** Anthropic takes it as a top-level field and OpenAI as a message with the `developer` role. Keeping it separate lets each adapter place it where its API wants it.
- **`OutputSchema` has a `name`.** Anthropic ignores it, but OpenAI's JSON-schema format requires one. The neutral type was designed against both APIs, so adding OpenAI needs no change here.
- **`StopReason` has only four values.** Callers need to know whether the model finished, ran out of room, refused, or stopped for some other reason. The adapter maps each provider's values into these four.
- **Everything is frozen dataclasses.** A request can't be changed after it's built, so what was recorded is what was sent.

---

## 3. Providers: translating to and from one API

A provider is anything that implements the `Provider` protocol in `llm/providers/base.py`:

```python
class Provider(Protocol):
    name: ProviderName
    path: str

    def auth_headers(self, api_key: str) -> dict[str, str]: ...
    def build_body(self, request: CompletionRequest) -> JsonObject: ...
    def parse_response(self, body: JsonObject) -> Completion: ...
```

All three methods are **pure**: no network, no database, no clock. They only translate. That makes them trivial to test (`llm/tests/test_providers.py` needs neither a server nor a database), and it means every provider shares the same transport, retries and recording.

```mermaid
flowchart LR
    req["CompletionRequest<br/>(neutral)"] -- "build_body()" --> body["Anthropic JSON body"]
    body -- "HTTP, by LlmClient" --> api(["Anthropic API"])
    api -- "HTTP, by LlmClient" --> resp["Anthropic JSON response"]
    resp -- "parse_response()" --> comp["Completion<br/>(neutral)"]
```

### The Anthropic adapter, field by field

`llm/providers/anthropic.py`:

| Neutral | Anthropic request | Notes |
|---|---|---|
| `model.name` | `"model"` | without the `anthropic:` prefix |
| `max_tokens` | `"max_tokens"` | required by Anthropic; a ceiling that includes thinking tokens |
| `messages` | `"messages": [{"role", "content"}]` | content sent as a plain string |
| `system` | `"system"` | left out when empty |
| `output_schema.schema` | `"output_config": {"format": {"type": "json_schema", "schema": …}}` | structured output; `name` is unused here |
| api key | header `x-api-key` | plus `anthropic-version: 2026-10-21` |

| Anthropic response | Neutral |
|---|---|
| `content[]` blocks with `type == "text"` | joined into `Completion.text`; `thinking` blocks are skipped |
| `stop_reason`: `end_turn`, `stop_sequence` | `StopReason.COMPLETE` |
| `stop_reason`: `max_tokens` | `StopReason.MAX_TOKENS` |
| `stop_reason`: `refusal` | `StopReason.REFUSAL` |
| any other `stop_reason` | `StopReason.OTHER` |
| `usage.input_tokens`, `usage.output_tokens` | `Usage` |

### What we leave to the API's defaults

What we don't send matters as much as what we do:

| Not sent | Default | Effect on the study |
|---|---|---|
| `thinking` | adaptive thinking is on for the 5.5 models | the response starts with a `thinking` block; its tokens are billed as output |
| `output_config.effort` | `medium` on Haiku 5.5 and Opus 5.5, `high` on Sonnet 5.5 | the three models don't run at equal effort |
| `temperature`, `top_p`, `top_k` | not accepted on API version `2026-10-21` | effort is the control instead |
| `stream` | off | the whole answer arrives at once, so the timeout is 600 s |
| `tools` | none | the point of chapter 2: a model with no tools |
| `cache_control` | no prompt caching | `cache_read_input_tokens` stays 0 |
| `fallbacks` | none, on purpose | a fallback would answer refused questions with a different model |

### Adding a provider

```mermaid
flowchart LR
    a["1. Add ProviderName.OPENAI"] --> b["2. Write providers/openai.py"]
    b --> c["3. Register it in PROVIDERS"]
    c --> d["4. Add LLM_PROVIDERS entry<br/>in settings, key from .env"]
    d --> e["5. Make a migration<br/>for the provider choices"]
```

`test_every_provider_name_has_an_adapter` fails if step 3 is skipped. The database also refuses rows with an unknown provider.

---

## 4. One LLM interaction, step by step

This is what happens for one GAIA question, from `make gaia-run` to a saved attempt.

```mermaid
sequenceDiagram
    autonumber
    participant CLI as run_gaia command
    participant R as runner._attempt
    participant S as provider semaphore
    participant C as LlmClient
    participant P as AnthropicProvider
    participant DB as Postgres
    participant API as api.anthropic.com

    CLI->>R: task, run
    R->>R: build CompletionRequest<br/>(system prompt, question, schema, max_tokens 16000)
    R->>S: acquire
    R->>C: complete(request)
    C->>P: build_body(request)
    P-->>C: JSON body
    C->>C: json.dumps once, keep the exact string
    C->>API: POST /v1/messages<br/>x-api-key, anthropic-version
    API-->>C: 200, response body
    C->>P: parse_response(body)
    P-->>C: Completion
    C->>DB: save LlmCall<br/>(exact request + response text, status, tokens, ms)
    C-->>R: RecordedCompletion(call_id, completion)
    R->>S: release
    R->>R: read_verdict(completion)<br/>is_correct(prediction, final_answer)
    R->>DB: save BenchmarkAttempt<br/>(outcome, prediction, linked to call_id)
```

Details worth noticing:

- **The body is serialized once** (step 6) and that exact string is both sent and saved. What the debug page shows is byte for byte what went over the wire.
- **The `LlmCall` is saved before the benchmark sees the result.** Even if the benchmark code crashes afterwards, the raw call is already recorded.
- **The API key is only in headers**, and headers are never saved. A test checks the key appears in no stored column.

### A real request and response

From run #1, with long strings shortened:

```json
{
  "model": "claude-haiku-5-5",
  "max_tokens": 16000,
  "messages": [{"role": "user", "content": "If Eliud Kipchoge could maintain…"}],
  "system": "You answer questions from a benchmark for general AI assistants…",
  "output_config": {"format": {"type": "json_schema", "schema": {
    "type": "object",
    "properties": {
      "is_solvable": {"type": "boolean"},
      "final_answer": {"type": "string"},
      "unsolvable_reason": {"type": "string"}
    },
    "required": ["is_solvable", "final_answer", "unsolvable_reason"],
    "additionalProperties": false
  }}}
}
```

```json
{
  "id": "msg_011Ci9tzLWqxkk6crnqZD3JP",
  "content": [
    {"type": "thinking", "thinking": "", "signature": "CAQSmhQK… (3460 chars)"},
    {"type": "text", "text": "{\"is_solvable\": true, \"final_answer\": \"17\", \"unsolvable_reason\": \"\"}"}
  ],
  "stop_reason": "end_turn",
  "stop_details": null,
  "usage": {
    "input_tokens": 627,
    "output_tokens": 964,
    "output_tokens_details": {"thinking_tokens": 930}
  }
}
```

Things to read in it:

- **Two content blocks.** The `thinking` block's text is empty because the API hides reasoning by default; `thinking.display: "summarized"` would return a summary. The `signature` is an encrypted record of the reasoning, which the API checks when thinking blocks are sent back in a multi-turn tool loop.
- **The answer is JSON inside a string.** Structured output guarantees the `text` block parses against the schema, but it's still text. `read_verdict()` parses it.
- **930 of 964 output tokens were thinking.** For this question, almost the whole cost was reasoning the user never sees.

---

## 5. Retries, failures and recording

`LlmClient.complete()` makes up to 3 HTTP attempts. **Every attempt is its own `LlmCall` row**, so a retried call leaves a visible trail.

```mermaid
stateDiagram-v2
    [*] --> Send
    Send --> Record: response or connection error
    Record --> Done: 2xx and parses
    Record --> Fail: 2xx but malformed body
    Record --> Fail: 400, 401, 403, 404…
    Record --> Wait: 429 or 5xx or connection error
    Wait --> Send: attempts left, sleep retry-after or 2s then 4s
    Wait --> Fail: third attempt failed
    Done --> [*]: RecordedCompletion
    Fail --> [*]: LlmCallFailedError(call_id)
```

| What happened | `LlmCall` columns | Retried? |
|---|---|---|
| 200, body parses | `status_code=200`, tokens set, `error=""` | no |
| 200, body doesn't parse | `status_code=200`, `error="Malformed response: …"` | no |
| 400, 401 and other client errors | `status_code`, `response_body`, `error="HTTP 4xx"` | no, retrying can't help |
| 429 rate limit | `error="HTTP 429"` | yes, honoring `retry-after` |
| 529 overloaded, 5xx | `error="HTTP 5xx"` | yes |
| connection or timeout error | `status_code=NULL`, `error="ConnectError: …"` | yes |

Postgres enforces the shape of every row:

- each row has a status code or an error, never neither;
- token counts exist only when there's no error;
- `attempt` starts at 1;
- the provider must be a known one.

**A refusal is not an HTTP error.** It arrives as a 200 with `stop_reason: "refusal"`, so the client records it as a success and the benchmark decides what it means.

---

## 6. Conversations: why the API forgets

The Messages API is stateless: each request stands alone. To hold a conversation, the caller resends the whole history every time. That's the book's section 2.2.4.

Our types are built for this. A `CompletionRequest` carries a tuple of `Message`s, and the adapter sends all of them. The benchmark only ever sends **one** user message, but a chat would grow the tuple turn by turn:

```mermaid
sequenceDiagram
    participant App as our code
    participant API as Messages API
    App->>API: system + [user: "My name is Pam."]
    API-->>App: assistant: "Nice to meet you, Pam."
    Note over App: append both messages
    App->>API: system + [user: "My name is Pam.",<br/>assistant: "Nice to meet you, Pam.",<br/>user: "What is my name?"]
    API-->>App: assistant: "Pam."
    Note over App,API: every turn resends everything:<br/>input tokens grow with the conversation
```

What this means for later chapters:

- **Input tokens grow every turn.** Long chats get slower and more expensive, and eventually hit the context window. CLAUDE.md leaves compaction out on purpose, so we'll feel this.
- **Text alone won't be enough for tools.** Chapter 3's tool loop needs assistant messages that keep their `tool_use` and `thinking` blocks unchanged, signatures included. Today `Message.text` is a plain string and `parse_response` drops thinking blocks. The neutral `Message` type will need content blocks when we get there. That's the first place this abstraction will be tested.

---

## 7. The benchmark design

### Goal

Reproduce the book's experiment with our own code: ask models GAIA level-1 questions **with no tools**, and measure:

- how many they answer correctly,
- how many they *think* they can answer ("judged solvable"),
- how many they refuse.

### Getting the questions

```mermaid
flowchart LR
    hf(["HF datasets-server<br/>/rows?config=2023_level1&split=validation"]) -- "pages of 100,<br/>Authorization: Bearer HF_TOKEN" --> src["gaia_source.fetch_validation_rows"]
    src -- "GaiaRow dataclasses" --> load["load_gaia command"]
    load -- "update_or_create by task_id" --> db[("GaiaTask<br/>53 level-1 rows")]
```

- GAIA is gated: the token needs the dataset's terms accepted on Hugging Face.
- The datasets-server API returns JSON, so we don't need a parquet library.
- GAIA asks not to republish its data, so it only goes into the local database. Nothing is committed.
- Loading again is safe: rows are matched by `task_id` and updated.

### The prompt and the schema

`benchmarks/gaia.py` holds both. The system prompt is our own wording of the idea in GAIA's standard prompt:

1. You have no tools.
2. First decide whether you can answer reliably.
3. Format the answer for exact match: digits without separators, as few words as possible, comma-separated lists.

The schema forces three fields. Making all three required (with empty strings allowed) keeps the JSON shape identical for both kinds of answer:

```json
{"is_solvable": true,  "final_answer": "17", "unsolvable_reason": ""}
{"is_solvable": false, "final_answer": "",   "unsolvable_reason": "needs the Wikipedia page"}
```

The run stores the exact system prompt it used, so changing the prompt later doesn't rewrite history.

### From response to outcome

`read_verdict()` turns a `Completion` into one of four verdict types, and the runner turns each verdict into an outcome:

```mermaid
flowchart TD
    start(["Completion"]) --> refusal{"stop_reason<br/>= REFUSAL?"}
    refusal -- yes --> R["Refused"] --> oR["outcome: refused"]
    refusal -- no --> complete{"stop_reason<br/>= COMPLETE?"}
    complete -- "no: max_tokens or other" --> U1["Unusable"] --> oF["outcome: failed"]
    complete -- yes --> parse{"text parses<br/>against schema?"}
    parse -- no --> U2["Unusable"] --> oF
    parse -- yes --> solvable{"is_solvable?"}
    solvable -- false --> S["Unsolvable(reason)"] --> oU["outcome: unsolvable"]
    solvable -- true --> A["Answered(prediction)"] --> grade{"is_correct?"}
    grade -- yes --> oC["outcome: answered<br/>is_correct = true"]
    grade -- no --> oW["outcome: answered<br/>is_correct = false"]
    http(["LlmCallFailedError"]) --> oF
```

- **The verdict is a union type** (`Answered | Unsolvable | Refused | Unusable`). The runner matches on it with `assert_never`, so if someone adds a fifth kind, mypy fails until it's handled.
- **Grading is exact match after trimming and ignoring case**, as GAIA does. `"17"` matches `" 17 "`, but `"17 hours"` doesn't, and neither does `"1,000"` against `"1000"`.
- **Postgres enforces the outcome rules**:
  - an attempt can be correct only if the model answered;
  - it has a prediction only if the model answered;
  - each run has one attempt per task.

### Reading the results

`reports.summarize()` computes our version of the book's table 2.1 in one grouped query:

| Column | Meaning |
|---|---|
| Accuracy | correct ÷ total |
| Judged solvable | the model chose to answer (`is_solvable: true`) |
| Unsolvable | the model said it needs something it doesn't have |
| Refused | `stop_reason: refusal` |
| Failed | HTTP failure, `max_tokens`, or an answer outside the schema |
| Tokens, time | summed over each attempt's final call |

The interesting gap is between **judged solvable** and **correct**: a model that answers often but wrongly is overconfident. One that says "unsolvable" when it needs the web is well calibrated, which is the book's main point.

---

## 8. Concurrency

The book's section 2.2.6 runs requests at the same time with `asyncio` and caps them with a semaphore. Ours works the same way, with one semaphore **per provider**:

```mermaid
flowchart TD
    cmd["run_gaia<br/>--model haiku --model sonnet --model opus<br/>--concurrency 5"] --> rb["run_benchmark"]
    rb --> sem{{"anthropic semaphore: 5 slots"}}
    rb --> m1["haiku run: 20 attempts"]
    rb --> m2["sonnet run: 20 attempts"]
    rb --> m3["opus run: 20 attempts"]
    m1 --> sem
    m2 --> sem
    m3 --> sem
    sem --> api(["at most 5 requests<br/>in flight to Anthropic"])
```

- **All models and all questions start at once** (`asyncio.gather`). The semaphore keeps at most 5 HTTP calls in flight per provider.
- **Models from the same provider share one semaphore.** Rate limits are set by the provider for your organization, so one cap per provider is the simple, conservative choice; see [Rate limits](https://platform.claude.com/docs/en/api/rate-limits) for how Anthropic counts them. A future OpenAI model would get its own semaphore and run alongside.
- **One HTTP client is shared**, so connections are reused.
- **The ORM is async** (`acreate`, `asave`), so database writes don't block the event loop.

---

## 9. The data model

```mermaid
erDiagram
    GaiaTask ||--o{ BenchmarkAttempt : "asked in"
    BenchmarkRun ||--o{ BenchmarkAttempt : "contains"
    LlmCall ||--o| BenchmarkAttempt : "final call of"

    GaiaTask {
        string task_id UK
        int level "1 to 3"
        text question
        text final_answer
        string file_name "attachment, never sent"
        json annotator_metadata
    }
    BenchmarkRun {
        string provider
        string model
        text system_prompt "exact prompt used"
        datetime created_at
    }
    BenchmarkAttempt {
        string outcome "answered, unsolvable, refused, failed"
        text prediction "only when answered"
        text reason
        bool is_correct "only true when answered"
    }
    LlmCall {
        string provider
        string model
        int attempt "1, 2, 3"
        text request_body "exact bytes sent"
        int status_code "null if no response"
        text response_body "exact bytes received"
        text error
        int input_tokens "only on success"
        int output_tokens "only on success"
        int duration_ms
    }
```

- **`LlmCall` belongs to `llm`; the benchmark tables belong to `benchmarks`.** The link points upward through `BenchmarkAttempt.llm_call`, declared with `related_name="+"`, so `LlmCall` gets no attribute that reaches into benchmarks.
- **The bodies are text, not `jsonb`.** Postgres `jsonb` reorders object keys, so a JSON column wouldn't hold what was really sent.
- **Deleting is guarded**: `PROTECT` on the call and the task means you can't delete raw records that an attempt still points to.

---

## 10. Reading the debug pages

| Page | Use it to |
|---|---|
| `/benchmarks/` | compare runs: accuracy bar, judged solvable, refusals, failures, tokens |
| `/benchmarks/<id>/` | one row per question with predicted and expected answers; open a row to see its call |
| `/llm-calls/` | every HTTP attempt, newest first, including failed attempts and retries |

In each call, the request and response sit side by side as a JSON tree:

- every object and array folds;
- deep structure, like the output schema, starts folded;
- long opaque strings, like the thinking signature, start folded and show their length;
- the structured answer inside the `text` field is expanded and marked "JSON in a string";
- "Copy raw" copies the exact body, ready to paste into `curl` or a bug report.

---

## 11. Known limits and where it breaks

Known gaps, kept on purpose or still open:

| Limit | Why it matters | Where it's decided |
|---|---|---|
| Effort differs per model by default | the comparison isn't at equal effort | not sending `output_config.effort` |
| Earlier retry attempts aren't linked to the `BenchmarkAttempt` | the run page shows only the final call; retries appear on `/llm-calls/` | the link stores only the final call's id |
| Retries happen while holding a semaphore slot | a slow backoff blocks one of the 5 slots | `async with semaphore` wraps `client.complete()` |
| Exact-match grading is strict | `"1,000"` vs `"1000"` counts as wrong even if the model knew | `is_correct()`, same as GAIA |
| Attachments are never sent | tasks with a file can't be solved | chapter 2 is tools-free on purpose |
| `Message` is text only | tool calls and thinking blocks can't be sent back yet | `llm/types.py`; chapter 3 will change it |
| No streaming, no caching | long timeouts, no cost savings on repeated prompts | CLAUDE.md: left out on purpose for v0 |
| `max_tokens` includes thinking | a model that thinks a lot can be cut off and count as failed | 16000 in `benchmarks/gaia.py` |

When one of these causes a real problem, it goes in `docs/pain-log.md` as CLAUDE.md asks: what broke, what we did, and the standard technique for it.

---

## 12. Anthropic documentation

The official pages behind each part of this design:

| Topic | Page |
|---|---|
| The endpoint we call | [Create a Message](https://platform.claude.com/docs/en/api/messages/create) |
| The `anthropic-version` header | [API versions](https://platform.claude.com/docs/en/api/versioning) |
| `output_config.format` | [Structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs) |
| The `thinking` block and its signature | [Thinking](https://platform.claude.com/docs/en/build-with-claude/thinking) |
| Thinking cost and steering | [Steering thinking](https://platform.claude.com/docs/en/build-with-claude/thinking-steering-and-cost) |
| Empty thinking, `max_tokens` stops | [Troubleshooting thinking](https://platform.claude.com/docs/en/build-with-claude/thinking-troubleshooting) |
| `output_config.effort` | [Effort](https://platform.claude.com/docs/en/build-with-claude/effort) |
| `stop_reason` values | [Stop reasons and fallback](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons) |
| `refusal` and `stop_details` | [Refusals and fallback](https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback) |
| HTTP errors, 429, 529 | [Claude API errors](https://platform.claude.com/docs/en/api/errors) |
| Why we cap concurrency | [Rate limits](https://platform.claude.com/docs/en/api/rate-limits) |
| What we chose not to use yet | [Streaming](https://platform.claude.com/docs/en/build-with-claude/streaming) |
| Model IDs, context windows, prices | [Models overview](https://platform.claude.com/docs/en/models/overview) |
| Keys and workspaces | [Developer API keys](https://platform.claude.com/docs/en/manage-claude/api-keys) |
