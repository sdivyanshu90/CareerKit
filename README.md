# CareerKit for Codex

A local-first, evidence-grounded job-search assistant for people who use Codex.
**Independent community project; not an official OpenAI product.**

Import a resume, approve your facts, evaluate a posting, review a tailored application,
export readable PDFs, and track the opportunity—all from your existing Codex session
or a Python CLI. No separate OpenAI API key, Anthropic account, hosted backend, or
LaTeX installation. CareerKit never sends messages. Interactive submissions require
a separate decision for each form. [Quiet targets](docs/quiet-campaigns.md) support
limited unattended submissions under a candidate-installed permit. Only employer
confirmation evidence supplied by the candidate earns application credit.

## Live-job benchmark

The [November 28 benchmark](docs/live-validation-current.md) replays a real candidate profile against 26 live engineering requisitions. It measures parsing, ranking, draft grounding, PDF text and restart behavior. The [original 25-posting run](docs/live-job-benchmark.md) and [failure register](docs/failure-register.md) preserve the earlier failures and reproduction steps. Application delivery has its own private evidence ledger.

## Audit and improvement plan

The [comprehensive audit](docs/comprehensive-audit-and-plan.md) covers current defects,
market research, architecture changes and measurable release gates. Its
[gap register](docs/audit-gap-register.csv) and fictional reproductions preserve the
work needed to improve application quality. Proposed features are not shipped fixes.

## Install

