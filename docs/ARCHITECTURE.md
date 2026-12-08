# Architecture — Centralized Productivity and Knowledge System

> Status: v0.3 · 2026-10-27 · module layout; `esteira-dark` and `llm_gateway` migrated

## 1. Goal

All-in-one, autonomous, local-first platform that centralizes projects, routines, finances,
studies and content production. LLMs run on the user's machine (cost ≈ zero per token) and
the data syncs between PC, laptop, tablet and phone.

## 2. Existing assets brought into the project

| Asset | Where it is today | What it is | Destination |
|---|---|---|---|
| **esteira-dark** | `~/Documents/github/llm/esteira-dark` | Full pipeline for dark videos (~12k lines of Python): vault + WAV → Whisper → cuts → scenes → LLM curation → media (Pexels, Pixabay, Openverse + FTS5 library) → EffectCraft graphics → FilmCraft editing → thumbnails (PhotoCraft + RealVisXL). `./dark` CLI, FastAPI + htmx panel, 5 channel profiles, tests | `modulos/empreendimento/esteira/`, migrated **without a rewrite** ✅ |
| **llm_gateway** | `~/Documents/github/llm_gateway` | VPS with an OpenAI-compatible API + a Worker that connects inside-out over WebSocket, with worker authentication. LM Studio provider. Stage 3 of 12 of its own roadmap | `plataforma/backend` + `plataforma/worker` + `plataforma/shared`: **it is the Cloud Bridge** ✅ |
| **Obsidian vault** | `~/Documents/github/obsidian` | 1,050 notes, channel scripts, PDF articles, `artigo`/`pdf`/`vault` scripts and Claude skills | stays its own repository; it is the **data source** for the knowledge and content modules |

Channels (esteira profiles): `finlumia`, `benehistory`, `cosmoatomico`, `embarcados`, `thiagobenevide`.

## 3. Decisions

| # | Decision | Reason |
|---|---|---|
| D1 | **Flutter for every interface** (Android, iOS, tablet, Linux desktop) | A single codebase |
| D1a | *Temporary exception:* the esteira htmx panel stays up for the **visual editor** (graphics/thumbnails with live preview), cuts and scenes. Production tracking (episodes, scripts, queue, machine) is already in Flutter, through the JSON API `esteira/web/api.py` (`/api/v1`) | Rewriting the editor now would delay everything; the rest has already moved |
| D0 | **Organization by module**: each domain module (`modulos/<m>/`) holds its `backend/`, `worker/` and `app/`; `plataforma/` provides the common core (bridge, auth, sync, queue, main app) and mounts the modules. Everything in a single repository | Write a domain's backend and frontend in the same place |
| D2 | **Python 3.12**; **`uv` workspace** at the root with the platform and each module's backend/worker; ruff, mypy and pytest with the `llm_gateway` configuration. The esteira stays **outside** the workspace, with its own `.venv` and `.venv-img` (CUDA, torch) | One environment for the light packages, without dragging GPU dependencies to the VPS |
| D3 | **VPS + PostgreSQL** for structured data (tasks, goals, finances, queue, logs). **Notes and scripts stay as Markdown in the vault**, and Postgres only indexes them | The vault is already the user's writing flow and feeds the esteira |
| D4 | **Bridge = `llm_gateway`**: the worker opens a WebSocket to the VPS, and the VPS never starts a connection to the house. Replaces the WireGuard idea | Already implemented and tested; no port open at home |
| D5 | The **WebSocket protocol gains job messages** (`job_offer`, `job_progress`, `job_result`) besides `chat_request`, and the queue lives in the VPS Postgres | The same channel carries chat and pipeline jobs |
| D6 | The worker uses **only llama.cpp** (`LlamaCppProvider`): it starts/swaps `llama-server` with the `.gguf` files in `WORKER_MODELOS_DIR`. The app swaps the model at `/api/llm` (AI Model screen), forbidden while another module uses the LLM (409) | No LM Studio; swap models without a rebuild or `.env` |
| D7 | On the GPU PC, the esteira **calls llama.cpp directly** (`esteira/ia/llama.py`, the same router as the worker; using it blocks the model swap in the app) and escalates to Claude within the `[claude]` caps. The trace (`nucleo/rastro.py`) and the events feed the Dashboard | Avoids a round trip to the VPS; keeps what already works |
| D8 | **Media editing through headless Craft Apps** (`<app>-cli`, MCP), as the esteira already does | — |
| D9 | **Heavy data outside git**, in `$AGENT_DATA/<module>/` (default `~/agent-data`). Empreendimento: `projetos/` (16 GB), `acervo/` (2.8 GB), `cache/`. The esteira reads the path in `esteira/project.py` (`DADOS`, `PROJETOS`, `CACHE`) | Light repository; the data can live on an external drive |
| D10 | The **`.venv-img`** (PyTorch, 7.6 GB) is **recreated** from `requirements-img.txt`, not copied | Reproducible environment; venvs do not survive folder moves well |
| D11 | `llm_gateway` comes in through **`git subtree`** (keeps the commits); the esteira, which has no commits, comes in as a copy in a single commit | History kept where it exists |
| D12 | Secrets: `.env` never goes to git; each package has a `.env.example` | — |
| D13 | Single user for now, but **every table carries `user_id`** | Open to more users later without a painful migration |
| D14 | **Every module is a plugin** (own and third-party) with a single manifest and Platform API; first-party ones may run in-process, third-party ones always out-of-process with declared permissions (see §9) | Open-source project: anyone can extend it without forking the platform |

