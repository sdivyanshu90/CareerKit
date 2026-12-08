# CareerKit experience/document audit (read-only)

2026-11-09; source HEAD `5da7667`. No repository files changed. All executed cases used invented data under `/tmp/careerkit-deep-experience` or freshly generated temporary directories. No candidate records were accessed. Parent requested findings and a repair plan, not implementation in this pass.

## Executed baseline

`pytest -q tests/test_documents.py tests/test_profile_audit.py tests/test_skills.py`: **22 passed**. Passing tests do not cover the defects below. Reproduction script `/tmp/careerkit-deep-experience/probe.py` and JSON `/tmp/careerkit-deep-experience/results.json` preserve the first four observed defects, with fictional DOCX/PDF artifacts beside them.

## Confirmed findings

### E01 — P1: DOCX tables lose source order and employer context

`src/careerkit/profile.py:115` concatenates all document paragraphs, then all table cells. Fictional file `table.docx` contains Experience → employer table → Education → degree paragraph. Extraction instead yields Experience → Education → degree → employer. `parse_resume` consequently assigns the employer's Python achievement to **education**. The document text survives, but its professional meaning and downstream grouping change.

Repair: traverse DOCX body blocks in document order, including nested tables and paragraphs; preserve section/entry context and warn for ambiguous layouts. Acceptance: interleaved paragraph/table resume imports retain order and employment/education associations, with no approval inferred; include a two-column/table contact layout.

### E02 — P1: Indented next employer is swallowed by preceding achievement

`profile.py:175` treats any indented non-bullet after a bullet as a continuation, without a block boundary. Reproduced input:

```
Fictional Candidate
Experience
Employer A
- Built A systems.
    Employer B
    - Built B systems.
```

Output merges `Employer B` into `Built A systems. Employer B`, and assigns `Built B systems.` the **Employer A** parent. This is a wrong employment association, beyond cosmetic splitting. Blank lines are discarded before parsing, removing a potentially useful boundary.

Repair: source-aware block segmentation, indentation relative to bullet text, and explicit uncertain entry boundaries. Acceptance: preserve genuine continuation lines while identifying a separately indented employer heading; ambiguous cases must not silently attach achievements to a wrong employer.

### E03 — P2: DOCX hyperlinks lose destination evidence

The same fictional DOCX includes visible label `Repository` linked to `https://example.invalid/portfolio`. `read_resume` retains only the label; the URI is absent. PDF annotation import was repaired, but DOCX relationships have no analogous path.

Repair: extract permitted hyperlink relationship targets with label/location provenance; do not fetch them. Acceptance: body/table links retained, unsafe schemes excluded, duplicates controlled, claims unapproved.

### E04 — P2: PDF validation accepts changed word boundaries

`documents.py:55` removes **all whitespace** before equality comparison. Executed: render `DataScience`, then validate against expected `Data Science`; returns `valid: true`. This can miss exactly the word-concatenation damage seen during resume extraction. It does not prove the renderer causes concatenation; it proves the exported-text quality check cannot detect it.

Repair: compare text with a layout-aware normalization that preserves word boundaries and only permits justified within-word wraps. Acceptance: `DataScience` versus `Data Science` fails while legitimate long URL wrapping passes; test punctuation, ligatures and Unicode normalization.

### E05 — P2: PDF geometry validates anchors, not glyph bounds

`documents.py:87` checks text baseline start only. Executed fictional 200×200pt PDF drawn at x=199: nearly the entire text extends past the page, yet `validate_pdf` returns `valid: true`. Artifact: `/tmp/careerkit-deep-experience/clipped.pdf`. This is a validator deficiency, not proof that ordinary ReportLab paragraph output is clipped.

Repair: measure glyph/span bounding boxes and content margins, add overlap and orphan-heading checks plus raster inspection. Acceptance: right-edge and vertical clipping rejected; representative multipage employer groups remain readable and complete.

### E06 — P2: Malformed custom font escapes clean CLI errors

`documents.py:69` calls TTFont directly. A regular small file containing `Not a font`, supplied as `font_path`, raises ReportLab `TTFError`, which is neither ValueError nor OSError. `cli.py:49` does not catch it, so the user-facing export path can produce a traceback. Reproduced renderer exception; CLI consequence established by the catch types, not a full approved export invocation.

Repair: normalize known font parser errors to a clear ValueError without content dumps; preserve atomic export cleanup. Acceptance: bogus/truncated/unsupported fonts yield clean actionable CLI failure and no published partial package.

### E07 — P2: Canonically equivalent Latin names have different rendering outcomes

