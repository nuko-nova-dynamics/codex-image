# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.4.0] - 2026-12-15

### Added

- `SKILL.md` gains a "Write the prompt" section: intent, specificity policy, aspect ratio first, scene → subject → details → constraints, verbatim text, edit invariants, and labeled inputs. The prompt is the only control the ChatGPT backend applies, and the old skill said little about writing one.
- `references/prompting-cookbook.md` rewritten from OpenAI's GPT Image 2.6 prompting guide and the `imagegen` skill bundled with Codex 0.177: the labeled prompt schema, the 19-slug use-case taxonomy with a tip for each, generation templates that open with the shape (photo, product, UI, infographic, slide, ad, logo, comic, game asset, wireframe), edit recipes, and a consistency workflow across turns.
- JSON prompts: the cookbook shows the same spec as a JSON object (a character turnaround sheet, checked live), passed with `"$(cat prompt.json)"`, and `SKILL.md` says to write JSON whenever the user or project asks for it.
- `references/models.md` replaces `references/gpt-image-2.5.md`: the GPT Image 2, 2.5 and 2.6 lineup, deprecations, what this route reports, and how to read provenance.
- `--complexity {low,medium,high}`, sent as GPT Image 2.6's `complexity` field when given (also `CODEX_IMAGE_COMPLEXITY`). The ChatGPT backend ignores it; a proxy in front of the public API may apply it.
- Sidecars record the response's token `usage`. Output image tokens show the resolved quality (343 at `low`, 1372 at `medium`).
- `references/api-recipe.md` documents the sidecar fields, the 2026-12-15 response shape, and the public API fields this route does not use.

### Changed

- The sidecar's `image_model` and `--verbose` now show the model the response reports (`gpt-image-2-codex` on ChatGPT, checked 2026-12-15) instead of always null, and an explicit `--image-model` that the backend overrides prints a warning (an exact match or a dated snapshot such as `gpt-image-2-2026-04-21` counts as honored; `gpt-image-2-codex` does not).
- `--quality xhigh` and `--quality max` are sent unchanged instead of as `high`: GPT Image 2.5 and 2.6 accept them, and the ChatGPT backend ignores quality values it does not apply.
- `references/transparent-image-tips.md`: drops the "raise quality" escalation step (the backend ignores `quality`) and adds OpenAI's guidance: repeat the transparency request on edits, and only decoded alpha counts, not a drawn checkerboard.
- `SKILL.md`: an error-handling section (usage limits, `moderation_blocked`, edit timeouts); GIF and SVG listed as unavailable on this route (`GIF output is not enabled for this request`, checked live); the stale `gpt-image-1.5` note updated now that the model is shut down.

## [0.3.0] - 2026-11-06

### Changed

- Generation and edits now post to `<base>/images/generations` and `<base>/images/edits`, as Codex's built-in image tool has done since openai/codex #31596 (2026-07-09). The Codex Responses transport is removed: ChatGPT began failing it with `Complexity '<effort>' is not supported for this image model`, and CLIProxyAPI v8.0.58 rejects it (router-for-me/CLIProxyAPI#7309). See ADR-0002.
- Native transparency sends `background: "transparent"` plus the existing prompt sentence. `--background transparent` is now the same as `--transparent` instead of a passthrough of a rejected value.
- `--size` and `--quality` default to unset and are sent only when given. The ChatGPT backend picks both from the prompt; the script warns when the result differs. `xhigh` and `max` are sent as `high`.
- `--image-model` accepts any name and is sent only when given or on a proxy route, where the newest `gpt-image-*` model the proxy lists is used.
- `--format jpeg` is converted locally like `webp`, because the backend always returns PNG; both need Pillow and are checked before the paid call.
- Sidecars record `resolved_size`, and `response_id` now holds the per-image generation ID. `image_model` is null because the endpoint does not report it.
- `--quality high` no longer prints an advisory that the OAuth route caps quality to medium. That cap was not verified across models and plans; the sidecar now records the quality the response reports as `resolved_quality`.
- The `SKILL.md` description now lists only when to use the skill: generating or editing any image, follow-up edits, and transparent cutouts. What the skill does and how it bills moved out of the description, which stays loaded in every session.
- CI markdownlint now covers `AGENTS.md`, `CONTEXT.md`, and `docs/**/*.md` — 17 files instead of 14. The files added in 0.2.0 were only ever linted by hand.

### Removed

