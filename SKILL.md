---
name: codex-image
description: "Use when the user asks to generate or edit an image of any kind, whatever it is for: a logo, icon, photo, illustration, mockup, texture, or reference picture. Also use for follow-up edits to the last image, such as \"make it darker\" or \"remove the background\", and for transparent PNG cutouts."
license: MIT
metadata:
  author: nuko-nova-dynamics
  version: "0.4.0"
---

# codex-image

Generate and edit images with GPT Image via the user's ChatGPT subscription. The script calls the Images endpoints (`images/generations`, `images/edits`) the same way Codex's built-in image tool does, on whatever route Codex's own config uses: chatgpt.com, a relay, or a proxy. Output lands in `./generated_images/` (or `--out-dir` / `--out`), with a JSON sidecar next to each image.

## How to run

Everything goes through one script. Resolve the absolute directory containing this SKILL.md (your harness announces it when the skill loads; below it's written `<skill-dir>`), then:

```bash
bash "<skill-dir>/scripts/generate.sh" "<prompt>" [flags]
```

Always call it by that absolute path: your working directory is the user's project, and the skill's install location varies by agent (`~/.claude/skills/`, `~/.agents/skills/`, `~/.opencode/skills/`, a project-local `.claude/skills/`, …).

Requirements the script checks for you:

- `python3` ≥ 3.10 on PATH (3.11+ when a Codex `config.toml` exists). Stdlib only otherwise.
- **Pillow, only for `--format jpeg`, `--format webp` and `--transparent-mode chroma`.** The backend always returns PNG, so other formats are converted locally. Those runs fail before the paid call with the install command (`python3 -m pip install 'Pillow>=10'`). Plain `--transparent` needs no Pillow. Mention this prerequisite before first use.
- Codex CLI signed in. If it isn't, the script exits with `Run: codex login`: relay that to the user and leave auth to them.

`bash "<skill-dir>/scripts/generate.sh" --help` prints the full flag surface; consult it before improvising flags. Where the host agent supports typed slash commands, `/codex-image "<prompt>" --flags` is user-facing shorthand for exactly this script call.

The script is mechanical: it does no semantic routing. Prompt writing, continuation handling, batch decisions and background-removal dispatch are YOUR job, based on the conversation.

## Write the prompt

The prompt is the only control the ChatGPT backend applies: it picks size, quality and model from the text (next section). So every requirement goes into the prompt.

1. **Decide the intent.** New image, edit of an existing image, or a new image guided by references (see Continuation handling).
2. **Match the specificity.** A specific, detailed request gets normalized into a clean spec with nothing added. A generic one gets only the detail that materially improves it: framing, intended use, polish level, scene concreteness. Keep the user's subject, cast, brands and copy exactly as given; add no characters, props, slogans, palettes or story beats they did not imply.
3. **Put the shape first.** Open with the aspect ratio and use: "Square 1:1 app icon …", "Wide 16:9 landing-page hero …", "Tall vertical 9:16 phone wallpaper …".
4. **Order the rest** scene → subject → key details → constraints. One to three clear sentences carry a simple request. For a complex one, use short labeled lines (`Use case:`, `Subject:`, `Composition/framing:`, `Text (verbatim):`, `Constraints:` …) or the same fields as a JSON object, passed with `"$(cat prompt.json)"`. When the user or the project asks for JSON prompts, always write JSON. The schema, a JSON example and per-use-case templates are in `references/prompting-cookbook.md`.
5. **Quote exact text.** Put required words in quotes, say where and how they appear ("exactly once, centered in the top third, bold white sans-serif"), spell unusual names letter by letter, and ask for no extra text.
6. **For edits, name the change and the invariants:** "Change only X. Keep Y, Z unchanged." Repeat the invariants on every follow-up.
7. **Label every input image** by index and role: `Image 1: edit target. Image 2: style reference.`

Describe light, materials and framing concretely ("soft window light from the left, matte ceramic, eye-level medium close-up") instead of mood words ("beautiful", "stunning").

## What the backend controls

On the ChatGPT route the backend chooses size, quality and image model from the prompt. Checked live on 2026-12-15:

- **Size** follows the prompt: "Square 1:1 …" returned `1254x1254`, "Tall vertical 9:16 …" `941x1672`, a prompt with no shape `1536x1024`. `--size` is sent but ignored, even an invalid value.
- **Quality** follows the content: simple scenes come back `low`, transparent subjects and dense text `medium`. `--quality` (including `xhigh` and `max`) and `--complexity` are sent but ignored.
- **Model:** the response reports `gpt-image-2-codex` whatever `--image-model` says, and the script warns when an explicit choice was overridden. That is a label, not proof of the weights: OpenAI says Images 2.5 and 2.6 reached Codex. Call it "the model the backend reports", never "GPT Image 2". Leave `--image-model` out; on a proxy route the script sends the newest `gpt-image-*` model the proxy lists, which the proxy needs for routing.

The sidecar records what came back: `image_model`, `resolved_size`, `resolved_quality`, `resolved_background` and token `usage`. Read those before you claim a size, quality or model. `--size`, `--quality` and `--complexity` matter only on a proxy that forwards to the public API. `--orchestrator` and `--effort` are deprecated no-ops. Details: `references/api-recipe.md` and `references/models.md`.

## Continuation handling

When the request modifies the image generated in the immediately-preceding turn ("make it darker", "now add a hat", "more contrast"), pass `--from-last`. The script reuses the last generation (tracked in `~/.codex-image/last.json`), so you don't have to recover the path from the transcript.

For edits to an explicit file or an older generation, pass `--input <path|url>` instead (repeatable; max 16 references combined with `--from-last`).

When the request is a fresh subject, even if phrased "now make…", pass neither and generate from scratch. If you guess wrong and the user says "no, I meant a new one", re-run without references.

Images the user provides only for style, composition, or mood are **references for a generation, not edit targets**: pass them via `--input` but phrase the prompt as a new image ("in the style of Image 2").

## After generating: look, then report

Before telling the user you're done, view the saved image file and check it against the request:

- Every word legible and exactly as requested; labels and relationships correct in diagrams.
- Subject, composition and every stated constraint present; identities, product shapes and labels intact.
- For an edit, only the requested change happened.
- For transparency, the file actually carries transparent pixels.

If something is off, iterate with ONE targeted change (via `--from-last`), re-stating the invariants that must not drift. Report only paths you have looked at.

Saving discipline: output defaults to `./generated_images/`. If the image is destined for the user's project, copy or move it to its real place (and update any code that references it) so no project asset lives only in the scratch dir. To change an existing asset the user didn't ask to replace, write a versioned sibling (`hero-v2.png`).

## Transparent images

When the user wants a transparent background, add `--transparent`. No Pillow, no post-processing step for you to orchestrate.

The script sends `background: "transparent"` and appends one sentence to the prompt, and the backend returns RGBA. OpenAI's own guide asks for both halves, and the sentence does most of the work: the parameter alone returned an alpha channel with almost no fully transparent pixels (`docs/adr/0002-use-the-images-api.md`). `--background transparent` is the same as `--transparent`. The older advice that native transparency needs `gpt-image-1.5` or an `OPENAI_API_KEY` does not apply here, and OpenAI has since shut that model down.

Two things to get right when you write the prompt:

- **Describe the subject, not a scene.** Prompt beats parameter. "A mug on a wooden table in a sunlit studio" may render that studio instead of isolating the mug. Name the subject and its material; leave the surroundings out.
- **Leave the user's art direction alone.** The suffix forbids nothing. If the user asked for a drop shadow, it comes back rendered into the alpha and composites correctly.

After generating, view the file and check the alpha arrived. The script warns on stderr when the result has no alpha or is fully opaque; treat that as a signal to re-run with ONE targeted change, usually removing scene language. On a follow-up edit of a transparent image, say "keep the transparent background" again.

**Fallback ladder**, only when native disappoints (verified on opaque subjects; hair, glass, smoke and translucency are untested):

| Escalation | Action |
| --- | --- |
| Re-prompt | Strip scene/backdrop language, name the subject alone |
| Chroma | `--transparent-mode chroma` (needs Pillow): you control the key plate |
| Adobe MCP | `--transparent-mode chroma --bg-tool=none`, then call whatever Adobe background-removal tool this session exposes (look for an MCP tool whose name contains `remove_background`) and overwrite the file with the alpha result. Best option for translucency |

Chroma edge repair: thin fringe → `--edge-contract 1`; stair-stepped edges on matte subjects → `--edge-feather 0.25`. Deeper failure modes: `references/transparent-image-tips.md`.

## Cost, time and errors

- Generations count against the user's ChatGPT plan (the shared Chat and Codex allowance). A simple image takes 10 to 30 s; an edit with a reference about 45 s.
- Before generating more than 3 images for a single request, confirm with the user. "Many" / "a whole set" → pick a sensible default (4), one call per distinct asset, and offer to continue.
- HTTP 429 or a usage-limit error: stop immediately and tell the user; do not retry.
- `moderation_blocked` or another content refusal: tell the user what was refused. Rephrase only when the request itself is fine and the wording tripped the filter; never resend the same prompt.
- An edit that times out: re-run it once. If it fails again, report it; edits with references have been timing out for some Codex users since 2026-11-27 (openai/codex#64439).

## Common workflows

```bash
# Single generation, shape in the prompt
bash "<skill-dir>/scripts/generate.sh" "Wide 16:9 photo of a yellow taxi at night in rain, neon reflections on wet asphalt"

# Continuation of the prior generation
bash "<skill-dir>/scripts/generate.sh" "Add steam rising from the manhole. Keep everything else unchanged." --from-last

# Edit an explicit image
bash "<skill-dir>/scripts/generate.sh" "Change only the mug color to cobalt blue; keep the backdrop and lighting unchanged" --input ./mug.png

# Transparent background (native alpha from the model; no Pillow)
bash "<skill-dir>/scripts/generate.sh" "a matte white ceramic coffee mug with a soft drop shadow" --transparent

# Chroma fallback, when native disappoints (needs Pillow)
bash "<skill-dir>/scripts/generate.sh" "a glass jar" --transparent --transparent-mode chroma

# Check what the backend chose (model, size, quality, tokens)
bash "<skill-dir>/scripts/generate.sh" "Square 1:1 app icon of a paper plane" --verbose
```

## Token redaction (security)

NEVER print or log the user's `access_token`, `id_token`, `refresh_token`, or any `Authorization: Bearer ...` header. The skill's Python modules redact automatically; keep it that way by leaving `~/.codex/auth.json` unread and tokens out of error messages.

## What this skill makes

Raster PNG (or locally converted JPEG and WebP), one image per call. For other requests:

- Vector art, SVG, ASCII art or LaTeX diagrams → a dedicated vector or diagram tool. The public API's SVG output is not available on this route: the backend returns PNG.
- Animated GIFs → tell the user this route refuses them (`GIF output is not enabled for this request`, checked 2026-12-15).
- A different model or product named by the user (DALL-E, Stable Diffusion, Midjourney, an API-key route) → defer to that.
- Matching an existing SVG icon set or logo system in the repo → edit those files directly.

For production logo/brand work, do invoke, and set expectations: generate explorations and refine with single-change `--from-last` iterations; the result is raster and needs vectorizing for real brand use (templates in `references/prompting-cookbook.md`).

## References

When you need more depth, read from `<skill-dir>/references/`:

- `prompting-cookbook.md`: the labeled prompt schema, use-case templates (photo, product, UI, infographic, slide, logo, comic, game asset), edit recipes, and multi-turn consistency
- `api-recipe.md`: endpoints per route, request and response JSON, the sidecar fields, and what the backend honors
- `models.md`: GPT Image models (2, 2.5, 2.6), what the Codex route actually uses, and deprecation dates
- `transparent-image-tips.md`: how native transparency works, when it struggles, and the chroma fallback

Repo-level context: `CONTEXT.md` (glossary, including the transports) and `docs/adr/` (why the skill uses the Images endpoints, and why transparency still needs the prompt sentence).
