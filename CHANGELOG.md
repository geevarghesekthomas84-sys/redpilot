# Changelog

All notable changes to RedPilot are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [2.1.0]

### Added — three new security tools

- **XSStrike** (web XSS scanner) — wired into the recon toolkit as an opt-in,
  active stage: `redpilot toolkit <target> --xss` tests the pipeline's
  parameterised URLs for reflected/DOM XSS and emits typed findings. RedPilot
  resolves XSStrike from `PATH` (`xsstrike`), `XSSTRIKE_PATH`, or a managed git
  clone under `REDPILOT_TOOLS_DIR`.
- **garak** (NVIDIA LLM vulnerability scanner) — new `redpilot llmscan <model>`
  command (`redpilot/modules/aisec.py:LLMScanModule`). Probes an LLM / endpoint
  for jailbreaks, prompt injection and leakage; parses garak's JSONL report into
  findings (one per failing probe, severity by fail-rate). Defaults to a safe
  `test.*` generator; warns before touching a live model/endpoint.
- **SkillSpector** (NVIDIA AI-agent / MCP skill scanner) — new
  `redpilot skillscan <path|url>` command (`SkillScanModule`). Flags malicious
  patterns, prompt injection and supply-chain risks in a skill package;
  static-only (`--no-llm`) by default, `--use-llm` to opt in.
- **`redpilot tools`** now groups tools by **category** (recon / web / llm /
  ai-skill) and **`redpilot tools --install`** installs by method — Go
  (`go install`), PyPI (`pip`, for garak/skillspector), or git clone (XSStrike),
  not just Go.

> garak and SkillSpector target an AI model and a skill package, not a website,
> so they are standalone commands — deliberately **not** added to the web recon
> pipeline or the autonomous agent's fixed action set. Output parsing is
> best-effort and degrades gracefully when a tool is absent.

## [2.0.0]

### Changed — project renamed `spaf` → `redpilot` (RedPilot)

- **Package & CLI:** the PyPI package, the import package, and the command are
  now `redpilot` (`pip install redpilot`, `redpilot agent target.com`). The old
  `spaf` package/command are gone.
- **Environment variables:** the `SPAF_*` prefix is now `REDPILOT_*`
  (`REDPILOT_API_KEYS`, `REDPILOT_MOCK`, …). **Backward-compatible:** at startup
  RedPilot mirrors any still-set `SPAF_*` var onto the matching `REDPILOT_*` when
  the new one is unset, so existing `.env` files and deployments keep working.
- **Plugin entry-point group:** third-party scan modules now register under
  `redpilot.modules` (was `spaf.modules`).
- **Branding:** new RedPilot wordmark/hero, social preview, and docs throughout.
- The GitHub repository slug is unchanged, so existing links keep resolving.

> This is a hard rename published as a **new PyPI project** (`redpilot`); the old
> `spaf` project and its 1.x history remain as they were.

## [1.14.0]

### Added
- **Staged pipeline (`redpilot/pipeline/`)** — an explicit, ordered workflow:
  **discovery → validation → remediation → report**, with strict hand-offs so a
  stage receives only the previous stage's typed `StageResult` and cannot reach
  into another stage's internals. Each stage runs a fixed set of modules
  (discovery: recon/toolkit/crawl; validation: webscan/scan) through
  `run_module`, so scope, RBAC, audit, rate limiting, and mock mode all apply.
  Remediation enriches the consolidated findings with fix guidance (no target
  contact, inputs never mutated); report renders a JSON deliverable.
  - CLI: `redpilot pipeline <target>` (`--mock`, `--report-dir`, `--no-db`).
  - API: `POST /pipeline` (async job, operator role, scope-gated).
  - `StageResult` / `PipelineResult` added to the JSON-Schema export.

## [1.13.0]

