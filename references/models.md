# GPT Image models and the Codex route

Read 2026-12-15 from OpenAI's [model pages](https://developers.openai.com/api/docs/models/gpt-image-2.6-flare), [changelog](https://developers.openai.com/api/docs/changelog) and [deprecations](https://developers.openai.com/api/docs/deprecations), plus live probes of this skill's route.

## What this route uses

On the ChatGPT route the backend picks the model. Every response on 2026-12-15 reported `"model": "gpt-image-2-codex"`, including requests that named `gpt-image-2.6-sunburst`, `gpt-image-2.5-flare` or a made-up ID. Codex's own built-in tool sends `model: "gpt-image-2"` (`IMAGE_MODEL` in `codex-rs/ext/image-generation/src/tool.rs`, unchanged in 0.178.0) and has no model selector.

OpenAI's announcements say Images 2.5 (2026-09-08) and Images 2.6 (2026-11-04) reached ChatGPT and Codex. No response, header or doc ties a subscription request to a specific 2.5 or 2.6 API model, and Codex's docs still name `gpt-image-2`. Treat `gpt-image-2-codex` as a label: it is what the backend reports, not proof of which weights ran. openai/codex#59890 and #43965 track requests to expose or select the model.

So in prose, quote the sidecar's `image_model` as the label the backend reports, not as the model version (don't tell the user the image is GPT Image 2), and don't promise a 2.5 or 2.6 feature the route does not offer (see `api-recipe.md`: `size`, `quality`, `complexity`, SVG and GIF all have no effect here).

On a proxy route the script sends the newest `gpt-image-*` model the proxy lists under `/models` (or `--image-model`), and the proxy's response `model` is what ran.

## Public API models

| Model ID | Status | Positioning (OpenAI) | Notes |
| --- | --- | --- | --- |
| `gpt-image-2.6-sunburst` | Latest (released 2026-11) | Detailed visual work and precise edits | Adds `complexity`, markup-guided edits, SVG and animated GIF output. |
| `gpt-image-2.6-flare` | Latest (released 2026-11) | Fast iteration | Same features as Sunburst; smaller and faster. |
| `gpt-image-2.5-sunburst` | Active (2026-09-08) | Editing precision | |
| `gpt-image-2.5-flare` | Active (2026-09-08) | Fast everyday generation | |
| `gpt-image-2` | Deprecated (notice 2026-11-10) | | Snapshot `gpt-image-2-2026-04-21`. Replacement: 2.6 Sunburst or Flare. OpenAI gives image models at least 3 months' notice. |
| `gpt-image-1.5`, `gpt-image-1-mini`, `chatgpt-image-latest`, `gpt-image-1` | Shut down | | Listed under past deprecations. |

Shared by 2.5 and 2.6 on the public API:

- `quality`: `low`, `medium`, `high`, `xhigh`, `max`, `auto`. `complexity` (2.6 only): `low`, `medium`, `high`, default `high`.
- Custom `size`: both edges multiples of 16, aspect ratio between 1:3 and 3:1 (2.6 prompting guide). Codex's `imagegen` skill adds, for `gpt-image-2`: longest edge at most 3840 px, 655,360 to 8,294,400 pixels. Standard sizes `1024x1024`, `1536x1024`, `1024x1536`.
- Transparency with PNG or WebP (and SVG on 2.6); never JPEG.
- Up to 16 input images on edits; omit `input_fidelity` (always high fidelity).
- Price per 1M tokens (2.6 Flare page): image output $30, image input $8 (cached $2), text input $5 (cached $1.25). Subscription use is billed to the ChatGPT plan instead.

OpenAI's model-choice rule: start with Flare when response time matters most, Sunburst when detail, layout or edit accuracy must be right.

## Reading the model off a file

The sidecar's `image_model` is the response's `model` field. Generated PNGs also carry C2PA provenance in a `caBX` chunk; Pillow's `info` and EXIF dictionaries do not show it. With ExifTool:

```bash
exiftool -s -ActionsSoftwareAgentName -ActionsSoftwareAgentVersion image.png
```

Skill outputs checked in 2026-09 reported `gpt-image` / `2.0`, and so did an example image in OpenAI's own Images 2.5 announcement. The provenance tag therefore does not distinguish 2.0 from 2.5 or 2.6 either. ExifTool reads the assertions without validating their signatures.

## History on this route

- **2026-08 to 2026-11, Codex Responses transport (removed in 0.3.0):** the hosted tool reported `gpt-image-2-codex`. Requests for `gpt-image-2.5-flare` and `gpt-image-2.5-sunburst` (2026-09-08), and for `gpt-image-1.5`, `gpt-image-1` and `gpt-image-1-mini` (2026-08-21), all came back as `gpt-image-2-codex`.
- **2026-11-06, Images endpoints:** the response carried no `model` field.
- **2026-12-15:** the response carries `model: "gpt-image-2-codex"` and ignores the requested model.