## 4. Topology

```
 Flutter (phone, tablet, desktop)        OpenAI-compatible clients (Claude Code, Cursor…)
        │ HTTPS (JWT)                              │ HTTPS (sk_...)
        ▼                                          ▼
 ┌──────────────────────────────────────────────────────────────┐
 │ VPS — Nginx (TLS) → backend/ (FastAPI, ex-llm_gateway)       │
 │   /v1/* (OpenAI-compatible)   /api/* (domains)    /sync      │
 │   PostgreSQL: tasks, goals, finances, job queue, logs        │
 │   Scheduler + Cobrador → push (FCM)                          │
 └───────────────────────────────▲──────────────────────────────┘
                                 │ WebSocket opened by the worker
 ┌───────────────────────────────┴──────────────────────────────┐
 │ PC at home — RTX 5060 Ti 16 GB                               │
 │   worker/   providers: llama.cpp · job executor              │
 │   content/  esteira (./dark, panel :8765) ──┬─ llama.cpp     │
 │                                             ├─ faster-whisper│
 │                                             ├─ Craft Apps CLI│
 │                                             └─ RealVisXL     │
 │   ~/Documents/github/obsidian (vault)   ~/agent-data (media) │
 └──────────────────────────────────────────────────────────────┘
```

GPU: the esteira already serializes heavy work (`core/locks.py`, one slot at a time) and frees
VRAM before Whisper and SDXL (`liberar_gpu()`). The worker now honors the same lock:
quick answers (chat) only wait if the slot is taken by a heavy job.

## 5. Domain modules

| Module | Folder | Data | AI / GPU |
|---|---|---|---|
| Files (study library) | `modulos/arquivos` + `backend/files` | PDF/DOCX/PPTX, strokes, highlights with text | — (LibreOffice converts) |
| Empreendimento (YouTube ×5) | `modulos/empreendimento` (+ `youtube/` at `/api/youtube`) | episodes, library, profiles; channels/themes/stories/scripts/plans/methods as vault notes | full pipeline (`esteira/`) |
| Studies (knowledge + languages) | `modulos/estudos` | vault index, backlinks, embeddings, A1–C2 tracks | summaries, RAG, exercises, schedules |
| Health (spiritual, physical, mental) | `modulos/saude` | readings, workouts, loads, habits, journal | reflections, workout adjustments |
| Routines (Kanban + timer) | `modulos/rotinas` | boards, tasks, time sessions | quick answers |
| Design (whiteboard) | `modulos/design` (`/api/design`) | boards: pressure-sensitive vector strokes, shapes, text (JSON) | — |
| Electronics (circuit CAD) | `modulos/eletronica` (`/api/eletronica`) | projects: schematic (components, wires, labels, sheets), symbol library | ngspice simulation on the worker (phase 3) |
| Code (remote coding) | `modulos/codigo` (`/api/codigo`) | tabs: Claude Code steps (JSONL), reference images | Claude Code on the PC worker, in the repository |
| Finances | `modulos/financas` | transactions (OFX/CSV), companies, statements (CVM DFP/ITR), REIT reports, portfolio | categorization, indicators, impact map (local LLM, §5.1) |
| Panel (Dashboard + Cobrador) | `modulos/painel` | gateway requests, esteira trace, goals, deviations | detects deviations, drafts reminders |

### 5.1 Finances: market data

