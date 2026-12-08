# Contributing

Use Python 3.11+, uv and fictional fixtures. Start with `uv sync --locked`; run Ruff
and pytest as documented in README. Keep changes within one domain where possible.
Do not add model API calls, credentials, submissions or external messaging implicitly.

New providers must implement JobProvider, use the safe fetch boundary or document an
equivalent reviewed policy, have permission to access their source, and include mocked
normalization/security tests. Never add scraping as a fallback around denied access.

New profile fields require schema/version consideration and approval invalidation tests.
Database changes need a migration and old-schema persistence tests. Document rendering
changes need extraction/page checks and human visual review. Keep skills short and link
complex instructions through references. Do not put private artifacts into PRs.