- The orchestrator: `--orchestrator` and `--effort` are hidden no-ops that print a warning, and `CODEX_IMAGE_ORCHESTRATOR` is ignored.
- `scripts/sse_parser.py` and the SSE fixtures.

### Added

- Requests follow Codex's own routing: the script reads `$CODEX_HOME/config.toml` over `/etc/codex/config.toml` and sends the model list request and the generation to a custom `model_provider`'s `base_url` with its key (no ChatGPT sign-in needed, so a proxy works), else to `openai_base_url`, else to chatgpt.com. `--whoami` reports the provider route.
- Experimental GPT Image 2.5 Sunburst/Flare requests via `--image-model`, plus `xhigh` and `max` quality requests. Codex Responses may override these values; existing default selection is preserved.
- Requested image model and resolved quality in sidecars, model mismatch warnings, and GPT Image 2.5 compatibility guidance backed by live subscription-endpoint probes.

### Fixed

- Every run failed with HTTP 400 after OpenAI retired GPT-5.5 from Codex with ChatGPT sign-in on 2026-10-14: the orchestrator was pinned to `gpt-5.5`, and `--orchestrator` only accepted three GPT-5.x models. The script now uses the model Codex treats as the account's default, from the live Codex model catalog or Codex's `models_cache.json`, and `--orchestrator` (or `CODEX_IMAGE_ORCHESTRATOR`) accepts any model name.
- The default orchestrator is now the newest Sol-tier model the route lists, not whichever model ranks first; Astra, the top tier, is never picked by default.
- When the model catalog request fails and no current cache exists, the error now names the cause (for example `HTTP 401`) and says `codex login` for an expired sign-in, instead of only suggesting `--orchestrator`.
- Smoke test: the chroma case used "a green leaf", whose output filename also matches step 5's `*green*.png` assertion, so the `--from-last` step could pass without producing anything. Renamed to "a maple leaf" (still a green-family keyword, so automatic key-colour selection is still exercised), and both transparency cases now assert `transparency_mode` from the sidecar rather than trusting filename globs.

## [0.2.0] - 2026-08-21

### Changed

- **`--transparent` now produces the model's own alpha channel instead of a chroma-keyed approximation.** Existing invocations are unchanged and keep working, but the artifact you get back is different and produced by a different mechanism. The request sends `background: "auto"` with a one-sentence transparency request appended to the prompt; the backend resolves `auto` to `transparent` and returns RGBA. `background: "transparent"` is never sent — it returns HTTP 400 on this transport. See [ADR-0001](docs/adr/0001-request-transparency-in-the-prompt.md).
- **`--transparent` no longer requires Pillow.** The native path writes the bytes the model returned. Pillow is still needed for `--format webp` and `--transparent-mode chroma`.
- **The prompt is no longer hijacked.** The old chroma template banned shadows, reflections, gradients and texture on the user's behalf. The native suffix bans nothing: ask for a drop shadow and it comes back rendered into the alpha, ask for in-image text and you get it.
- `--background` accepts `transparent` instead of rejecting it at parse time. It is passed through unchanged and the backend's real error is surfaced, rather than silently substituting a different value.
- `references/api-recipe.md` and `references/transparent-image-tips.md` rewritten around the actual mechanism. The previous "`background: transparent` is rejected, chroma-key replaces it" framing was literally true and badly misleading.

### Added

- `--transparent-mode {native,chroma}`, defaulting to `native`. The chroma path survives as an explicit fallback for subject classes native transparency is unverified on (hair, fur, smoke, glass, translucency). Passing `--bg-tool` implies chroma mode, so pre-0.2.0 invocations still route as before.
- Alpha verification after a transparent run. The primary signal is the backend's own resolved background mode, which is free and needs no imaging library — important, because the native path is stdlib-only and a Pillow-gated check would be silently absent on exactly the recommended configuration. A local alpha scan refines it when Pillow is present. A result with no usable alpha warns on stderr and still saves; the image is already paid for.
- Contradictory and impossible flag combinations are now rejected in preflight, before the paid request: `--transparent --format jpeg`, `--transparent --background transparent`, and `--bg-tool=adobe`. The last one previously spent a generation and then exited without saving anything.
- `--transparent-mode` and `--bg-tool` imply `--transparent`. Passing either alone used to be inert: it spent a generation, returned an opaque image, and warned about nothing.
- The resolved image model and background mode are recorded in the sidecar. This replaces a "gpt-image-2" claim the skill had been repeating across three files without ever observing it; the backend actually routes to `gpt-image-2-codex`, which is why the transparent parameter is refused.
- `CONTEXT.md` glossary and `docs/adr/`. The glossary names the three transports that reach OpenAI image models, which is the distinction that makes this whole area confusing.

