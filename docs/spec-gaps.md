# Spec gaps

Questions the spec leaves open, with the reading we chose. Revisit any of them when the spec answers it.

## GAIA is a study benchmark, not product test data

The spec says test data comes from Dunder Mifflin. Chapter 2 of "Build an AI Agent (From Scratch)" measures models on GAIA. We read GAIA as a separate benchmark for the study: it lives in the `benchmarks` app, apart from agents, chats and runs.

- Benchmark tables are `BenchmarkRun` and `BenchmarkAttempt`, so they don't collide with the spec's Run and Step.
- GAIA asks that its data is not republished, so `make gaia-load` downloads it into the local database and nothing is committed.
- An attempt never sees a task's attached file. Those tasks count as unsolvable, as in the book.