All market data comes from public sources, read by the backend (`modulos/financas/backend/src/finance/`)
and cached under the finances folder; the app only shows it. The analysis is an impartial second opinion:
buying is always the user's decision.

| Piece | Source | Where | Notes |
|---|---|---|---|
| Statements per year | CVM DFP (consolidated) | `cvm.statements`, `all_statements` (all companies, one read per file) | yearly series and quality checks use closed years only |
| Last 12 months | CVM ITR, latest quarter | `cvm.trailing`, `all_trailing`, `trailing_line` | closed year + year to date − same months last year; balance sheet and shares from the quarter; price multiples and fair price (Graham/Bazin) use it (`analysis.current_basis`) |
| Fractional tickers | — | `cvm.base_ticker` | `KLBN4F` → `KLBN4` in search, quotes and portfolio (positions merged) |
| Buy advice (2nd opinion) | portfolio + statements + quote | `analysis.buy_advice`, `portfolio` | average-price cuts (5/10/20%), max weight 25%; the user's questionnaire and price ceiling are shown apart (`sua_visao`), not mixed in |
| Sector ranking ("Oportunidades") | DFP + ITR + B3 quotes (10 min cache) | `sector_ranking` → `fundamentos_setores.json`, rebuilt daily in the background | top 10 per sector: score = 0.6 · checks note + 0.4 · discount to fair price (±50% cap); only tickers with ≥ R$ 1M/day traded |
| Impact map ("Impactos") | news search + CVM index + FII quarterly report | `impact_map`, `fii_links` → `mapas_impacto/{T}.json`, one per day | see below |
| Logos | brapi SVG | `logos` → `logos/{T}.png` (resvg-py, 128 px); no logo = `{T}.none`, retried after 7 days | the app cannot draw SVG (`flutter_svg` clashes with `xml` in agent_arquivos) |

Impact map:

- **The local LLM does the work.** Claude (`claude -p` on the worker) is called only when `quality_problem`
  flags the local answer: fewer than 3 links, 2 or more made-up tickers that are most of the tickers given,
  or under 30% of facts tied to a headline. Claude's map replaces the local one only if it is better;
  the map records `gerado_por` and `motivo_revisao`.
- The code checks what the LLM says: unknown tickers become plain names, and each fact points to a numbered
  headline or is marked "conferir" (general knowledge, to be checked).
- **REITs come from CVM, not from the LLM** (`fii_links`, quarterly REIT report `inf_trimestral_fii`, last
  quarter of each fund, listed funds only, up to 6): funds holding the company's shares or bonds (by
  issuer CNPJ, exact) and funds whose building or lease contract names the company (by name, marked to
  check; a one-word name counts only at the start of the building name or after a tenant word, so "Vale"
  does not hit "Shopping do Vale"). CRIs cannot be linked: the report names the securitizer, not the debtor.
  These nodes are added after the quality check and merged into a node the LLM already named.

Routes (`/api/financas`): `GET /carteira` (live quotes), `GET /mercado/setores`,
`GET /mercado/logo/{ticker}.png`, `GET|POST /mercado/mapa/{ticker}?provedor=local`; slow work runs as
background tasks polled at `GET /tarefas/{id}`. New dependency: `resvg-py` (deploy needs `uv sync`).

## 6. Repository layout

```
agent/
├── pyproject.toml · uv.lock      # uv workspace + ruff/mypy/pytest
├── pubspec.yaml · pubspec.lock   # Flutter pub workspace
├── plataforma/                   # common core, no domain rules
│   ├── backend/                  # FastAPI on the VPS (ex-llm_gateway/gateway; `backend` package)
│   ├── worker/                   # WS client on the GPU PC (ex-llm_gateway/worker)
│   ├── shared/                   # WS protocol and schemas (ex-llm_gateway/shared)
│   ├── app/                      # main Flutter app (web, Linux, Android): navigation between modules
│   ├── app_core/                 # shared Flutter package: Modulo, ApiCliente, Sondagem, theme
│   └── app_notas/                # reusable notes (editor, relations, analysis); backend in backend/notas
├── modulos/
│   ├── empreendimento/
│   │   ├── esteira/              # ex-esteira-dark: ./dark, panel + /api/v1 API, profiles, tests (own venv)
│   │   └── app/                  # Flutter screens: production, scripts, queue, machine, episode
│   ├── estudos/  saude/  rotinas/  design/  financas/  painel/
│   │   └── (each one)  backend/  worker/  app/   ← created when there is code
├── infra/
│   ├── docker/                   # compose, backend Dockerfile, nginx
│   └── scripts/                  # run_gateway / run_worker / llm_gateway (.sh and .ps1)
└── docs/
    ├── ARCHITECTURE.md
    └── gateway/                  # docs inherited from llm_gateway
```