### Fixed

- Image results are accepted from `response.output_item.done` regardless of `status`. This backend emits the finished image while still reporting `status: "generating"`, and its `response.completed.output` arrives empty, so every successful generation was silently falling through to the last-resort partial frame. Both observed cases happened to be byte-identical, but a stale partial would have saved the wrong image.

## [0.1.5] - 2026-07-21

### Added

- `--edge-contract` and `--edge-feather` flags pass through to the bundled chroma-removal helper, enabling the standard fringe-fix retry (`--edge-contract 1`) and edge softening without leaving the CLI. Verified live against the backend.
- SKILL.md: post-generation validation loop (view the image, check subject/text/constraints, iterate one targeted change), non-destructive save policy (project-bound assets moved into the workspace; versioned siblings instead of overwrites), and reference-vs-edit intent labeling for multi-image inputs.

### Changed

- `references/prompting-cookbook.md` expanded with a prompt-specificity policy (when to augment vs normalize), composition/people guidance, ad-creative template, and per-template tips — adapted from the openai/codex imagegen skill (Apache-2.0), which this skill's chroma helper already comes from.
- `references/transparent-image-tips.md` now includes the full clean-keying prompt shape, an edge-refinement decision ladder, and notes `gpt-image-1.5 --background transparent` (API-key route) as the true-native-transparency fallback.

## [0.1.4] - 2026-07-21

### Added

