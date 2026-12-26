# Use CareerKit in Codex

CareerKit is an independent community project. Its Python CLI runs locally. For conversational workflows, Codex supplies the reasoning through your existing session. CareerKit requires no additional model account or API key.

## Install and discover

Install uv, then run the following commands from the checkout. [Installation instructions](../README.md#install)

```bash
uv sync --locked
uv run career init
uv run career doctor
codex
```

In the IDE extension, open this checkout as the workspace. Codex scans `.agents/skills/` from the working directory up to the repository root. Use `/skills` or type `$` to inspect available skills. Restart Codex if a newly added skill is missing. [Official Codex skills guide](https://learn.chatgpt.com/docs/build-skills)

Enter a skill mention at the Codex conversation prompt.

```text
$career-setup Import my resume and help me check the extracted facts.
$career-discover Import the job posting at <posting URL>.
$career-rank Explain the match for the imported opportunity.
$career-apply Create and review an application for <job ID>.
$career-apply Submit 100 new job applications for roles matching my profile.
$career-track Record my employer confirmation for <job ID> and check progress for <run ID>.
$career-interview Help me prepare for an interview for <job ID>.
```

A request such as “help me correct my candidate profile” can also select a skill through its description. [Official Codex skills guide](https://learn.chatgpt.com/docs/build-skills)

The root guidance file describes CareerKit's rules for private data and approval. Codex reads project guidance from the repository root to the working directory, with nearer instructions taking precedence. [CareerKit AGENTS.md](../AGENTS.md) · [Official AGENTS.md guide](https://learn.chatgpt.com/docs/agent-configuration/agents-md)

## Verified discovery

On November 28, 2026, the installed Linux `codex-cli 0.172.0` returned all six CareerKit skills for both the checkout root and its `src/` directory. Each entry was enabled, had repository scope and pointed to its own `.agents/skills/<name>/SKILL.md`. An empty directory outside the checkout returned zero CareerKit skills. All three directory entries reported zero discovery errors.

The check started `codex app-server` with an isolated temporary home and blocked network access. After the stdio `initialize` handshake it called `skills/list` with `forceReload` for the three directories. Fresh default settings and an explicitly trusted checkout gave the same results.

An offline `codex debug prompt-input` render also included the full repository `AGENTS.md` and all six skill entries from the checkout and from `src/`. The empty directory's render contained zero CareerKit entries. The `skills_in_cwd` field from `career doctor` separately lists skill files in the current directory.

In the terminal UI, typing `$career-` displayed all six names with their descriptions. Opening `/skills`, choosing **List skills** and filtering for `career-` showed the same six. The picker checks used `codex --no-daemon`, a temporary accountless provider configuration and blocked network access. They stopped at the picker without submitting a prompt.

## What runs where

Skills coordinate onboarding, explanation, review and interview interaction. `uv run career ...` performs parsing, validation, scoring, persistence and export. Run `uv run career --help` for the standalone commands. Keep the checkout for its repository skills when using a standalone CLI installation.

`career init` prints the private storage path. A sandboxed Codex environment may require permission to write there. Keep real candidate data in private storage outside the checkout. Resume or profile information shared in a Codex conversation enters that session.

Application generation uses approved evidence to draft a resume and letter. Corrections require renewed approval. The apply skill asks a separate native reviewer to inspect the final package when available. When the host only supports a single context, the skill calls for a separate review pass and discloses that limitation. The deterministic review and the candidate's approval of the exact version precede export. [Application review instructions](../.agents/skills/career-apply/references/review.md)

Use `$career-discover` for a shortlist. For an application target, `$career-apply` starts
`uv run career batch apply --count N` and advances the first eligible job to review.
Keep the run ID. Ask Codex to continue that run or to use a specific existing
shortlist. Codex checks `career batch status RUN_ID` and advances with
`career batch next RUN_ID`. After the exact draft is approved, Codex can export it
and prepare a supported employer form. Each portal plan needs its own authorization
and a final decision from you at the populated-form prompt. If Codex cannot keep
an interactive terminal open, run the reviewed submit command yourself in an
interactive terminal before starting an attempt. [Campaign walkthrough](operating-rules.md)

Supply the employer's confirmation to `$career-track` for receipt recording.
`acknowledgement_observed` is a browser observation. Campaign totals credit
unique board applications with recorded employer evidence.

## Interactive checks

The host checks covered the Linux CLI. Conversational skill selection, independent reviewer behavior and IDE integration still need a session in the host you intend to use. Exercise them with the fictional fixtures in a fresh private `CAREERKIT_HOME`.

1. Launch Codex from the checkout or open it in the IDE, then inspect the picker for all six `career-*` skills.
2. Invoke `$career-setup` with the fictional resume and check that the facts start unapproved.
3. Import a fictional posting, invoke `$career-rank`, and compare its explanation with saved CLI output.
4. Invoke `$career-apply` and verify that it shows the full documents and review findings, identifies the review method, and waits for approval before export.
5. Start a fresh session using the same private storage, retrieve tracking history and open the printed offline report path.

Record the host, version and outcome when performing these checks.