Contracts between the platform and the modules:
- **Backend:** each `modulos/<m>/backend` is a uv workspace package (`agent-<m>`) that exposes an
  `APIRouter`; the platform mounts it at `/api/<m>`. A single Alembic migration, with one versions
  folder per module.
- **Worker:** each `modulos/<m>/worker` registers executors per job type (`<m>.<action>`); the platform
  worker receives the job over the WebSocket and dispatches it. For the esteira, the executor calls `./dark`.
- **App:** each `modulos/<m>/app` is a Flutter package (`agent_<m>`) that exports its routes; the platform
  app joins them all in a pub workspace.

## 7. Roadmap

| Phase | Delivery | Done when |
|---|---|---|
| **0a. Migration** ✅ | merge of `llm_gateway` with history; esteira in `modulos/empreendimento/esteira`; `AGENT_DATA`; uv workspace | 20 platform tests and 32 esteira tests passing; `./dark status` lists the episodes; FilmCraft opens the migrated projects |
| **Empreendimento app** ✅ | Flutter app (shell + `app_core` + Empreendimento screens) on top of the esteira JSON API | production, scripts, queue and machine with real data; web running |
| **0b. Bridge** | OllamaProvider; Postgres + Alembic (gateway stage 6); job messages | a chat from the phone is answered by the home GPU; `./dark all` triggered by the queue |
| 1. Routine | Kanban, timer, Cobrador, basic Dashboard in Flutter | real daily use |
| 2. Knowledge | vault index, backlinks, graph, RAG, languages | — |
| 3. Content on the platform | queue, status and human approval in Flutter; upload through the YouTube Data API | 5 channels publishing with human review |
| 4. Others | finances, health, whiteboard with S-Pen; visual editor in Flutter | — |

## 8. External constraints

- YouTube Data API: 10,000 units/day by default, and each upload costs about 1,600, which
  gives about 6 uploads/day; ask for a quota increase early.
- YouTube monetization policy against repetitive content: human review is mandatory.
- Openverse without a key: 200 searches/day.

## 9. Plugins

