# Query and watchlist yield

December 8, 2026. Two public catalogue queries per method, up to 20 rows each, no country restriction, identical provider and limits. No candidate data sent. Requisition URLs were canonicalized; restricted sources were removed before the comparison.

| Measure | AI Engineer and Forward Deployed Engineer | LLM gateway and inference API |
|---|---:|---:|
| Rows retrieved | 40 | 40 |
| Distinct permitted posting URLs | 20 | 37 |
| Non-senior title and at least one local title/project signal | 20 | 6 |
| Explicit geographic access in the permitted set | 3 | 0 |

There were 57 distinct permitted URLs across both strategies, with zero shared URLs. This is URL-level novelty. Syndicated copies could still be the same employer requisition. Project queries expanded the employer research pool; the title queries provided more immediately relevant signals. Neither signal counts nor catalogue results establish professional fit. For manually labeled relevance on employer postings, see the [separate method comparison](method-benchmark.md).

A real Turing watchlist refresh found 31 new postings. An immediate second refresh returned 31 unchanged and zero new. This demonstrates repeat-poll deduplication. It does not estimate how many new roles appear per week. Channel smoke counts measure employer links, not job openings; directory yield cannot be compared directly with requisition-level precision.

Reproduce the query experiment with `uv run python tools/benchmark_discovery_queries.py /private/new-snapshot.json --collect`; omit `--collect` to replay the saved rows offline. Live rankings and openings change. No employer responses, applications or interviews were measured.
