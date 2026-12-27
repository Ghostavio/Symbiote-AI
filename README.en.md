# Symbiote-AI

> **Language:** [Português (Brasil)](README.md) *(canonical)* · **English** — see [`i18n/`](i18n/README.md) to contribute additional languages.

![Symbiote-AI visual identity. Black ferrofluid wraps around a faceted core, and the negative space between them suggests an S in the flat mark.](docs/brand/symbiote-ai.png)

Symbiote-AI is a kit for teams that build software with AI agents. It gets the agent to handle the work around the code too: working out requirements with you, documenting, reviewing, testing, keeping the board and hours current, and opening the pull request, always within your team's automation rules.

It works with new or existing projects, natively with **Claude Code**, **Antigravity**, **Gemini CLI**, **Codex**, **Cursor**, and **VSCode + Copilot**, and uses [Superpowers](https://github.com/obra/superpowers), a skills pack you install separately. The full flow uses considerably more tokens than asking for the code directly ([cost](#what-it-costs-in-tokens)). Start with [Try it](#try-it).

> The kit is a set of Markdown procedures that the agent reads and follows, with thin wrappers for each AI tool, a consistency validator, and helper scripts. The core is **stack-neutral**, project-specific values use **placeholders** (`<...>`), technology specializations live as **optional adapters** under [`adapters/`](i18n/en/adapters.md), and **`pt-BR`** is kept as the single canonical language in `processes/` while `simbiose` configures your project's target language (`en`, `pt-BR`, `es`, etc.) for UI, docs, and commits.

## What your team gets

- **"Done" backed by evidence.** Ever had an agent call it done, only to watch it fail in testing? Here every phase is reviewed and tested, and the agent shows what it checked and what it couldn't.
- **Requirements before code.** Spec, design, and plan are written down, and a reader without the conversation history reviews the spec.
- **A record of the work.** Journal, bug-flow post-mortems, final report, and lessons learned capture why things were decided.
- **Board and hours kept current.** When the project uses them, the agent looks after both at each phase, under your team's automation policy.

## From request to pull request

You only call `start-workflow` (`/start-workflow` in Claude Code); it brings in the other skills. Linked procedures are in Portuguese; your agent still works in your project's language.

```mermaid
flowchart TD
    request["Your request"]
    kind{"What kind of work?"}
    express["Express Flow<br/>implemented and verified in the same session"]
    bug["Reproduce, fix with a test<br/>and write a post-mortem"]
    spec["Spec, technical design and plan<br/>built from your answers"]
    subgraph phases["For each phase of the plan"]
        direction LR
        impl["Implement"] --> review["Review and test"] --> journal["Journal, board and hours"]
    end
    polish["Polish<br/>in a new session"]
    pr["Pull request and board item<br/>per team policy"]
    request --> kind
    kind -->|"small change"| express
    kind -->|"bug"| bug
    kind -->|"new feature"| spec
    kind -->|"refactor or tests"| phases
    spec --> phases
    phases --> pr
    phases -.->|"optional"| polish
    polish --> pr
    bug --> pr
    express -.->|"if there is a PR"| pr
```

1. **Pick the flow.** [`start-workflow`](processes/start-workflow.md) works out the kind of work with you. A small, low-risk change takes the Express Flow.
2. **Link the task to the board.** [`create-work-item`](processes/create-work-item.md) links an existing item, creates one, or skips it.
3. **Specify with you.** For a new feature, [`spec-builder`](processes/spec-builder.md) builds the spec question by question. For a bug, the agent reproduces it, fixes it with a test, and writes a post-mortem.
4. **Plan.** The agent studies the codebase (discovery), talks through decisions with you (brainstorm), and writes the technical design and a [phased plan](docs/workflow.md#3-etapas-do-processo).
5. **Build in phases.** [Subagents](docs/workflow.md#4-implementação-com-subagentes), when the tool has them, implement the tasks, in parallel where possible. The agent updates the journal at each phase.
6. **Review each phase.** [`phase-code-review`](processes/phase-code-review.md) runs lint and tests, fixes what is in scope, and brings you the rest. On web projects with the Playwright MCP, the agent checks changes that show on screen in the browser.
7. **Polish, if you want.** In a new session, the agent picks up what the final report left open ([Follow-up / Polish](processes/start-workflow.md#fluxo-c-follow-up--polimento)).
8. **Open the PR.** The agent opens it with the item link. If the project tracks time, [`timesync`](processes/timesync.md) logs any missing hours.

By default, the agent checks with you before commits, pushes, PRs, and time entries, and leaves merges, deploys, deletions, and item state changes to you. Your team sets this in the project's [automation policy](templates/project-reference.template.md#política-de-automação).

## What it costs in tokens

Specs, designs, plans, and per-phase reviews and tests use considerably more tokens than asking for the code directly. You can opt in to logging the tokens your tool reports for each phase and task. Usage is marked as unmeasured when a count cannot be attributed to the task. This is common in interactive Claude Code sessions without telemetry. See [how to enable and record token usage](docs/workflow.md#74-registro-de-tokens).

To manage the cost:

- **Express Flow** for small, low-risk changes that are easy to undo ([how to choose](processes/start-workflow.md#express-vs-completo--como-escolher)).
- **Effort per task:** `low` for mechanical work, `high` or `max` only when risk justifies it ([Step 1.5](processes/start-workflow.md#passo-15--esforço-e-seleção-de-modelo)).
- **Independent review** only for high-impact work ([`phase-code-review`](processes/phase-code-review.md)).
- **Optional polish**, only when something is missing ([Follow-up / Polish](processes/start-workflow.md#fluxo-c-follow-up--polimento)).
- **`ultracode`**, opt-in and Claude Code only, uses far more tokens ([`start-workflow`](processes/start-workflow.md#claude-code--sugerir-ultracode-em-alta-complexidade)).

The procedures also steer the agent to save tokens ([`docs/workflow.md`](docs/workflow.md#92-trade-off-de-tokens)).

## Try it

1. Clone the kit: `git clone https://github.com/Ghostavio/Symbiote-AI.git`.
2. Open the tool in the kit folder and call the `simbiose` skill (`/simbiose` in Claude Code) with your project's path. It shows the plan and writes only after you approve it.
3. Open the tool in your project and start with a small change: "Use `start-workflow` in the Express Flow to [change]". The Express Flow runs without credentials, MCPs, or global setup.
4. For the full flows, install Superpowers in your AI tool, since they use its skills. In Claude Code, run `/plugin install superpowers@claude-plugins-official`. For other tools, see [`full-setup`](processes/full-setup.md).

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
- **Optional adapters** in [`adapters/`](i18n/en/adapters.md) isolate stack (`angular`, `react`, `laravel`, `svelte`, `dotnet`), cloud (`cloudflare`, `aws`), and observability (`opentelemetry`) specializations outside the neutral core, selectively coupled by the `simbiose` skill.
- **Placeholders** (`<AZURE_ORG>`, `<PROJECT_KEY>`, `<TEST_CMD>`, …) mark everything specific to a project. The `simbiose` skill fills them in.

When switching AI tools or trackers, update the wrappers and project configuration according to the chosen integration.

## Getting started

### Contribute a small change

Open a checkout of Symbiote-AI and ask your AI tool: `"Use start-workflow in the Express Flow to fix [issue]"`. Then review the diff and run [local validation](#local-validation). The local workflow uses Git, Python 3, and Bash and can be completed without configuring project credentials, MCP integrations, or `.env` files. Before you open a pull request, read [`CONTRIBUTING.md`](CONTRIBUTING.md#contributing).

### Apply the kit to a project

With the kit available in your AI tool, invoke the **`simbiose`** skill (e.g. **`$simbiose`** in Codex, **`/simbiose`** in Claude Code, or ask *"Use the simbiose skill"* in Antigravity and Gemini CLI — in Gemini CLI, run `/skills list` to verify discovery). If you are working in another directory, pass the target path. The skill detects an existing project and proposes an adaptation plan (including compatible adapters under `adapters/` and the project's target language for UI, docs, and commits), or prepares a new project setup. When the context is ambiguous, it asks before starting.

To expose the skills directly inside an existing repository, use the kit installer, which runs on Python 3 and shows the plan before writing anything. A kit cloned with Git needs Git on PATH and a clone that `git ls-files` can read. A kit downloaded as a ZIP only needs Python. From the kit folder, run:

```bash
python3 scripts/install-kit.py /path/to/project            # plan only: writes nothing
python3 scripts/install-kit.py /path/to/project --aplicar  # copies only new files and writes the record
```

The plan lists, by name, the new files, the files that already exist with the same content, the conflicts, and the pending merges. With `--aplicar` ("apply"), the installer copies only the new files and writes to `.symbiote-ai/instalacao.json` the record of what it installed, with the hash of each file; version that file with the project. It never deletes anything and, without `--atualizar` ("update"), never replaces a file that already exists in the project: apart from its own record, which it rewrites when it changes, it only copies new files. `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, the Copilot instructions, the tool settings, and the project's `.gitignore` stay as they are, marked for the merge that `simbiose` does through the `integrar` procedure, with your approval. The kit's own files (README, contributing and security guides, license, NOTICE, CHANGELOG, `.gitignore`, the Claude Code plugin manifests in `.claude-plugin/`, CI, tests, `i18n/`, visual identity, the Wiki pages in `wiki/` and their checker, validator, the installer itself, `install.sh`, and the install list) are not installed, and adapters are added only when chosen with `--adaptador`, for example `--adaptador stacks/react`. If your AI tool cannot write to the project, run the installer yourself in a terminal, or open the tool in the project folder. The installer's options and messages are in Portuguese; more details in [`scripts/README.md`](scripts/README.md).

To skip cloning the kit yourself, use the one-line install. It puts a released version of the kit on the machine and runs this same installer on the project. The script runs with `sh` on Linux and macOS and needs Git and Python 3. The first command, the one in the block below, only shows the plan and writes nothing to the project. After the plan, the script prints the ready command to apply it. What the script does and the commit lock are described in [Instalação de uma linha (`install.sh`)](scripts/README.md#instalação-de-uma-linha-installsh) (in Portuguese).

```bash
# Plan: puts the kit on the machine and shows what it would do, writing nothing to the project
curl -fsSL https://raw.githubusercontent.com/Ghostavio/Symbiote-AI/v0.6.0/install.sh | sh -s -- /path/to/project
```

Configure integrations as you need them. For integrations that use `.env` files, start from the `.env.example` files and keep secrets out of Git. Use the corresponding setup skill, such as `setup-azure-mcp`, `setup-jira`, `setup-7pace`, or `setup-sonarqube-mcp`. On a new machine, `full-setup` installs tools and plugins and configures only the integrations declared in the project reference. When nothing is declared, it asks.

Start working with `start-workflow` and use the Express Flow for small changes.

### Install from the Claude Code marketplace

In Claude Code, add the project's marketplace and install the plugin:

```text
/plugin marketplace add Ghostavio/Symbiote-AI
/plugin install symbiote-ai@symbiote-ai
```

Run `/reload-plugins` to load the plugin. It brings a single skill, `/symbiote-ai:simbiose`. Use it in the target project to plan the integration with the copy of the kit that comes with the plugin. The integration writes to the project only after you approve the plan.

`/plugin install` makes the plugin active in every project on the machine. To install it for one repository only, run `claude plugin install symbiote-ai@symbiote-ai --scope project` in a terminal, from that repository's folder. With `--scope local` instead, the choice stays on your machine only.

After the integration, the project has its own skills, adapted to it, and those are the ones you use. The plugin is no longer needed in that project. If you installed it for that repository only, remove it with `claude plugin uninstall symbiote-ai@symbiote-ai --scope project`, from the repository's folder, or with `--scope local`, if that was your choice. Installed for every project, it leaves all of them with `claude plugin uninstall symbiote-ai@symbiote-ai`.

The marketplace points to the latest released version of the kit, a version tag, as `install.sh` does, and not to `main`. A new version reaches the plugin when you update the marketplace and the plugin, with the commands below. By default, Claude Code does not update a third-party marketplace like this one on its own. To update the plugin, run `/plugin marketplace update symbiote-ai` in Claude Code and then `claude plugin update symbiote-ai@symbiote-ai` in a terminal. Restart Claude Code for the update to take effect. The copy of the plugin that Claude Code keeps has the whole kit, but not its Git history. So, to upgrade the files of an already integrated project, use a clone of the kit with Git history and follow [Update a project that already has the kit](#update-a-project-that-already-has-the-kit).

### Update a project that already has the kit

To bring a new kit version to a project that already has the kit, update the kit folder and, from it, run:

```bash
python3 scripts/install-kit.py /path/to/project --atualizar            # update plan: writes nothing
python3 scripts/install-kit.py /path/to/project --atualizar --aplicar  # copies new files and replaces what the project did not touch
```

The installer replaces only the files the project did not touch, as proven by the record, checked against the versions the kit has published, or, in a project without a record, by one of those versions, read from the kit's git history. Files the project changed show up as conflicts, and the instructions and settings the project customizes stay as pending merges: `simbiose` merges them through the `integrar` procedure, with your approval. Nothing is deleted. A file the project removed does not come back, even if it leaves the kit and returns in a later version. Use a clone of the kit with its history. In a kit downloaded as a zip or in a shallow or partial clone, the record cannot be checked and, on its own, replaces no file: what only the record proves stays as a conflict. If you checked the record against the project's git history, `--confiar-no-registro` ("trust the record") accepts it as the only proof. With a kit older than the one that wrote the record, or from another branch, the installer writes nothing, with or without `--atualizar`: use a kit that has the record's commit. A kit without history does not erase that commit from the record either. If that commit was rewritten and no kit has it anymore, see the way out in [O kit diante do registro](scripts/README.md#o-kit-diante-do-registro) (in Portuguese). With a record, the update uses its adapters. Without a record, the installer does not pick them on its own: the plan shows the kit adapters the project already has, and you add one `--adaptador` for each, such as `--adaptador stacks/react`. More details in [O modo de atualizar](scripts/README.md#o-modo-de-atualizar) (in Portuguese).

## Skills

| Skill | What it does |
|---|---|
| `simbiose` | Applies the kit to an existing project or creates a new already-integrated project |
| `start-workflow` | Session entry point: Feature, Bug, Follow-up, Refactor, Tests, **Express**, Freestyle |
| `figma-requirements` | Gathers feature requirements from a **Figma** design (local or hosted MCP) |
| `spec-builder` | Builds a feature specification from the standard template |
| `create-work-item` | Creates or links a work item on the project's configured board |
| `phase-code-review` | Risk-proportional code review with static analysis and tests, applying fixes only when authorized |
| `equipe-de-agentes` | Organizes several AI agents in one repository: roles, message channel, votes, and merge queue |
| `conselho` | Compares technical options: independent answers, one debate round, and a decision record |
| `timesync` | Logs hours to one or more time-tracking tools configured for the project |
| `docs-target` | Configures whether process docs live in-repo or in an external platform (Confluence/Outline/Notion) |
| `setup-azure-mcp` / `setup-jira` / `setup-linear` / `setup-github-projects` | Configures the tracker/board (Azure DevOps, Jira/Atlassian, Linear, or GitHub Projects/Issues) |
| `setup-bitbucket-mcp` / `setup-gitlab-mcp` | Configures Git host, PR/MR review, and CI on Bitbucket Cloud (Atlassian Rovo MCP) or GitLab.com/Self-Managed (official MCP, `glab`, or REST) |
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
├── install.sh                    ← one-line install: puts a released version of the kit on the machine and runs the installer
├── GUIA-DE-EXPANSAO.md           ← how to swap tools and add skills, adapters, or languages (pt-BR)
├── ai-tools-matrix.md            ← MCP tool-call mapping across AI tools
├── AGENTS.md                     ← catalog and instructions for Codex / Antigravity / Gemini CLI
├── GEMINI.md                     ← lean entry point for Gemini CLI / Antigravity
├── .agents/
│   └── skills/<skill>/SKILL.md   ← open Agent Skills standard (Antigravity, Gemini CLI, Codex)
├── .github/
│   ├── copilot-instructions.md   ← VSCode + Copilot wrapper
│   ├── workflows/ci.yml          ← automated validation on Linux and macOS
│   └── workflows/wiki.yml        ← copies the wiki/ folder to the GitHub Wiki after the merge into main
├── .claude/                      ← Claude Code: skills, integrations, settings
│   ├── PROJECT_REFERENCE.md      ← project reference (template to fill in)
│   ├── settings.json             ← permissions
│   ├── skills/<skill>/SKILL.md
│   └── integrations/
│       └── timetracking/         ← 7pace+Clockify wrapper (with .env.example, no .env)
├── .claude-plugin/               ← Claude Code plugin and marketplace manifests
├── .cursor/
│   ├── settings.json             ← minimal editor defaults (formatting/linting stay project-owned)
│   └── rules/<skill>.mdc         ← Cursor wrappers (+ PROJECT-REFERENCE-md.mdc)
├── processes/                    ← CANONICAL PROCESSES (single source of truth, pt-BR)
├── adapters/                     ← optional adapters (stacks/angular, stacks/react, stacks/laravel, stacks/svelte, stacks/dotnet, cloud/cloudflare, cloud/aws, observability/opentelemetry)
├── i18n/                         ← multilingual manifest (i18n.json) and translated guides (e.g. en/)
├── templates/                    ← spec-template, story.template, project-reference (template), work-item conventions example
├── docs/                         ← workflow, discovery (template), e2e, integracoes, work-items process, lessons learned, equipe-de-agentes (agent team)
├── wiki/                         ← source of the GitHub Wiki pages, reviewed by pull request (the Wiki is only a mirror; pt-BR)
├── scripts/                      ← validator (`validate-kit.py`), installer (`install-kit.py` and `install-manifest.json`), scope check (`check-scope.py`), agent channel (`agent-channel.py`), Wiki checker (`check-wiki.py`), and timesync (`time-entry-interval.py`, `sync-7pace.sh`, `setup-7pace.*`)
└── tests/                        ← automated tests for the validator, installer, scope check, agent channel, Wiki checker and workflow, adapters, i18n, and timesync scripts
```

## Tools and integrations

- **AI tools:** native support for **Claude Code**, **Antigravity**, **Gemini CLI**, **Codex**, **Cursor**, and **VSCode + Copilot** (via wrappers + `ai-tools-matrix.md`). Additional tools follow Recipe E in [`i18n/en/expansion-guide.md`](i18n/en/expansion-guide.md).
- **Git, review & CI:** GitHub (`gh`), Bitbucket Cloud (`setup-bitbucket-mcp` via Atlassian Rovo MCP v2, the same provider as Jira and Confluence), GitLab.com and GitLab Self-Managed (`setup-gitlab-mcp` via official MCP, `glab`, or REST), and Azure Repos (`setup-azure-mcp`) — see [`docs/integracoes.md`](docs/integracoes.md).
- **Tracker / Board:** Azure DevOps (`setup-azure-mcp`), Jira/Atlassian (`setup-jira`), Linear (`setup-linear`), GitHub Projects/Issues (`setup-github-projects`), or any board configured in `.claude/PROJECT_REFERENCE.md` (see [`docs/integracoes.md`](docs/integracoes.md); teams without a board can run locally with the journal).
- **Quality:** local static analysis such as [SonarJS via ESLint](https://github.com/SonarSource/SonarJS/blob/master/packages/analysis/src/jsts/rules/README.md) for JS/TS, plus SonarQube via MCP when already configured.
- **Time tracking:** 7pace and Clockify (explicit-offset ISO 8601 timestamps normalized to UTC), extensible to **Toggl/Harvest** per [`i18n/en/expansion-guide.md`](i18n/en/expansion-guide.md).
- **Documentation:** in-repo **or** external (Confluence/Outline/Notion) via `docs-target` — keeping PRs clean.
- **Design:** Figma via MCP (local Dev Mode or hosted) in `figma-requirements`.
- **Browser/visual:** Playwright MCP (visual validation and E2E).
- **Superpowers** (https://github.com/obra/superpowers): cross-platform process skill pack (brainstorming, TDD, debugging, code review) referenced by the canonicals.

## Local validation

To validate wrapper parity, internal links, shell scripts, adapters (including `files.skills` link portability), `i18n/` H2 counts and reciprocal README links, the classification of every file in the install list (`scripts/install-manifest.json`), release version consistency (`--release-tag vX.Y.Z`), and unit tests:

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
- **[council](https://github.com/t3dotgg/tstack/blob/main/skills/council/SKILL.md)**, from the `t3dotgg/tstack` repository (MIT): a skill in which three models from different providers review in rounds. The [`conselho`](processes/conselho.md) process adapts some of its ideas, in its own words.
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
