# agents-study-poc

A study project, not a product. We build a small platform to configure AI agents, give them tools and watch them work in chats. The goal is to understand how AI-backed software works and where it breaks. The software is how we get there.

This is one of two codebases built from the same functional spec. Another team builds the other one, a Rails web app with a Python execution layer. The two teams share only the spec and the test data. Don't copy architecture or code from the other codebase.

## Domain

- **Tool type**: a fixed, predefined set: PostgreSQL, Web Search, File System, and Chat History (optional). Users can't define new tool types (Parked).
- **Tool instance**: a name, a description and the settings its type needs, for example "DB Sales" with a connection URL. The model reads the name and the description, so the description works like part of the prompt.
- **Agent**: a name, a system prompt, a model (OpenAI or Anthropic) and a set of tool instances. No per-agent model parameters (Parked).
- **Agent version**: every save creates one, including adding or removing a tool. Versions are read-only and kept for auditing only. Nobody edits or runs an old version.
- **Chat**: has one agent, chosen when the chat starts. Switching agents inside a chat is Parked.
- **Run**: one per user message. It records the agent version it used. The version is fixed when the run starts, so editing the agent during a run doesn't change it.
- **Step**: one LLM call or one tool call inside a run. The inspector shows each step.
- **Inspector**: a right-hand panel. It shows a tool call's parameters and output, the exact input sent to the LLM, and the agent version the run used.

## Rules

- Soft delete for agents and tool instances. A real delete is done from the console only.
- A chat whose agent was deleted stays readable but can't start new runs.
- You can't edit or delete a tool instance while it's attached to an agent. Detach it from every agent first.
- PostgreSQL tool: the agent can do whatever its credentials allow. The app adds no permission layer of its own.
- File System tool: runs in the user's browser through the File System Access API (Chrome and Edge only). The run pauses, saves its state, waits for the browser tab to send the result, then continues. Build it after PostgreSQL and Web Search.
- No streaming in v0. An answer appears when its run ends.
- No users for now: no user table, no login. Everything belongs to the one person using the app.
- Test data comes from Dunder Mifflin, a fictional paper company. The shared sales database has one row with a planted prompt injection.

## Things we leave out on purpose

We skip some things deliberately so we can feel the problem each one solves. Don't add any of these without asking, even when they seem like the obvious fix:

- LLM SDKs. Call the OpenAI and Anthropic HTTP APIs directly.
- Agent frameworks. Write the agent loop by hand.
- Context compaction, truncation and summarization.
- Streaming and background-job infrastructure, unless we decide otherwise.
- Putting the table schema in the PostgreSQL tool's description.
- Evals, prompt-injection defenses and structured tracing.

When one of these causes a real problem, add an entry to `docs/pain-log.md`: what broke, what we did, and the standard technique for it. Then ask before fixing it.

## Never leave these out

These fail silently or cost real money:

- Credentials never reach the model, the inspector, the logs or the audit records. The model sees a tool's name and description, never its connection URL.
- Tools only point at disposable databases and folders.
- Every LLM request and response is recorded raw, from the first version.
- API keys have spending caps. Keys come from the environment and are never committed.

## Organic architecture

We follow organic architecture. Agents copy whatever patterns they find, so the codebase has to stay clean and its guardrails have to shape how new code grows.

- Controls, strongest first:
  1. Types, API design, database constraints, lint rules and tests.
  2. Runtime verification: the app actually runs and is checked.
  3. Prose: this file, skills and comments.
- Prefer the highest layer that can express a rule. A rule enforced by code beats a rule written down.
- When the user corrects an agent's mistake, propose a deterministic check that catches it: a lint rule, an import-linter contract, a type, a constraint or a test. Better still, change the design so the mistake can't be made. Add a line here only when no check can express it.
- Design invalid states away. Use types and Postgres constraints so bad data can't be stored, rather than validating it after the fact.
- Keep boundaries between modules explicit and checked. Don't reach across them.
- No comments or docstrings. Code should explain itself through names and structure. `make comments` enforces this with uncomment. The user authorizes exceptions in `.uncomment.toml`. Don't add entries there yourself; ask.
- Don't add an escape hatch to make a check pass: no `# type: ignore`, `# noqa`, `~keep` or loosened rule without asking. Fix the root cause.
- Don't copy a pattern you find in the code if it looks wrong. Point it out instead, because whatever is copied spreads.

## Working style

- The user is studying. Explain why you made a choice, especially when it touches something listed under "Things we leave out on purpose".
- If a requirement is ambiguous, say so and suggest a reading. Don't guess silently. Gaps in the spec are worth writing down.
- Prefer the smallest design that works.

## Commands

Tool versions come from `mise.toml` (uv, gitleaks). Python packages come from uv.

- `make setup`: turn on the git hooks, install dependencies, start Postgres in Docker (port 5434), run migrations.
- `make server`: dev server on http://localhost:8000.
- `make check`: every check (ruff, djLint, uncomment, django-upgrade, mypy, import-linter, ast-grep, migration drift, django-migration-linter, pytest with zeal N+1 detection, gitleaks). Run it before saying a change is done; CI runs the same command.
- `make fmt`: format Python and templates, auto-fix lint errors and outdated Django idioms.
- `make migrations`: generate migrations without Django's header comment, then lint them for safety.
- Single test: `uv run --env-file .env.example pytest web/tests/test_home.py`.

Custom ast-grep rules live in `lint/ast-grep/`; import-linter contracts live in `pyproject.toml`. The pre-commit hook in `.githooks/` runs the comment check and ruff on staged files. Never skip it with `--no-verify`.