### Added
- **Machine-readable result schema (`redpilot/service/schema.py`)** — JSON Schema for
  every result model (`Finding`, `ScanResult`, `AgentResult`, …) so downstream
  tooling validates RedPilot output instead of reverse-engineering it. Exposed via
  the `redpilot schema` CLI command (`--write <dir>`, `--model <name>`), an open
  `GET /schema` API endpoint, and checked-in schemas under `docs/schemas/`.
- **Architecture guide (`docs/ARCHITECTURE.md`)** — layering, request flow, the
  result contract, and the three extension seams (scan modules, AI providers,
  output consumers), plus the governance/safety seams.

## [1.12.0]

### Added — safety & hardening
- **Mock mode** (`REDPILOT_MOCK=1`, `--mock`, or `options.mock`) — the full
  discovery→findings pipeline runs with deterministic synthetic results and
  **no target is contacted**. Safe for development, demos, and CI.
- **Overly-broad-target rejection** (`redpilot/utils/validator.py`) — wildcards
  (`*`, `0.0.0.0/0`, `::/0`), bare TLDs, and CIDRs larger than `MAX_CIDR_HOSTS`
  (/16) are refused at the input boundary, independent of engagement scope, to
  prevent accidental or abusive mass scanning.
- **Input hardening** — API `ScanRequest`/`AgentRequest` validate module names,
  targets (via `validate_scan_target`), and cap free-text payloads
  (`validate_prompt_payload`); malformed/overly-broad input → `422`.
- **Rate limiting** (`redpilot/api/ratelimit.py`) — per-principal token bucket
  (`REDPILOT_RATE_LIMIT`/`REDPILOT_RATE_BURST`); excess requests → `429` and increment
  `redpilot_rate_limited_total`.
- **Output/command safety** (`redpilot/utils/safety.py`) — a destructive-command
  denylist (`is_dangerous_command`, `assert_safe_argv`) as defence-in-depth over
  the existing arg-list-only execution, and `sanitize_ai_text` to strip control
  characters, cap length, and defang prompt-injection markers in generated text.
- **Secret redaction in logs** (`redpilot/utils/logger.py`) — a logging filter scrubs
  API keys, tokens, `Authorization`/`Bearer`, and known key formats from every
  log sink.
- **Supply-chain CI** — `pip-audit` dependency CVE scan + a CycloneDX **SBOM**
  artifact, alongside the existing Trivy scans.
- **Threat model** — `docs/THREAT_MODEL.md`: assets, trust boundaries, the
  controls above, explicit non-goals, and a per-workflow risk classification.

## [1.11.0]

### Added
- **Multi-engagement workspaces + RBAC (`redpilot/workspaces/`)** — teams can run
  several concurrent engagements, isolated from each other, with role-based
  access control:
  - **Engagements** — each is an isolated workspace with its own scope file,
    audit trail, and report storage under `REDPILOT_ENGAGEMENTS_DIR`
    (`engagements/<id>/`). Work in one engagement cannot leak into another.
    Manage from the CLI (`redpilot engagements [--create …]`) or the API
    (`GET/POST /engagements`).
  - **Roles** — `viewer` (read-only), `operator` (+ launch scans / active agent
    runs), `lead` (+ manage scope, create engagements). Principals map API keys
    to a role and a set of allowed engagements via `REDPILOT_PRINCIPALS` /
    `REDPILOT_PRINCIPALS_FILE`. **Backwards-compatible:** with no principals
    configured, existing `REDPILOT_API_KEYS` act as all-access leads, so RBAC is
    strictly opt-in.
  - **Signed authorizations** — an engagement can carry a tamper-evident
    HMAC-signed record of the client's go-ahead (who authorized, scope hash,
    expiry), minted only with `REDPILOT_AUTH_SIGNING_KEY`. When a signing key is set,
    active runs on a persisted engagement require a valid, unexpired signature.
  - **Retention policies** — per-engagement `retention_days` with a `purge_expired`
    sweep over stored reports.
  - **API**: every request carries a principal (role) and an optional
    `X-Engagement` header selecting the workspace; `GET /whoami` reports identity;
    viewers get `403` on active endpoints, out-of-engagement access gets `403`,
    unknown engagements `404`.