Prerequisites: Python 3.11+, [uv](https://docs.astral.sh/uv/getting-started/installation/),
and an existing Codex CLI/IDE setup for conversational workflows. The CLI itself does
not require Codex. Install uv using its platform instructions, then:

```bash
git clone https://github.com/sdivyanshu90/CareerKit.git
cd CareerKit
uv sync --locked
uv run career init
uv run career doctor
```

`uv sync --locked` was exercised on Linux/Python 3.12; this is not a claim of a tested
one-command installer on every OS. Optional standalone CLI: `uv tool install .` from
the checkout gives `career` on your uv tool PATH. Keep the checkout for native skills.

Private data defaults to your OS application-data directory (Linux typically
`~/.local/share/careerkit`, macOS `~/Library/Application Support/careerkit`, Windows
under your local app-data directory). `career init` prints the exact path. Set
`CAREERKIT_HOME` to choose another private location **outside this source checkout**.
A sandboxed Codex session may need permission to write that location. Never put real
resumes in the repository to bypass a permission prompt.

## First application: fictional demonstration

The fixtures below are invented. Run commands from this checkout. For a demo isolated
from your personal profile, optionally set `CAREERKIT_HOME` to a new temporary folder.
PowerShell uses `$env:CAREERKIT_HOME = '...'`; POSIX shells use `export CAREERKIT_HOME=...`.

```bash
uv run career profile import tests/fixtures/resume.md
uv run career profile show
# Inspect the extracted facts, then explicitly confirm them:
uv run career profile approve --all
uv run career jobs import tests/fixtures/job.md
```

Copy the returned job ID and replace `JOB_ID` below:

```bash
uv run career jobs rank JOB_ID
uv run career applications status JOB_ID shortlisted
uv run career applications draft JOB_ID
uv run career applications review JOB_ID
uv run career applications show JOB_ID
# Review the full documents, gaps, grammar and presentation before approving:
uv run career applications approve JOB_ID
uv run career applications export JOB_ID --max-pages 3
# Do not mark applied without employer confirmation; see receipt examples below.
uv run career applications list --status ready
uv run career applications history JOB_ID
uv run career report
uv run career interview JOB_ID
```

Open `resume.pdf` and `cover_letter.pdf` in the directory printed by `applications export`. Open the HTML path printed by `career report`. The report is searchable and read-only;
regenerate it after updates. There is no server. The export directory contains a resume
and cover letter in both Markdown and PDF, plus evidence, review and validation JSON.
`--max-pages` is a ceiling for **each** document, not an instruction to truncate.

The default scorer exposes missing evidence and preferences. A richer fictional profile is available through `career profile load tests/fixtures/profile.json`. Inspect it and approve its facts before ranking.

## Use it inside Codex

Launch `codex` from the checkout, or open the repository in the IDE extension. Codex
loads the concise `AGENTS.md` and discovers six `.agents/skills/*/SKILL.md` workflows.
Type `$` or use Codex's `/skills` selector; restart if newly added skills are missing.
At the conversation prompt:

```text
$career-setup Import my resume and help me verify the extracted information.
$career-discover Find software engineering roles on this employer's Greenhouse board.
$career-rank Explain why this opportunity fits and where evidence is missing.
$career-apply Prepare and independently review an application for JOB_ID.
$career-apply Apply to 100 fresh software engineering jobs worldwide.
$career-track Record my interview stage and follow-up date.
$career-interview Practice a behavioral interview using my actual experience.
```

Natural-language requests can also select the workflows. These are native skill
mentions, not invented slash commands. See [Codex setup and verification](docs/codex.md).
Skill discovery and invocation follow [official Codex skills documentation](https://learn.chatgpt.com/docs/build-skills).

## Work toward an application target

For a numeric target, ask Codex to `$career-apply Apply to 100 fresh software engineering jobs worldwide`
or run the quiet command directly. Substitute any positive target.

```bash
uv run --extra browser career batch apply --quiet --count 100 --query "software engineer"
```

Quiet mode searches live sources, scores matches, selects approved facts for each
job and saves reviewed drafts. **By default it stops before export and upload.**
Only a [prior, scoped submission permit](docs/quiet-campaigns.md) enables the
restricted browser flow. Unsupported forms are skipped. The command asks no
questions. When the last distinct board receipt is recorded, it prints
`100/100 of applications confirmed` once. A silent exit can mean the run exhausted
its sources or is awaiting evidence. Check with `uv run career batch status`.

### Interactive review

For individual decisions, omit `--quiet`. The first command searches worldwide, prepares the first eligible
application and runs its deterministic review. Save the printed run ID.

```bash
uv run career batch apply --count 100 --query "software engineer" --query "AI engineer"
uv run career batch status RUN_ID
uv run career applications show JOB_ID
```

Review the exact documents and findings with an independent reviewer. After
you approve the displayed version, `uv run career applications approve JOB_ID --version N`
records that decision. Run `uv run career batch next RUN_ID` to export the approved
package and continue to the employer form. The same command can turn an existing
`batch search` shortlist into a campaign.

The [campaign walkthrough](docs/operating-rules.md) covers browser setup,
form capture, suggested answers, the per-job submission decision and recording
your employer confirmation. Each interactive attempt requires your authorization for
the reviewed package and form, then a separate confirmation after filling.
If a portal blocks progress, use `uv run career batch next RUN_ID --park JOB_ID`.
For more candidates, pool a fresh search with
`uv run career batch next RUN_ID --add-run SECOND_SEARCH_ID`.

The target counts unique jobs backed by candidate-supplied employer receipts
from a portal or applicant tracking system (ATS). A shortlist, draft, click,
browser acknowledgement or self-reported status adds zero to that count.
Available matches and employer form support can limit progress.
See [how other application tools handle submission and recovery](docs/submission-research.md)
for the design tradeoffs.

## Import, correct and approve

PDF, DOCX, Markdown and TXT are supported. Scanned PDFs need OCR elsewhere or manual
paste; encrypted/corrupt files produce a fallback message. Extraction is conservative:
facts remain provisional. Indented bullet continuations are joined, common section variants are recognized, and employer/project context and safe PDF link targets are retained. Codex helps
organize chronology, source references, tags and missing details with you.

```bash
uv run career profile import /private/path/resume.pdf
uv run career profile export /private/path/profile-edit.json
# Edit the JSON with your editor or Codex; keep IDs stable when correcting a fact.
uv run career profile load /private/path/profile-edit.json
uv run career profile show
uv run career profile approve FACT_ID ANOTHER_FACT_ID
uv run career profile revoke FACT_ID
```

For pasted input, `career profile paste` reads stdin; finish with EOF (Ctrl-D on POSIX,
Ctrl-Z then Enter on Windows). Conversational onboarding uses `$career-setup` to create
the same schema. `source` records provenance separately from `approved`. Changed facts
lose approval. Every profile revision is retained locally. `--yes` on approval commands
is an explicit attestation only after the exact content has been reviewed, never a
shortcut for an agent to invent consent.

## Discover and evaluate

```bash
uv run career jobs import https://job-boards.greenhouse.io/BOARD/jobs/NUMBER
uv run career jobs search --board greenhouse --role engineer
uv run career jobs search --board BOARD --location Berlin --remote remote
uv run career jobs paste "Software Engineer" --company "Example employer"
uv run career jobs show JOB_ID
uv run career jobs history JOB_ID
uv run career jobs rank JOB_ID
```

Search a named Greenhouse, Lever, EU-hosted Lever, or Ashby board, or query the public freehire catalogue. Additional filters: `--seniority`, `--salary-min` and `--currency` (annual salary,
known comparable data only). Public listings often omit structured salary/seniority;
unknown values are excluded when that filter is active. Generic public HTTPS URLs are
supported only when safely fetchable and robots-permitted; otherwise paste text you
are entitled to use. No LinkedIn fetching, authentication bypass or anti-bot evasion.

Reimporting changed content at the same posting URL refreshes the current record and
preserves previous revisions. Inspect `career jobs history JOB_ID`; refreshes can replace
manual field corrections. Existing packages keep their original posting and require a
new draft/review/approval after a change. Unchanged imports still deduplicate. Database
schema v4 migrates existing jobs and adds the submission-receipt ledger automatically;
retain a private backup before upgrading.

Review extracted requirements before ranking. Plain-text postings recognize labels
like `Required: Python, SQL`, `Preferred: Go`, `Responsibilities: Python APIs`,
`Arrangement: remote`, `Seniority: mid` and `Salary: EUR 60000-85000/year`. For corrections,
redirect `career jobs show JOB_ID` to a private JSON file, edit it, then run
`career jobs update JOB_ID /private/path/job.json`. Preserve its ID. Duplicate imports
return the existing opportunity; updates preserve historical evaluation/draft snapshots.

The default weights are required skills 35, preferred skills 10, experience 15,
seniority preference 10, location/arrangement 10, compensation 10, career direction 10.
An unknown dimension earns zero; partial lexical matches receive no credit. Hard
conflicts force zero. Scores include evidence IDs, gaps, uncertainties and the complete
inputs. No-conflict does **not** establish eligibility. Override all seven weights via
`career jobs rank --weights /private/path/weights.json`; see [architecture](docs/architecture.md).

## Tailor and revise truthfully

The MVP selects and orders approved facts, with requirement-aware emphasis in the
letter. It does not accept arbitrary model-generated prose as automatically grounded.
Use `applications draft JOB_ID --facts id1,id2,id3` to select/reorder evidence. To improve
wording, revise a profile fact, have the candidate confirm it, and create a new draft.
Each draft is an immutable version with its own review and approval. Context facts must also be approved. Changed posting details invalidate approval for export. Successful exports are published atomically under `v<N>/export-<id>/`.

Codex's apply skill performs an editorial review in a separate native reviewer context
when available, or a clearly separate review pass otherwise. The deterministic audit
checks claim identity; it cannot prove semantic accuracy, grammar or aesthetics.
Approval is required again for every new version. Revoked/changed selected facts block
export. Share only the resume and letter with employers. The evidence JSON includes the private profile snapshot. A4 and Letter are configurable in the profile; use `--font /path/font.ttf` for
characters absent from the bundled Latin font. Complex script shaping and RTL layout
remain limited; always visually inspect the PDF.

## Track, back up and delete

Statuses: discovered, shortlisted, drafting, ready, applied, interviewing, offer,
rejected, withdrawn, archived. Explicit transitions are unrestricted so users can
correct records; every change is logged. Marking applied records the first applied date.
Portal automation never selects that transition: record candidate-supplied employer
confirmation evidence first, and treat `acknowledgement_observed` as an attempt outcome
rather than proof of delivery.

```bash
uv run career applications status JOB_ID interviewing --interview-stage technical \
  --follow-up 2030-01-15 --note "Discuss system design" --outcome "Awaiting decision"
uv run career applications export-data /private/path/tracking.json
uv run career backup /private/path/careerkit-backup.sqlite3
# Restore only into a fresh CAREERKIT_HOME:
uv run career restore /private/path/careerkit-backup.sqlite3
# Irreversible deletion of managed local data; external copies remain:
uv run career delete --confirm DELETE
```

A status is testimony until evidence exists. Record what the employer actually sent:

```bash
uv run career applications receipt add JOB_ID --kind confirmation_url \
  --value "https://employer.example/confirm/..." --channel ats
uv run career applications receipt add JOB_ID --kind screenshot \
  --file /private/path/confirmation.png --channel portal
uv run career applications receipt add JOB_ID --kind portal_transcript \
  --file /private/path/confirmation.txt --channel portal \
  --value "Your submission has been received."
uv run career applications receipt list JOB_ID
uv run career applications list --evidence receipt
```

Receipts accept a confirmation URL, confirmation email text, application ID, screenshot or portal transcript.
For a transcript, copy an exact acknowledgement from the employer’s saved UTF-8 response.
CareerKit stores the excerpt and a digest of the entire original file.
The receipt command validates URL shape and hashes file contents locally; it never
fetches the URL, reads employer mail, submits anything, or treats a receipt as
independent verification. Automated submission is a separate approval-bound workflow,
and its acknowledgement outcome does not create a receipt automatically.
The same evidence cannot be recorded twice for one job. Recording the first receipt moves
a discovered/shortlisted/drafting/ready job to applied, and reports distinguish
receipt-backed from self-reported applications. Screenshot bytes stay outside the
database; only the label and SHA-256 digest are stored. Keep original receipts private.

### Discovery sources

CareerKit reads Greenhouse, Lever and Ashby boards and the
freehire catalogue (`jobs search --provider freehire --query "python" --countries IN
--seniority junior,middle`). The freehire provider honours the service's agent
contract — canonical filter values from `/jobs/facets`, a hard failure on ignored
parameters, and its rate budget — and never touches account features.
A FreeHire result includes the posting in `source_url` and the supplied application
route in `apply_url` when available. Public results often point to a FreeHire
listing and a separate FreeHire redirect. Check the destination and employer before
sharing any materials. [FreeHire public API](https://freehire.me/docs/api)

### Fresh searches and interrupted runs

Run a new public search for each new batch. The country code below is an example. Multiple search terms share one run ID. The output identifies selected roles and explains exclusions. It may return fewer strong matches than requested.

```bash
uv run career batch search --provider ashby --board EMPLOYER_BOARD --role engineer
uv run career batch search --provider lever-eu --board EMPLOYER_BOARD --role engineer
uv run career batch search --query "AI engineer" --query "backend engineer" --country in --seniority junior --count 30
uv run career batch resume RUN_ID --park JOB_ID
uv run career jobs rank --summary --top 10
uv run career batch uncertain RUN_ID --offset 5 --limit 5
```

Each public source and processed role has a private checkpoint. Resume uses the named run. To extend discovery with new terms or boards, start another search. Prior applications in the store are excluded. Use `--history-root /private/previous-applications` to include earlier application runs stored elsewhere. Inspect one selected match with `career jobs rank JOB_ID` and use `$career-apply` for that job. Compact output leaves the complete assessment on disk.

### Browser, portal and email verification

```bash
uv sync --locked --extra browser
uv run --extra browser playwright install chromium
uv run --extra browser career browser inspect JOB_ID
uv run career browser otp-status JOB_ID
```

Chromium inspects form fields without giving a posting access to candidate files. Interactive forms open in the candidate's browser through the handoff command. CareerKit records one verification request and one use for a job across process restarts. An expired code or uncertain outcome parks the application. Codes stay with the candidate and employer.

For one separately authorized automated attempt, `career browser submission` provides capture, plan, submit, status and cancel commands. It requires the exact approved export and form/plan/review hashes, followed by a distinct confirmation after the populated redacted review. It uses a dedicated browser profile with an incognito form context and never marks applied automatically. See the [browser and portal runbook](docs/browser.md) for commands, mapping rules and limitations.

For older live batches with per-role evidence, run `uv run career applications progress /private/batch-directory`. It checks confirmation transcript hashes and delivery records, reports disagreements with cached counts and prints no candidate contact details.

Scores are reproducible and saved as digest-bound contracts:

```bash
uv run career applications assessment save JOB_ID
uv run career applications assessment verify JOB_ID
```

Every assessment records assessment completeness (what was actually comparable),
evidence points versus preference points, and SHA-256 digests of the exact profile,
posting and weights. `verify` replays the contract and returns an explicit state —
verified, profile changed, posting changed, contract tampered — never an implied
equivalence. It is a recorded deterministic score, not a hiring-probability claim.

Keep the backup database together with its adjacent `.artifacts` directory. The archive includes managed application files and interview preparation. External screenshot receipts still require keeping the original file.
Backups/exports are unencrypted. Read the
[security and privacy model](SECURITY.md), including Codex processing and deletion limits.

## Development and current boundaries

```bash
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
```

Automated tests mock external services and use fictional data. See
[validation results](docs/validation.md) for exact checks, live smoke tests and manual
limitations. CI tests Python 3.11–3.13 on Linux and 3.12 on macOS/Windows.

v0.1 is a working MVP, not a claim of universal production hardening. Current limits:
conservative resume extraction, lexical scoring, extractive writing, limited public discovery sources,
no OCR and no automatic company research. Portal automation has fictional unit and
intercepted Chromium coverage, not real employer-delivery acceptance; every live attempt
needs separate candidate authorization. Interview preparation is a source-labeled scaffold
plus a Codex conversation. Semantic equivalence, legal eligibility, visual PDF review and
interactive host behavior need human judgment.

[Architecture](docs/architecture.md) · [Reference analysis](docs/reference-analysis.md) ·
[Roadmap](docs/roadmap.md) · [Progress/resumption log](docs/PROGRESS.md) ·
[Changelog](CHANGELOG.md) · [Attribution](NOTICE.md)

### Start worldwide

Run `uv run career batch search` to search worldwide using your profile's target roles, or supply one or more `--query` terms. Codex presents the first results before asking an optional question about countries of residence. Skip it and discovery continues globally. To save a supplied answer use, for example, `uv run career profile residence Canada Kenya`. Residence annotates advertised locations; it grants no work authorization and adds no country filter. Watchlist results default to profile-based ranking across all locations and seniority levels.

### Optional screening for an India-authorized candidate

Search overseas as well as Indian openings by leaving the catalogue country unrestricted. CareerKit can screen the advertised work location, explicit remote hiring area and visa sponsorship before shortlisting. Supply a current city if the employer requires existing residence.

```bash
uv run career batch search --query "AI Engineer" --query "Forward Deployed Engineer" --india-eligible --current-city Mumbai --count 10
uv run career batch uncertain RUN_ID --limit 5
uv run career jobs access JOB_ID --india-eligible --current-city Mumbai
```

A positive route is evidence from a posting. Professional fit, any unstated employer policy and individual visa decisions still require review. The location gate is opt-in and currently covers English-language evidence for India-authorized candidates. See the [public-posting benchmark](docs/eligibility-benchmark.md) and [optional OpenCode Browse handoff](docs/browser.md).

For a large Greenhouse board, use `uv run career jobs search --provider greenhouse --board canonical --index-first --role "Python Engineer" --limit 1` to fetch the title index and only matching details. For a lead shown by `batch uncertain`, import its reviewed employer URL first and use the returned local job ID for browser inspection.

### Discover employers and monitor their boards

Start with employers behind tools similar to your own projects. Search for a phrase from your work, review the employer identity, then follow its official ATS URL. Directory profiles and community posts provide leads that still need verification.

```bash
uv run career watch companies "inference API"
uv run career watch leads yc-india https://www.ycombinator.com/companies/location/india
uv run career watch leads tokyodev https://www.tokyodev.com/companies
uv run career watch leads japan-dev https://japan-dev.com/companies
uv run career watch leads hn 'https://news.ycombinator.com/item?id=50716606' --limit 10
uv run career watch follow https://job-boards.greenhouse.io/turing --source employer --reason "Customer-facing AI deployments"
uv run career watch list
uv run career watch refresh
uv run career watch results RUN_ID --method title --early-career
uv run career watch results RUN_ID --method union --phrase "agent orchestration" --route worldwide-remote
uv run career watch results RUN_ID --method project --route sponsored
```

Refresh checks each followed board and reports new, changed, reopened and unchanged counts. Results show changes from the selected refresh. Repeat refresh on your preferred schedule. Use `--offset` and `--limit` to page through matches. Methods include `title`, `project`, `union` (either signal) `intersection` (both), and `context` (engineering title, technical evidence and experience screening). Early-career screening only removes obvious senior titles. Verify experience requirements and run the usual fit assessment on the selected posting. Private watch history is included in SQLite backup/restore.

See the [method evaluation](docs/method-benchmark.md) for measured precision and recall and the [live query comparison](docs/discovery-query-benchmark.md) for retrieval yield.

The optional `context` method combines engineering-title variants with technical evidence and screens explicit seniority. It recovered one additional early-career-family role in an independent Ashby sample. Use title search alongside it when reviewing broader opportunities. The [holdout evaluation](docs/context-benchmark.md) includes failures and experience-label limitations.