- skills.sh distribution: install with `npx skills add nuko-nova-dynamics/codex-image` (or `-g` for global) into any of the 70+ agents the [skills CLI](https://github.com/vercel-labs/skills) supports.
- SKILL.md now states the exact command an agent should execute (`scripts/generate.sh` relative to the skill's base directory), valid for both symlinked and copied installs.

### Changed

- README install section leads with the skills.sh CLI; the "Other CLIs (untested)" section is replaced by skills.sh-managed placement notes.
- SECURITY.md vulnerability contact moved from a personal email address to GitHub private vulnerability reporting; the path-traversal claim narrowed to what the code actually resolves (input refs).
- SKILL.md rewritten for cross-agent distribution: broader trigger description, `--from-last` documented as the preferred continuation path, Pillow prerequisite stated, Adobe MCP tool discovered by name pattern instead of a hardcoded Claude-specific id, quality/cost guardrails aligned with the OAuth medium cap, slash-command syntax marked host-dependent.
- `generate.py` chroma subprocess now uses `sys.executable` instead of a hardcoded `python3`, and its `--bg-tool=adobe` error message is agent-neutral.
- Repository history squashed for the public release (prior private history referenced local filesystem paths). Release history before 0.1.4 is preserved in this changelog.

### Fixed

- **Input-reference cap raised 5 → 16**, the documented gpt-image-2 edit limit (per the official OpenAI image-edit types), confirmed against the live backend with a 6-reference edit. Enforced consistently in `api_client.py`, `generate.py`, docs, and boundary tests.
- **Empty-stream retry no longer drops edit references.** Previously a stream with no image was retried once with `--input` references removed, silently turning an edit into an unrelated fresh generation; edits now fail cleanly instead. (Reference-free generations keep the single retry.)
- **Partial-image fallback gated on stream integrity**: a `partial_image` frame is only accepted as the result when the stream terminated normally with `response.completed`; truncated streams now error instead of saving a preview.
- Broader token redaction (case-insensitive keys, `key=value` and single-quoted encodings, bare JWTs, recursive dict redaction), redacted `AuthFile` repr, and `--verbose` server-derived strings routed through the redactor.
- `Retry-After` honored on retryable HTTP errors; DNS/connection/timeout failures produce clean redacted errors instead of raw tracebacks.
- Codex CLI version detection now fails closed with an actionable error instead of impersonating a stale hardcoded version when `codex --version` is unavailable.
- Bundled `remove_chroma_key.py` now ships with the full Apache-2.0 license text (`LICENSES/Apache-2.0.txt`) and an SPDX provenance header, as its license requires.
- `references/transparent-image-tips.md` no longer presents the internal `--despill` option as a user-facing flag.
- `references/api-recipe.md` explains the orchestrator-vs-image-model naming (`gpt-5.5` on the wire, `gpt-image-2` doing the image) and how `--format webp` really works (PNG on the wire, local Pillow conversion).
- README env-var list now matches the five vars `generate.py` actually reads; bug-report template no longer references a `.captures/` dir that was never implemented.

## [0.1.3] - 2026-05-04

### Removed

- `docs/design.md` and `docs/plan.md` — internal process artifacts from the brainstorm/plan/build cycle. The implementation, `SKILL.md`, `references/`, and the test suite are the contract going forward.

### Fixed

- Scrubbed personal absolute paths (`/Users/.../sandbox/codex-research/...`) from `README.md` that referenced internal-only research output. Public-facing docs no longer leak local filesystem layout.
- `README.md`, `CONTRIBUTING.md`, and the `.github/` templates updated to point at the surviving in-repo references (`SKILL.md`, `references/`, `tests/`) instead of the now-deleted `docs/`.

## [0.1.2] - 2026-05-04

### Fixed

- `--whoami` token expiry now reads from `access_token` (the credential the API actually validates), not `id_token` (which can rotate independently).
- CI markdownlint failures: blank lines around headings/lists in CHANGELOG, top-level heading in PR template.

### CI

- Bumped `actions/checkout` to v5 and `actions/setup-python` to v6 (Node.js 20 deprecation).
- markdownlint MD024 set to `siblings_only` to allow standard Keep-a-Changelog repeated `### Added` / `### Fixed` headings.

## [0.1.1] - 2026-05-04

### Fixed

- Sidecar metadata now stores the user's original `--input` ref (path/URL) instead of the expanded data URL — prevents `last.json` and per-image `.json` files from bloating with base64 image content.
- `--transparent + --format jpeg` is now rejected before the API call (was rejected after a paid POST).
- Empty-SSE retry on the second call now goes through the normal HTTP error handler (401/429/network produce a clean error, not a raw exception).
- `pick_key_color` now picks a candidate that conflicts with NEITHER green nor magenta when both are mentioned (was picking magenta on conflict).
- SSE idle timeout is 300s per spec (was 360s); `TimeoutError` is no longer retried.

### Documentation

- README Status section updated to reflect the v0.1.0 release.
- SECURITY.md: removed false claim about MD5 verification of the bundled chroma-key script; integrity is enforced by git history.
- SKILL.md: Adobe MCP dispatch now has explicit two-step instructions ("`--bg-tool=none` first, then call MCP").

## [0.1.0] - 2026-05-04

### Added

- `/codex-image <prompt>` slash command via SKILL.md
- All seven `gpt-image-2` resolutions plus custom `WxH`
- Output formats: PNG, JPEG (server `output_compression`), WebP (local Pillow conversion)
- `--input <path|url|data:>` for edit mode (up to 5 references)
- `--from-last` for multi-turn continuation
- `--transparent` with bundled `remove_chroma_key.py` (chroma fallback) and Adobe MCP dispatch (Claude-orchestrated)
- `--whoami` and first-use account banner (6h TTL, resets on workspace change)
- `--verbose` mode with token redaction guarantees
- Read-only auth from discovery chain (`$CODEX_HOME` → `$CHATGPT_LOCAL_HOME` → `~/.codex` → `~/.chatgpt-local`)
- Per-image sidecar JSON + `~/.codex-image/last.json` pointer
- Retry on 5xx + network with exponential backoff + jitter
- Empty-SSE recovery: drop refs and retry once
- `references/api-recipe.md`, `prompting-cookbook.md`, `transparent-image-tips.md`
- Security: auth.json permission warning, `set -x` ban scan, HTTP-error body redaction
- CI lint workflow (shellcheck + ruff + markdownlint)
- `tests/smoke.sh` end-to-end smoke test against real Codex auth

### Fixed

- Plain `--format webp` (without `--transparent`) no longer applies the
  chroma-key prompt suffix or prints the transparency workaround warning
  (regression caught by smoke run; covered by
  `test_plain_webp_does_not_apply_chroma_key`).

[0.3.0]: https://github.com/nuko-nova-dynamics/codex-image/compare/v0.1.5...v0.3.0
[0.1.5]: https://github.com/nuko-nova-dynamics/codex-image/releases/tag/v0.1.5
[0.1.4]: https://github.com/nuko-nova-dynamics/codex-image/releases/tag/v0.1.4