## [1.10.0]

### Added
- **Observability + built-in web dashboard** —
  - **Prometheus metrics (`redpilot/api/metrics.py`, `GET /metrics`)** — a tiny,
    dependency-free counter registry rendered in Prometheus text format. Tracks
    `redpilot_scans_started/completed/failed_total{module}`,
    `redpilot_findings_total{severity}`, `redpilot_agent_runs_total{mode}`, and
    `redpilot_auth_failures_total`. Only aggregate labels (no target names), so the
    endpoint is safe to scrape without leaking engagement data. Left open (no key)
    for scrapers.
  - **Audit view (`GET /audit`)** — key-protected tail of the JSONL audit log for
    recent active actions.
  - **Web dashboard (`GET /` and `/dashboard`)** — a self-contained, vanilla-JS
    console (served from `redpilot/api/static/dashboard.html`) matching the CLI's
    amber/steel theme: API-key connect, status/scope/tools, a run panel
    (recon/toolkit/scan/webscan/crawl/agent with dry-run), a live WebSocket event
    log, a findings table, and the audit view.
  - Auth failures now increment `redpilot_auth_failures_total`.

## [1.9.0]

### Added
- **MCP client (`redpilot/mcp/client.py`, `redpilot mcp-tools`)** — RedPilot can now *consume*
  external MCP servers. Configure them in Claude-Desktop shape
  (`mcp_servers.json` / `REDPILOT_MCP_SERVERS`) and list/call their tools.
- **Plugin SDK (`redpilot/plugins/`, `redpilot plugins`)** — third parties add scan
  modules by subclassing `PluginModule` and advertising them via the
  `redpilot.modules` entry-point group (or the `@redpilot_module` decorator). Registered
  modules run through the CLI/service/API/MCP; they are deliberately **not**
  added to the autonomous agent's fixed action set.

## [1.8.0]

### Added
- **Secure deployment stack (`deploy/`)** — a hardened way to run the API:
  - **Caddy gateway** fronting the API with automatic TLS, security headers
    (HSTS, nosniff, DENY, no-referrer), a request-body cap, and opt-in blocks
    for **mTLS** and rate-limiting.
  - **Hardened API image** (`deploy/Dockerfile`): multi-stage wheel build,
    **non-root** user, **read-only** root FS with state confined to `/data`,
    `cap_drop: ALL`, `no-new-privileges`, resource limits, healthcheck.
  - **docker-compose** stack (gateway + API, optional Mongo via `--profile mongo`);
    only the gateway is network-exposed.
  - **`SECURITY_HARDENING.md`** — mTLS, rate-limiting, sops+age secrets, an
    authorized-egress note, and a pre-exposure checklist.
- **CI security scanning** (`.github/workflows/security.yml`) — Trivy over the
  filesystem (deps/secrets/misconfig) and the built API image, weekly + on PRs.

## [1.7.0]

### Added
- **AI orchestration layer (`redpilot/orchestration/`)** — the agent's planning and
  assessment now run through a shared orchestrator:
  - **Model router** — route tasks to specific models with fallbacks, config-driven
    (`REDPILOT_MODEL_PLAN` / `_ANALYZE` / `_CODEGEN` / `_DEFAULT`); unset = provider default.
  - **Response cache** — prompt→response cache (`logs/ai_cache.db`, `REDPILOT_CACHE=off`
    to disable) cuts cost/latency and makes runs replayable.
  - **Run budget** — bound calls/characters/time per run
    (`REDPILOT_BUDGET_CALLS` / `_CHARS` / `_SECONDS`) so an autonomous loop can't run away.
  - **Fallback chain** — on a provider/model error the next model in the chain is tried.
  - New `ai_orchestrator.complete(..., model=…)` for per-call model override.

## [1.6.0]