Rendering `Zoé` succeeds; rendering decomposed `Zoe\u0301` fails because bundled Vera lacks U+0301. `_normalized` applies NFC for validation but `render_pdf` checks glyph availability before normalization. An ordinary copied Unicode name therefore fails despite the font supporting its composed form.

Repair: NFC-normalize presentation text consistently before glyph checks/rendering, retaining original source evidence separately. Acceptance: composed/decomposed forms render equivalent readable text; unsupported script remains a clear error rather than silent substitution.

### E08 — P1: Re-running interview command destroys saved coaching/research notes

`cli.py:370` always writes `interviews/<job-id>.md`. The native interview skill explicitly instructs Codex to save useful notes in this same file. Executed: generate fictional prep, append `Unique fictional coaching note`, invoke `career interview` again. Exit status is success and the note disappears.

Repair: non-destructive regeneration, separate generated scaffold and user notes, or immutable prep revisions with explicit replacement. Acceptance: repeat invocation preserves notes and sourced research; backups include or clearly distinguish these files; no silent overwrite.

### E09 — P2: Evidence line references are inaccurate

`profile.py:151` removes blank lines, then enumerates the shortened list. In `Name\n\nExperience\n\nEmployer\n\n- Built systems`, reported references are lines 3 and 4, but actual source lines are 5 and 7. Joined continuation facts also record only their first line. This weakens the promised source traceability.

Repair: retain original line/page/span identifiers through filtering and joins; DOCX/PDF source references should identify the original block/page, not imply raw-line precision that is unavailable. Acceptance: blank-line and joined-line fixtures resolve every reference to the exact original content.

## Confirmed limitations / inspection gaps

- **Locale setting is inert (P2)**: `models.py:75` stores `locale`; source search finds no consumer. Changing a fictional profile from default to `fr-FR` produces identical English resume headings and letter text. Paper size is functional, so international configuration is partially implemented. Provide explicit supported locales/templates or state that locale is metadata only; do not imply translated output or hiring conventions are handled.
- **RTL/complex-script support unproven (P2)**: glyph presence plus custom TTF does not prove shaping or bidi ordering. No shaping/direction options are used by the renderer and no such tests exist. Do not claim correct Arabic/Indic layout merely after supplying a font. Acceptance needs visual and extracted reading-order checks using licensed representative fonts.
- **Hierarchy remains a known F07 issue**: `applications.py:62` renders employer/context and achievements as identical bullets. Structural parent links exist but are not visually expressed. Heading keep-with-next is present, but employer-child groups are not layout units.
- **Native skill boundaries are sensible**: six concise names/descriptions, focused setup/apply references, current commands, explicit approval and separate-review fallback. Repository-only distribution is explicitly documented; absence of skills from wheel is not an undisclosed bug. However `tests/test_skills.py` verifies metadata/references only, not behavioral consent or all CLI examples. Prior docs record discovery/apply-loading tests, not a full CLI+IDE conversation matrix.
- **CI green does not mean original acceptance complete**: four strict expected failures are deliberately retained for F01/F02/F08/F09. CI runs pytest without `--runxfail`, so known unmet acceptance assertions do not block a green build. Keep them visible and add a release acceptance gate; do not reinterpret expected failure as passing behavior.
- **Packaging CI only builds (P3)**: workflow syncs editable source, tests, then builds. It does not install the wheel in a fresh environment and smoke packaged templates/CLI. Prior docs claim a local installed-wheel check, but CI cannot detect a future packaging-only regression. Add wheel installation/doctor/PDF checks and archive evidence.
- **Platform/IDE/ATS compatibility unknown**: Linux tests and previous browser/raster smoke are evidence for those fixtures only. Non-Linux CI results, ATS vendor behavior, screen-reader tagged-PDF accessibility and representative international reading order were not executed in this pass.
- **Doc synchronization**: validation.md preserves historical counts and follow-up results, failure-register.md has later 192 + 4 xfail checkpoint. A single generated current acceptance summary would avoid relying on stale headline test totals. This is a documentation maintenance issue, not evidence that the newer checkpoint failed.

## Suggested order

1. Preserve meaning and data: E01/E02/E03/E08/E09, with fictional source-structure regressions.
2. Strengthen document correctness: E04/E05/E06/E07, then typed group rendering and locale boundaries.
3. Execute packaged install and host/platform behavioral matrix; keep known failure gates explicit.
4. Re-run frozen benchmark inputs without replacing approved source snapshots or personal artifacts.

No new source changes, real candidate approvals, external requests, submissions or messaging occurred in this pass.
