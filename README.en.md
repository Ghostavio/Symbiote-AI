# Symbiote-AI

> **Language:** [Português (Brasil)](README.md) *(canonical)* · **English** — see [`i18n/`](i18n/README.md) to contribute additional languages.

![Symbiote-AI visual identity. Black ferrofluid wraps around a faceted core, and the negative space between them suggests an S in the flat mark.](docs/brand/symbiote-ai.png)

Symbiote-AI is a kit for teams that build software with AI agents. It gets the agent to handle the work around the code too: working out requirements with you, writing the docs, reviewing, testing, keeping the board and time entries up to date, and opening the pull request, always within your team's automation rules.

It works with new or existing projects, natively with **Claude Code**, **Antigravity**, **Gemini CLI**, **Codex**, **Cursor**, and **VSCode + Copilot**, and uses [Superpowers](https://github.com/obra/superpowers), a pack of process skills for agents that you install separately. The full flow uses considerably more tokens than asking for the code directly: see [What it costs in tokens](#what-it-costs-in-tokens). To try it, go to [Try it](#try-it).

> The kit is a set of Markdown procedures that the agent reads and follows, with thin wrappers for each AI tool, a consistency validator, and helper scripts. The core is **stack-neutral**, project-specific values use **placeholders** (`<...>`), technology specializations live as **optional adapters** under [`adapters/`](i18n/en/adapters.md), and **`pt-BR`** is kept as the single canonical language in `processes/` while `simbiose` configures your project's target language (`en`, `pt-BR`, `es`, etc.) for UI, docs, and commits.

## What your team gets

- **"Done" backed by evidence, not just code.** Every phase goes through review and tests before the next one starts, and the agent shows the checks it ran and the ones it could not run. On web projects with the Playwright MCP, it reproduces bugs and checks UI adjustments in the browser.
- **Requirements before code.** The spec, design, and plan are written down, in the repository or in your team's documentation platform, which you choose with the [`docs-target`](processes/docs-target.md) skill. A reader without the conversation history reviews the spec and points out gaps before implementation.
- **A record of the work.** The implementation journal, the post-mortem of each bug handled in the bug flow, the final report, and the lessons learned record what was decided and why.
- **Board and hours kept current as you work.** When the project uses a board and time tracking, the agent updates both at each phase, from the journal's timestamps, instead of rebuilding them from commits at the end.
- **The same process in every supported tool.** The steps stay the same when you switch tools. What changes is the mechanism: where there are no subagents, as in VSCode + Copilot, the work runs in the main session ([tools matrix](ai-tools-matrix.md#convenções-equivalentes--sub-agents--sub-tasks)).

## From request to pull request

The kit's skills drive these steps: they are Markdown playbooks the agent follows. You call only the first one, `start-workflow` (for example, `/start-workflow` in Claude Code), and it brings in the others when their turn comes. The linked procedures are in Portuguese, the kit's canonical language. Your agent reads them and works in your project's language.

```mermaid
flowchart TD
    request["Your request"] --> kind{"What kind of work?"}
    kind -->|"small change"| express["Express Flow<br/>implement and verify<br/>in the same session"]
    kind -->|"new feature"| spec["Spec built from your answers<br/>and reviewed by a fresh reader"]
    kind -->|"bug"| bug["Reproduce, fix with a test,<br/>review, and write a post-mortem"]
    kind -->|"refactor or tests"| impl["Implement the phase"]
    spec --> plan["Discovery, brainstorm,<br/>technical design, and plan"]
    plan --> impl
    impl --> review["Review, fix, and test<br/>unit and E2E<br/>browser on web projects"]
    review --> journal["Journal, board, and hours<br/>kept up to date"]
    journal --> more{"Any phases left?"}
    more -->|"yes"| impl
    more -->|"no"| polishq{"Polish before the PR?"}
    polishq -->|"yes, in a new session"| polish["Polish<br/>items left in the final report"]
    polishq -->|"no"| pr["Pull request and board item<br/>per team policy"]
    polish --> pr
    bug --> pr
    express -.->|"if there is a PR"| pr
```

1. **Pick the flow.** [`start-workflow`](processes/start-workflow.md) asks what kind of work this is: new feature, bug, follow-up / polish, refactor, tests, Express, or a free-form session. If the request already makes that clear, it goes straight ahead. A small, low-risk change takes the Express Flow, implemented and verified in the same session.
2. **Link the task to the board.** [`create-work-item`](processes/create-work-item.md) asks whether an item already exists, whether to create one following your team's conventions, or whether to go without an item and record the work only in the implementation journal.
3. **Specify with you.** For a new feature, [`spec-builder`](processes/spec-builder.md) asks one question at a time and fills in the [spec template](templates/spec-template.md). If there is a Figma design, [`figma-requirements`](processes/figma-requirements.md) extracts the requirements first. In the cold review, a reader without the conversation history reads only the spec and points out gaps. For a bug, instead of a spec and plan, the agent gathers the details with you, reproduces the problem, fixes it with a test that covers the case, and writes a post-mortem.
4. **Plan.** The agent studies the codebase (discovery), talks through the decisions with you (brainstorm), and writes the technical design and a phased plan. Each task in the plan follows the [story template](templates/story.template.md), ready to hand to a subagent, a helper agent with its own context. Details in [`docs/workflow.md`](docs/workflow.md).
5. **Build in phases.** Subagents implement the tasks, in parallel when they touch separate files and the tool supports it. At each phase, the agent records its decisions and the start and end times in the implementation journal and, when the project uses a board and time tracking, updates the item and logs the hours as it goes, not at the end. After the last phase, it writes the final report with what is still open.
6. **Review and test each phase.** [`phase-code-review`](processes/phase-code-review.md) compares the delivery with the spec and the plan, runs lint, type checks, and tests, and fixes what falls within the authorized scope. The rest comes to you to decide, such as a file changed outside the task's file list, when the task has one. On web projects with the Playwright MCP, the agent opens the page in a browser to reproduce bugs and check UI adjustments. Without the tool, it tells you it could not check the screen. End-to-end (E2E) tests follow [`docs/e2e.md`](docs/e2e.md) when the project uses Playwright.
7. **Polish, if you want.** In a new session, in the Follow-up / Polish flow, the agent picks up what the final report left open, such as gaps, bugs, improvements, and technical debt, before the pull request.
8. **Open the pull request.** The agent opens it with the item link and follows the review flow your team recorded. At the end of the session, if the project tracks time, it logs any hours still missing through [`timesync`](processes/timesync.md), which ships with 7pace and Clockify support.

Commits, pushes, pull requests, merges, deploys, deletions, board state changes, and time entries follow the project's [automation policy](templates/project-reference.template.md#política-de-automação). For each action, it says who does it: only the person, the agent after confirmation, or the agent on its own. By default, the agent asks you to confirm before a commit, push, pull request, or time entry, and leaves merges, deploys, deletions, and item state changes to you. Your team can change the setting for each action in the project reference.

## What it costs in tokens

Symbiote-AI uses considerably more tokens than asking the agent for the code directly. Before the first line of code, the agent reads the project and writes the spec, discovery notes, brainstorm, technical design, and plan. Each subagent rereads the reference documents, and every phase goes through review and tests. The kit does not measure this usage or log it per task. If your AI tool shows usage, keep an eye on it during your first feature.

You control the cost at five points:

- **Express Flow for small changes.** No spec, design, plan, or subagents. Choose by risk, scope, and how easy the change is to undo, not only by file count. The full flow is for ambiguous scope, dependencies between phases, high impact, or open design decisions ([`start-workflow`](processes/start-workflow.md#express-vs-completo--como-escolher)).
- **Effort and model per task.** The kit uses four effort levels (`low`, `medium`, `high`, `max`), with `medium` as the default, and suggests another level when the task calls for it: `low` for mechanical work, `high` or `max` only when the risk justifies it. A cheaper model can do the first pass, and a more capable one reviews and refines ([Step 1.5](processes/start-workflow.md#passo-15--esforço-e-seleção-de-modelo)).
- **Review sized to the risk.** A small, reversible change is reviewed in the same session. Independent review is for high-impact work ([`phase-code-review`](processes/phase-code-review.md)).
- **Polish only when something is missing.** The Follow-up / Polish session is optional.
- **`ultracode` only if you want it.** In Claude Code, on a highly complex task, the kit may suggest `ultracode`, which splits the work across many subagents and uses far more tokens. It is opt-in, and the call is yours ([`start-workflow`](processes/start-workflow.md#claude-code--sugerir-ultracode-em-alta-complexidade)).

The procedures also steer the agent toward saving tokens: group related tasks into one subagent, paste the task text into the prompt instead of pointing to the whole plan, use the discovery notes as a shared reference, and run lint and type checks before the long test suite ([`docs/workflow.md`](docs/workflow.md#92-trade-off-de-tokens)). More on these choices in [Principles](#principles).

## Try it

1. Clone the kit: `git clone https://github.com/Ghostavio/Symbiote-AI.git`.
2. Install Superpowers in your AI tool, since the full flows use its skills. In Claude Code, run `/plugin install superpowers@claude-plugins-official`. For other tools, see [`full-setup`](processes/full-setup.md).
3. Open the tool in the kit folder and call the `simbiose` skill (`/simbiose` in Claude Code) with your project's path. It shows the plan and writes only after you approve it.
4. Open the tool in your project and start with a small change: "Use `start-workflow` in the Express Flow to [change]".

The full walkthrough, with the installer and the integrations, is in [Getting started](#getting-started).

## Philosophy (why this is portable)

- **Tool-neutral canonical procedures** in [`processes/`](processes/) — the single source of truth, independent of any AI tool (authored in `pt-BR` to prevent cross-language drift; AI agents read them directly and deliver in your project's configured language).
- **Thin per-tool wrappers** that only point to the canonicals:
  - Antigravity / Gemini CLI / Codex → `.agents/skills/<name>/SKILL.md` + `AGENTS.md` / `GEMINI.md`
  - Claude Code → `.claude/skills/<name>/SKILL.md`
  - Cursor → `.cursor/rules/<name>.mdc`
  - VSCode + Copilot → `.github/copilot-instructions.md`
- **`ai-tools-matrix.md`** maps MCP tool-call names across AI tools.
- The [integration matrix](docs/integracoes.md) documents how to combine board, repository, and other service providers and which operations have been verified.
- **Optional adapters** in [`adapters/`](i18n/en/adapters.md) isolate stack (`angular`, `react`), cloud (`cloudflare`, `aws`), and observability (`opentelemetry`) specializations outside the neutral core, selectively coupled by the `simbiose` skill.
- **Placeholders** (`<AZURE_ORG>`, `<PROJECT_KEY>`, `<TEST_CMD>`, …) mark everything specific to a project. The `simbiose` skill fills them in.

When switching AI tools or trackers, update the wrappers and project configuration according to the chosen integration.

## Getting started

### Contribute a small change

Open a checkout of Symbiote-AI and ask your AI tool: `"Use start-workflow in the Express Flow to fix [issue]"`. Then review the diff and run [local validation](#local-validation). The local workflow uses Git, Python 3, and Bash and can be completed without configuring project credentials, MCP integrations, or `.env` files. Before you open a pull request, read [`CONTRIBUTING.md`](CONTRIBUTING.md#contributing).

### Apply the kit to a project

With the kit available in your AI tool, invoke the **`simbiose`** skill (e.g. **`$simbiose`** in Codex, **`/simbiose`** in Claude Code, or ask *"Use the simbiose skill"* in Antigravity and Gemini CLI — in Gemini CLI, run `/skills list` to verify discovery). If you are working in another directory, pass the target path. The skill detects an existing project and proposes an adaptation plan (including compatible adapters under `adapters/` and the project's target language for UI, docs, and commits), or prepares a new project setup. When the context is ambiguous, it asks before starting.

To expose the skills directly inside an existing repository, use the kit installer, which runs on Python 3 and shows the plan before writing anything. From the kit folder, run:

```bash
python3 scripts/install-kit.py /path/to/project            # plan only: writes nothing
python3 scripts/install-kit.py /path/to/project --aplicar  # copies only new files
```

The plan lists, by name, the new files, the files that already exist with the same content, the conflicts, and the pending merges. With `--aplicar` ("apply"), the installer copies only the new files. It never overwrites or deletes anything and does not update an already installed kit. `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, the Copilot instructions, the tool settings, and the project's `.gitignore` stay as they are, marked for the merge that `simbiose` does through the `integrar` procedure, with your approval. The kit's own files (README, contributing and security guides, license, NOTICE, CHANGELOG, `.gitignore`, CI, tests, `i18n/`, visual identity, and validator) are not installed, and adapters are added only when chosen with `--adaptador`, for example `--adaptador stacks/react`. If your AI tool cannot write to the project, run the installer yourself in a terminal, or open the tool in the project folder. The installer's options and messages are in Portuguese; more details in [`scripts/README.md`](scripts/README.md).

Configure integrations as you need them. For integrations that use `.env` files, start from the `.env.example` files and keep secrets out of Git. Use the corresponding setup skill, such as `setup-azure-mcp`, `setup-jira`, `setup-7pace`, or `setup-sonarqube-mcp`. On a new machine, `full-setup` installs tools and plugins and configures only the integrations declared in the project reference. When nothing is declared, it asks.

Start working with `start-workflow` and use the Express Flow for small changes.

## Skills

| Skill | What it does |
|---|---|
| `simbiose` | Applies the kit to an existing project or creates a new already-integrated project |
| `start-workflow` | Session entry point: Feature, Bug, Follow-up, Refactor, Tests, **Express**, Freestyle |
| `figma-requirements` | Gathers feature requirements from a **Figma** design (local or hosted MCP) |
| `spec-builder` | Builds a feature specification from the standard template |
| `create-work-item` | Creates or links a work item on the project's configured board |
| `phase-code-review` | Risk-proportional code review with static analysis and tests, applying fixes only when authorized |
| `timesync` | Logs hours to one or more time-tracking tools configured for the project |
| `docs-target` | Configures whether process docs live in-repo or in an external platform (Confluence/Outline/Notion) |
| `setup-azure-mcp` / `setup-jira` | Configures the tracker MCP (Azure DevOps or Jira/Atlassian) |
| `setup-sonarqube-mcp` | Configures the SonarQube MCP (via Docker) |
| `setup-7pace` | Configures 7pace Timetracker integration |
| `full-setup` | Full environment setup on a new machine |

## Layout

```
Symbiote-AI/
├── README.md                     ← canonical README (pt-BR)
├── README.en.md                  ← this file (English README)
├── CHANGELOG.md                  ← release history
├── SECURITY.md                   ← supported versions and how to report a security flaw privately
├── CONTRIBUTING.md               ← how to contribute to the kit: discussion, layout, checks, and review
├── LICENSE                       ← Apache License 2.0 text
├── NOTICE                        ← copyright and license notice
├── .gitignore                    ← keeps .env out of Git (preserves .env.example)
├── GUIA-DE-EXPANSAO.md           ← how to swap tools and add skills, adapters, or languages (pt-BR)
├── ai-tools-matrix.md            ← MCP tool-call mapping across AI tools
├── AGENTS.md                     ← catalog and instructions for Codex / Antigravity / Gemini CLI
├── GEMINI.md                     ← lean entry point for Gemini CLI / Antigravity
├── .agents/
│   └── skills/<skill>/SKILL.md   ← open Agent Skills standard (Antigravity, Gemini CLI, Codex)
├── .github/
│   ├── copilot-instructions.md   ← VSCode + Copilot wrapper
│   └── workflows/ci.yml          ← automated validation on Linux and macOS
├── .claude/                      ← Claude Code: skills, integrations, settings
│   ├── PROJECT_REFERENCE.md      ← project reference (template to fill in)
│   ├── settings.json             ← permissions
│   ├── skills/<skill>/SKILL.md
│   └── integrations/
│       └── timetracking/         ← 7pace+Clockify wrapper (with .env.example, no .env)
├── .cursor/
│   ├── settings.json             ← minimal editor defaults (formatting/linting stay project-owned)
│   └── rules/<skill>.mdc         ← Cursor wrappers (+ PROJECT-REFERENCE-md.mdc)
├── processes/                    ← CANONICAL PROCESSES (single source of truth, pt-BR)
├── adapters/                     ← optional adapters (stacks/angular, stacks/react, cloud/cloudflare, cloud/aws, observability/opentelemetry)
├── i18n/                         ← multilingual manifest (i18n.json) and translated guides (e.g. en/)
├── templates/                    ← spec-template, story.template, project-reference (template), work-item conventions example
├── docs/                         ← workflow, discovery (template), e2e, integracoes, work-items process, lessons learned
├── scripts/                      ← validator (`validate-kit.py`), installer (`install-kit.py` and `install-manifest.json`), scope check (`check-scope.py`), and timesync (`time-entry-interval.py`, `sync-7pace.sh`, `setup-7pace.*`)
└── tests/                        ← automated tests for the validator, installer, scope check, adapters, i18n, and timesync scripts
```

## Tools and integrations

- **AI tools:** native support for **Claude Code**, **Antigravity**, **Gemini CLI**, **Codex**, **Cursor**, and **VSCode + Copilot** (via wrappers + `ai-tools-matrix.md`). Additional tools follow Recipe E in [`i18n/en/expansion-guide.md`](i18n/en/expansion-guide.md).
- **Tracker / Board:** Azure DevOps, Jira/Atlassian (`setup-jira`), or any board configured in `.claude/PROJECT_REFERENCE.md` (see [`docs/integracoes.md`](docs/integracoes.md); teams without a board can run locally with the journal).
- **Quality:** local static analysis such as [SonarJS via ESLint](https://github.com/SonarSource/SonarJS/blob/master/packages/analysis/src/jsts/rules/README.md) for JS/TS, plus SonarQube via MCP when already configured.
- **Time tracking:** 7pace and Clockify (explicit-offset ISO 8601 timestamps normalized to UTC), extensible to **Toggl/Harvest** per [`i18n/en/expansion-guide.md`](i18n/en/expansion-guide.md).
- **Documentation:** in-repo **or** external (Confluence/Outline/Notion) via `docs-target` — keeping PRs clean.
- **Design:** Figma via MCP (local Dev Mode or hosted) in `figma-requirements`.
- **Browser/visual:** Playwright MCP (visual validation and E2E).
- **Superpowers** (https://github.com/obra/superpowers): cross-platform process skill pack (brainstorming, TDD, debugging, code review) referenced by the canonicals.

## Local validation

To validate wrapper parity, internal links, shell scripts, adapters, `i18n/` H2 counts and reciprocal README links, the classification of every file in the install list (`scripts/install-manifest.json`), and unit tests:

```bash
python3 -B scripts/validate-kit.py
python3 -B -m unittest discover -s tests -v
```

## Security

To report a security flaw privately, follow [`SECURITY.md`](SECURITY.md#security-policy). Do not put details of the flaw in a public issue.

- **No secrets** ship in the kit. Tokens come from environment variables / secret managers; `.env` files stay out of Git — use `.env.example`.
- The kit does not bundle a secrets hook. To block reading files with detected secrets, install the SonarSource CLI hook in your project (see *Optional third-party components*).
- Time-tracking scripts read the token from environment variables, loaded from Keychain, a password manager (1Password, Bitwarden, or another), or a local file (see `setup-7pace`), and do not print it. The token stays in the environment the AI tool inherits: see "O que este setup garante e o que não garante" in `setup-7pace`.

## Principles

The kit encodes lessons from high-velocity AI-assisted engineering — see [`docs/aprendizados.md`](docs/aprendizados.md) and the *Princípios* section in [`processes/start-workflow.md`](processes/start-workflow.md). Summary: edit docs through the orchestrator; configurable effort (`low`/`medium`/`high`/`max`) and model pairing by complexity; risk-proportional review with authorized fixes only; isolate concurrent executions/reviews touching the same files; run fast checks before long suites; match workflow weight to risk and scope; keep board tracking and journals proportional to the delivery.

## Expanding

To switch Azure DevOps to Jira, 7pace to Toggl, repo docs to Confluence, add a new AI tool, author an adapter (stack/cloud/observability), or contribute a new language: see [`i18n/en/expansion-guide.md`](i18n/en/expansion-guide.md), [`i18n/en/adapters.md`](i18n/en/adapters.md), and [`i18n/README.md`](i18n/README.md). The `simbiose` skill automates most of these choices.

## Related methodologies (prior art)

This kit is a lightweight, tool-neutral synthesis inspired by — and composable with — larger methods:

- **[Superpowers](https://github.com/obra/superpowers)** — cross-platform process skill pack (brainstorming, TDD, debugging, planning, code review). Canonical procedures invoke `superpowers:*` directly.
- **[BMAD-METHOD](https://github.com/bmad-code-org/BMAD-METHOD)** (MIT) — agentic agile dev framework with *scale-adaptive* planning and specialized agents. This kit incorporates its pillars: complexity-based flow sizing (Express vs. Full + effort/model routing) and **context-embedded tasks** ([`templates/story.template.md`](templates/story.template.md), inspired by BMAD's *story-file*). Useful pairing: do heavy planning in BMAD web bundles and feed the resulting artifacts into `spec-builder`.
- **Spec-workflow (kfc)**: document-driven spec workflow (requirements, design, tasks) using subagents from the Kiro for Claude Code extension. Not bundled; see *Optional third-party components*.

> The kit brings together Markdown procedures, optional adapters, and scripts tailored via `simbiose`. See also [`CHANGELOG.md`](CHANGELOG.md).

## Optional third-party components (not included)

These components are not bundled because they carry separate licenses. Install them independently if you want to use them:

- **Kiro for Claude Code** (https://github.com/notdp/kiro-for-cc), AGPL-3.0 license: provides the "kfc" spec agents and document-driven spec workflow.
- **SonarSource CLI secrets hook** (https://github.com/SonarSource/sonarqube-cli), LGPL-3.0 license: blocks reading files with detected secrets. To enable it, run the `sonar` CLI integration command in your project (see its repository documentation).

## Acknowledgments

Four of the kit's ideas were seen together in the [chassi](https://github.com/luizreverso/chassi) project: the installer that does not overwrite existing files, the cold review of the spec, the explicit automation policy, and the diff scope-drift check. The cold review and the scope-drift check come, in turn, from the Elephant-Goldfish pattern, published at [google/elephant-goldfish-model](https://github.com/google/elephant-goldfish-model). Everything in Symbiote-AI was written from scratch, without copying code or text from these projects.

## License

Apache License 2.0. See [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE).