### Added
- **HTTP API (`redpilot serve`, `redpilot[api]` extra)** — FastAPI REST + WebSocket over
  the service layer. Async job model: `POST /scans` and `POST /agent` return a
  job id, progress streams over `WS /ws/jobs/{id}`, and `GET /jobs/{id}` returns
  the typed result. Plus `/scope`, `/tools`, `/scans/recent`, `/findings/{id}`,
  and OpenAPI docs at `/docs`. Secure by default: API-key auth on every endpoint
  except `/health` and `/version` (a key is generated and logged if none is set),
  and active scans are scope-gated (out-of-scope → 403). Binds `127.0.0.1` by
  default.

### Fixed
- `EventBus`: subscribing after `close()` no longer hangs (WebSocket connecting
  to a just-finished job).

## [1.5.0]

### Added
- **Service layer (`redpilot/service/`)** — a typed, UI-free facade (`RedPilotService`)
  with Pydantic models, an async `EventBus`, and an append-only **audit log** for
  every active action. Runs modules **headlessly** (no stdout) so it is safe
  under the MCP stdio transport; scope is enforced centrally.
- **MCP server (`redpilot mcp`, `redpilot[mcp]` extra)** — exposes RedPilot as MCP tools
  (`recon`, `toolkit`, `scan`, `webscan`, `crawl`, `agent_run`, `scope_show`,
  `scope_add`, `tools_status`) plus `redpilot://scope` / `redpilot://tools` resources and
  an `assess_target` prompt, over stdio for Claude Desktop and other MCP hosts.
  Safety: scope enforced inside every tool with no model-exposed bypass;
  `agent_run` is plan-only unless `dry_run=false`; no raw-command tool; output is
  shaped/capped for context. `pydantic>=2` added to core.

### Notes
- The MCP server is optional — install with `pip install "redpilot[mcp]"`.
- First slice of the v2 platform roadmap (`docs/ROADMAP_V2.md`).

> **1.5.0 is the first release since 1.1.0**, so it also ships everything from
> 1.2–1.4: the recon toolkit, engagement scope, the autonomous agent, the SQLite
> backend + redesigned setup, `--version`, and the premium CLI redesign.

## [1.4.0]

### Changed
- **Premium CLI redesign.** A single design system (`redpilot/utils/ui.py`): one
  signature accent (molten amber `#E0A82E`) on a steel monochrome base, with
  severity colors reserved strictly for findings. New one-line brand lockup
  (`◇ RedPilot · red-team automation · vX · ● status`) reused across commands, a
  single-tone amber wordmark, hairline tables, soft panels, and letter-spaced
  section rules. Banner, scan init/summary, AI-analysis panel, setup wizard,
  the agent plan/assessment, `redpilot tools`, and every module's results table now
  share the same look. Per-scan output shows only the compact lockup (the full
  wordmark is reserved for top-level commands).

## [1.3.0]

### Added
- **Autonomous agent (`redpilot agent <target>`)** — the configured AI plans an
  ordered sequence of RedPilot modules (recon → toolkit → webscan → crawl → scan),
  the agent runs them on the host, accumulates findings, and writes a single
  consolidated AI assessment. The AI only chooses *which* built-in modules run
  (never arbitrary commands). Flags: `--goal`, `--dry-run`, `--yes`,
  `--aggressive`, `--scope-file`/`--ignore-scope`, `--output`, `--no-ai`,
  `--no-db`. Active steps are scope-gated and require confirmation; `--no-ai`
  falls back to a default playbook.

## [1.2.0]

### Added
- **`--version` / `-V` flag** and the running version is now shown in the banner
  and the setup wizard header.
- **Redesigned `redpilot setup`** — a guided, sectioned wizard (AI → Database →
  Stealth) with styled panels and a configuration summary table.
- **Local database provisioning from setup** — SQLite is initialized in place
  (no server), and MongoDB can be auto-provisioned via Docker (`mongo:7`
  container), with an offer to fall back to SQLite if it can't be reached.

## [1.1.0]