Goal: the platform knows no module by name. Each module (ours or a third party's) declares what it
provides, and the platform discovers, starts and mounts it. Status: **P1–P9 implemented** (2026-12-08).

Where it lives: contract `plataforma/shared/src/shared/plugins.py` (`Plugin`, `WorkerPlugin`, `Host`);
backend host `backend/plugins.py` (entry points `solumia.plugins`, hooks `provide`/`collect`: `period_data`,
`actions`, `tasks`, `alerts`, `note_types`); worker dispatch by `solumia.worker_plugins` in `ws_client.py`;
out-of-process runtime and Platform API `backend/plugin_runtime.py`; store `backend/plugin_store.py`
(`/api/plugins`, `official.json`, `enabled.json`, `plugins.lock` under `GATEWAY_PLUGINS_DIR`); app contract
`app_core/lib/src/plugin.dart` + `lib/plugin.dart` per package → `infra/scripts/plugins_app` →
`plataforma/app/lib/plugins.g.dart`; declarative UI `app_core/lib/src/ui_declarativa.dart`; Plugins screen
`plataforma/app/lib/plugins_tela.dart`; CLI `infra/scripts/solumia plugin ...`; SDK `sdk/`.

### 9.1 Two trust levels, one contract

| | First-party (`modulos/<m>/`, shipped with the platform) | Third-party (installed by the user) |
|---|---|---|
| Backend | in-process (Python entry point `solumia.plugins`) | separate process, any language, talks HTTP to the host |
| Worker tasks | in-process in the worker | subprocess started by the worker, with declared resources |
| App UI | native Dart, compiled in (generated `plugins.g.dart`) | declarative UI (JSON schema rendered by `app_core` widgets) |
| Access | Platform API (same as third-party, no shortcuts into `backend.*`) | Platform API, limited to the permissions accepted at install |

Both use the same manifest and the same Platform API, so a first-party module can move out of the
repository (and a third-party one can be adopted) without rewriting.

### 9.2 Manifest (`plugin.toml` at the plugin root)

```toml
id = "author.name"            # unique; first-party ones use "solumia.<m>"
name = "Health"
version = "1.2.0"             # semver of the plugin
platform_api = ">=1,<2"       # Platform API versions it supports
api_prefix = "/api/saude"     # first-party keep their current prefixes; third-party get /api/p/<id>
permissions = ["llm.chat", "notes.read:Saude/", "storage", "events.publish:health.*", "net:api.example.com"]

[backend]                     # third-party: command the host starts; first-party: entry point
command = ["python", "-m", "my_plugin.server"]

[worker]
tasks = ["myplugin.transcode"]
resources = ["gpu"]

[ui]
kind = "declarative"          # "native" only for plugins compiled into the app
```

### 9.3 Platform API (what the host offers plugins)

Versioned (`/plugin-api/v1`), the only door into the platform: `llm` (chat through the worker, honouring
the model lock), `notes` (vault read/write, scoped by folder), `storage` (own data dir under
`$AGENT_DATA/plugins/<id>/` and own key-value/tables; no direct Postgres access), `events`
(publish/subscribe between plugins), `worker` (submit tasks), `actions` (what the Panel chat can create)
and `period_data` (cross-module data, e.g. the health analysis). Plugins never import each other: they
talk through events and these hooks.

Third-party process: the host starts it with a local port and a **token scoped to its permissions**,
proxies `/api/p/<id>/*` to it and checks every Platform API call against the manifest. The SDK
(`solumia-plugin-sdk`, Python first) wraps this, and a template repository gives a working plugin.

### 9.4 Security

- Third-party code never runs inside the backend, worker or app processes.
- Permissions are shown and accepted at install; new permissions on update ask again.
- No access to secrets (`.env`, tokens of other plugins, Claude accounts); outbound network only to
  declared hosts (enforced when running in a container; declared-only otherwise).
- Install pins the version and checksum (`plugins.lock`); signing comes with the registry.

### 9.5 Plugins module (the store)

A platform module, **Plugins**, where the user browses, installs, updates, enables/disables and removes
both the **official** plugins (ours, today's modules) and the **community** ones. It is part of the core
(`plataforma/`, like Notes), not a plugin itself: it is what installs the others, so it cannot be
removed. In the app it shows up as one more module.

- **Catalogue**: reads one or more **indices** (git repositories with one entry per plugin: id, versions,
  archive URL, checksum, author, description, screenshots). Two built in: *official* and *community*;
  the user can add others. Official entries carry a "verified" badge.
- **Plugin page**: description, author, version, licence, permissions, changelog; install asks for consent
  to the permissions, and an update with new permissions asks again.
- **Installed**: list with available updates, enable/disable, per-plugin settings, remove (with the
  option of keeping its data under `$AGENT_DATA/plugins/<id>/`).
- **Developer**: install from a URL or a local folder, without an index.
- **Where it installs**: the backend part on the VPS; the worker part is sent as a job to the PC worker,
  which downloads and checks the same archive. The plugin is "installed" only when every part it
  declares is ready.
- **App UI**: the app already ships the native screens of every official plugin, hidden until the
  plugin is installed (installing an official one = downloading/enabling its backend and worker parts).
  Community plugins use the declarative UI, so the app never downloads code (also required by the store
  policies on Android/iOS).
- Same backend behind the screen and the CLI: `solumia plugin install|update|remove <id|url>`;
  `GET /api/plugins` tells the app which ones are on. Installed versions and checksums go to
  `plugins.lock`.

**First install**: only the core comes up (auth, worker bridge, LLM, settings, the notes/vault service
the Platform API depends on) and the **Plugins** module is the only screen. Every domain module,
official ones included (Health, Studies, Notes screen, Panel...), is installed from there.

### 9.6 Languages: Python, Flutter (Dart) and Kotlin

What can be downloaded at runtime and what must be compiled in:

| Language | Where it runs | Official plugin | Community plugin |
|---|---|---|---|
| Python | backend (VPS), worker (PC) | in-process, downloaded and installed | separate process (any language), downloaded |
| Dart/Flutter | app (phone, tablet, desktop) | native screens compiled into the app, shown once installed | **no Dart**: declarative UI only |
| Kotlin | Android shell (`plataforma/app/android`: platform channels such as usage and pro camera) | compiled into the app | **no Kotlin**: asks for the capability through a permission (e.g. `device.usage`, `camera.pro`) |
| Kotlin | companion apps (`modulos/saude/wear`, Wear OS) | separate APK, installed through the store/APK, not by the Plugins module | may declare a companion app; the Plugins module only links to it |

Consequences: device capabilities written in Kotlin live in the app shell and are exposed as
**platform capabilities** with permissions, never inside a plugin; a plugin's `plugin.toml` declares
`[companion]` apps so the Plugins module can show "install the watch app".

### 9.7 Developer library (`sdk/`)

Ready-made, tested features for people and LLMs to reuse, change and improve when writing plugins.
Published apart from the platform, versioned together with `platform_api`.

```
sdk/
  contracts/      single source (JSON Schema / OpenAPI): manifest, Platform API, events,
                  declarative UI, WebSocket tasks → generated code for the 3 languages
  python/         solumia-sdk: Platform API client, plugin server, worker tasks, features/
  dart/           solumia_ui: app_core widgets, declarative UI renderer, API client
  kotlin/         Android/Wear helpers: platform channels, sensors, phone↔watch data layer
  templates/      community plugin (Python + declarative UI), official plugin (Python + Dart [+ Kotlin])
  catalog/        one entry per feature (purpose, language, API, example) → CATALOG.md and llms.txt
```

- **Contracts first**: the three languages never hand-write the same type; they are generated from
  `sdk/contracts/` (Pydantic, Dart and Kotlin data classes) and a check fails when they drift.
- **Made for LLMs too**: every package has an `AGENTS.md`/`CLAUDE.md` with its map and rules, the
  catalogue gives a short index (`llms.txt`) so an agent finds a feature without reading the code,
  and each feature ships a minimal example and tests.
- **Where features come from**: extracted from the official modules (e.g. Claude Code runner, LLM chat
  through the worker, vault frontmatter, OFX/CSV import, schedulers) when a second plugin needs them;
  community contributions go through review and tests.

### 9.8 Order

| Step | Delivery | Done when |
|---|---|---|
| P1 | manifest + in-process contract + discovery loop, coexisting with the manual wiring | `rotinas` mounted only through the plugin loop |
| P2 | migrate the other first-party modules one at a time | `main.py`, `main.dart` and `ws_client.py` import no module by name |
| P3 | Platform API v1 + out-of-process runtime + permissions | a sample plugin outside the repo serves a route and calls `llm.chat` |
| P4 | declarative UI in `app_core` | the sample plugin shows a screen without rebuilding the app |
| P5 | Plugins module: official index, install/update/remove/enable (backend + worker), lock file | an official module is removed and reinstalled from the app |
| P6 | first install with only the Plugins module; official modules installed from it | a clean install has no domain module until one is installed |
| P7 | `sdk/`: contracts + codegen (Python, Dart, Kotlin), templates, catalogue | a plugin is built from a template using only `sdk/` |
| P8 | community index, install from URL | a third party publishes a plugin and it is installed from the app |
| P9 | signing, extra indices, community features in the catalogue | — |

State (2026-12-08):

- P1–P7 done with tests (`test_plugins`, `test_plugin_runtime`, `test_plugin_store`, `test_sdk_contracts`,
  `plugins_test.dart`, `ui_declarativa_test.dart`). Without `official.json` every official plugin stays on
  (installs from before the store); `solumia plugin init-clean` makes a clean install start empty.
  Disabling/removing an official plugin keeps its data and answers 404 on its routes.
- P8: install from URL (SHA-256 required), local folder and indices works; `solumia plugin pack` prints the
  archive, checksum and index entry. Still external: creating the official/community index repositories
  and setting `GATEWAY_PLUGINS_INDICE_*`.
- Not yet: community plugins with worker tasks (refused at install), outbound network enforcement
  (declared only, no container), Kotlin contract types are generated but not compiled here.
- P9: extra indices and **Ed25519 signing** (decided by the user, 2026-12-08; `cryptography`/pyca,
  `backend/plugin_signing.py`). An index may have a public key (`GATEWAY_PLUGINS_CHAVE_OFICIAL`,
  `GATEWAY_PLUGINS_CHAVE_COMUNIDADE`, or the key field of an added index); then its packages install
  only by URL with `assinatura` valid over the archive bytes, and the "verified" badge needs the official
  key. Keys: `solumia plugin keygen`; signing: `solumia plugin pack ... --key`. Updates from an index
  take its current entry (new URL, checksum, signature). Still external: the key pair of the official
  index and the index repositories.

Open: the project licence (it defines what third-party plugins may be licensed under).