### Added
- **SQLite storage backend** — a zero-setup offline fallback for MongoDB.
  Select it with `REDPILOT_DB_BACKEND=sqlite` (file path via `REDPILOT_SQLITE_PATH`);
  RedPilot then runs with no database server required. New `redpilot.database.sqlite`
  backend and a `redpilot.database` selector (`from redpilot.database import db`).
- **Expanded `redpilot setup` wizard** — now prompts for the LM Studio / Ollama
  server URL and model (blank = auto-detect), the database backend
  (mongodb/sqlite) with the matching settings, and the MongoDB database name.

### Fixed
- `.env` was discovered relative to the installed package instead of the
  directory `redpilot` is run from, so a project-local `.env` loaded inconsistently;
  it is now loaded from the current working directory (`find_dotenv(usecwd=True)`).

## [1.0.0]

### Added
- **PyPI release workflow** — pushing a `vX.Y.Z` tag builds and publishes to PyPI
  via Trusted Publishing (OIDC, no token secret). Enriched package metadata
  (authors, license, classifiers, URLs) for the PyPI listing.
- **nuclei URL-corpus chaining** — the toolkit now feeds crawled + historical
  URLs (in-scope only) into nuclei alongside probed hosts, with a new
  `--nuclei-dast` flag for fuzzing templates and a URL cap.
- **Structured reports** — HTML reports gain a severity-distribution chart, a
  per-module breakdown, and an optional embedded AI analysis (`redpilot report
  --with-ai`); JSON reports gain `summary`, `by_module`, and `ai_analysis`.
- **`redpilot tools --install`** — installs the Go-based recon suite via `go install`
  (with `--force` to reinstall all).
- Demo walkthrough script (`scripts/demo.sh`) + recording recipe (`docs/demo.md`)
  and a README demo section.

### Fixed
- **Security:** HTML reports interpolated attacker-controlled finding data
  (server headers, titles, URLs) into the page without escaping — an
  HTML/script-injection vector in generated reports. All fields are now escaped,
  and the AI markdown renderer escapes before formatting.

### Added (earlier this cycle)
- **External recon toolkit** (`redpilot toolkit`) — a chained pipeline wrapping
  `subfinder`, `assetfinder`, `dnsx`, `httpx`, `katana`, `hakrawler`,
  `waybackurls`, `gau`, `ffuf`, and `nuclei`. Each stage feeds the next and every
  binary is optional (missing tools are skipped gracefully).
- **`redpilot tools`** — shows install status and sources for the recon toolkit.
- **Engagement-scope enforcement** — the toolkit refuses out-of-scope entry
  targets and drops out-of-scope discovered hosts before any active stage
  (`--scope-file`, `--ignore-scope`). New reusable `redpilot/utils/scope.py`.
- Continuous integration (GitHub Actions): tests on Python 3.11/3.12, ruff lint,
  and a wheel build that verifies all subpackages are packaged.
- Project-health files: `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `CHANGELOG.md`,
  and GitHub issue/PR templates.
- Test suite expanded from 3 to 26 tests (scope, toolkit parsers, network args).

### Fixed
- **Security:** network scans invoked `nmap`/`rustscan` via a shell with the
  unvalidated target interpolated into the command string (shell-injection
  vector). Switched to argument-list `exec` and added target validation to
  `redpilot scan`.
- **CLI:** a duplicate `test-ai` command silently overrode the detailed
  health-check version; removed the duplicate.
- **Packaging:** added missing `__init__.py` files and switched to setuptools
  package discovery so wheel builds ship every subpackage (previously only the
  top-level package was included).
- **Dependencies:** added `beautifulsoup4` (imported by the crawler) to core
  dependencies; a PyPI install previously crashed on `redpilot crawl`. AI providers
  and Shodan are now optional extras (`ai`, `intel`).
- `.gitignore` no longer ignores the `redpilot/reports` package directory.
- Documented `SHODAN_API_KEY` and `NIST_API_KEY` in `.env.example`.
