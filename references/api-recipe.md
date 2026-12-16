# API recipe: the Images API on the Codex route

The skill calls the same endpoints Codex's built-in image tool calls: `<base>/images/generations` and `<base>/images/edits`. openai/codex [#31596](https://github.com/openai/codex/pull/31596) (2026-07-09) made that function tool, `image_gen.imagegen`, the default. No chat model is involved. Checked against openai/codex `rust-v0.178.0` and live on 2026-12-15.

`<base>` is wherever Codex's config sends Codex:

| Route | Base | Generation URL |
| --- | --- | --- |
| ChatGPT sign-in | `https://chatgpt.com/backend-api/codex` | `…/backend-api/codex/images/generations` |
| `openai_base_url` relay | the relay URL, for example `http://127.0.0.1:8318/backend-api/codex` | `…/images/generations` |
| Custom `model_provider` (a proxy) | the provider's `base_url`, for example `http://host:8317/v1` | `…/v1/images/generations` |

## Headers (ChatGPT route)

```text
Authorization: Bearer <tokens.access_token from ~/.codex/auth.json>
ChatGPT-Account-ID: <tokens.account_id>
Content-Type: application/json
Accept: application/json
originator: codex_cli_rs
User-Agent: codex_cli_rs/<installed codex --version>
version: <installed codex --version>
```

A provider route sends `Authorization: Bearer <provider key>` plus the provider's configured headers and query parameters.

Codex itself also sends `x-codex-image-turn-id: <turn id>` and, inside a session, `x-codex-turn-metadata`. The backend does not require either for a plain generation.

## Request bodies

What the script sends. Fields in brackets are sent only when the flag is given (or, for `model`, on a proxy route).

```json
{
  "prompt": "<prompt, plus the transparency sentence with --transparent>",
  "background": "opaque | auto | transparent",
  "[model]": "<--image-model, or the newest gpt-image-* a proxy lists>",
  "[size]": "<--size>",
  "[quality]": "low | medium | high | auto | xhigh | max",
  "[complexity]": "low | medium | high",
  "[moderation]": "low"
}
```

An edit (`images/edits`) adds the input images, required there (`400 missing_required_parameter` without them):

```json
{
  "prompt": "…",
  "background": "opaque",
  "images": [{"image_url": "data:image/png;base64,..."}]
}
```

The skill sends every reference as a data URL, up to 16. Codex sends the same `{"image_url": …}` items (and `{"file_id": …}` for images already uploaded in the conversation), caps its tool at 5, and always sends `model: "gpt-image-2"`, `quality: "auto"`, `size: "auto"`, with `background` set to `transparent` or `opaque`.

## Response

A live response from 2026-12-15 (ChatGPT route, simple prompt, base64 shortened):

```json
{
  "created": 1797378150,
  "background": "opaque",
  "data": [{"b64_json": "<PNG>", "generation_id": "f6e38248-…"}],
  "model": "gpt-image-2-codex",
  "output_format": "png",
  "quality": "low",
  "safety_identifier": null,
  "size": "1536x1024",
  "usage": {
    "input_tokens": 9,
    "input_tokens_details": {"image_tokens": 0, "text_tokens": 9},
    "output_tokens": 343,
    "output_tokens_details": {"image_tokens": 343, "text_tokens": 0},
    "total_tokens": 352
  }
}
```

- `model` names the model that rendered the image. Responses before 2026-12 left it out.
- `usage.output_tokens_details.image_tokens` tracks the resolved quality and size: 343 at `low` 1536x1024, 515 at `low` 1254x1254, 1372 at `medium` 1536x1024. Reference images count as input image tokens (1521 for one 1254x1254 reference).
- `data[0].image_metadata` (an object) may appear; Codex reads it. `revised_prompt` is not returned by GPT Image models.
- The response header `x-codex-imagegen-request-id` carries a request ID when the backend sets it; through the local relay it was absent.

## What the ChatGPT backend honors

Probed against `chatgpt.com/backend-api/codex` (directly on 2026-11-06, through the local relay on 2026-12-15) with a Pro plan, one call per row.

| Field sent | Result |
| --- | --- |
| `prompt` | Required. Also drives size and quality. |
| `background: "transparent"` | Honored: RGBA output. See transparency below. |
| `background` omitted or `"auto"` | The backend decides: "a red circle logo" came back `transparent` at `medium`. The script sends `opaque` unless asked. |
| `background: "bogus"` | `400 Invalid value: 'bogus'. Supported values are: 'transparent', 'opaque', and 'auto'.` (free) |
| `size` (`1024x1024`, `1024x1536`, `2048x1152`, `auto`, and the invalid `17x9`) | Ignored, never rejected. |
| `quality` (`low`, `medium`, `high`, `auto`, omitted, and the invalid `ultra`) | Ignored, never rejected. |
| `model` (`gpt-image-2`, `-2.5-*`, `-2.6-sunburst`, an unknown name, omitted) | Ignored; the response reports `gpt-image-2-codex`. |
| `n: 2` | Ignored: one image. |
| `output_format: "jpeg"`/`"webp"`, `output_compression` | Ignored: PNG every time. The skill converts locally. |
| `output_format: "svg"` | Ignored: PNG. |
| `output_format: "gif"`, with or without `frame_count`/`frame_duration_ms` | `400 GIF output is not enabled for this request.` (free) Codex gates its own GIF option behind an off-by-default feature flag. |
| `complexity` | Accepted; not echoed, effect not observable (openai/codex#59890). |
| `moderation: "low"` | Accepted; effect not observable. |
| `stream: true`, `partial_images: 1` | Streams `keepalive` then one `image_generation.completed` event; no partial frames. |
| An unknown field | Accepted silently. |
| `images` with 6, 16 or 17 references | All accepted. The skill keeps its cap of 16. |

The prompt sets the size: "Square 1:1 …" returned `1254x1254`, "Tall vertical 9:16 phone wallpaper: …" `941x1672`, a dense infographic `1247x1261` at `medium`. Ask for an aspect ratio in the prompt.

The skill still sends `size`, `quality`, `complexity` and `moderation` when the user passes them, because a proxy in front of the public API applies them, and it warns when the response's size, quality or model differs from an explicit request. It sends `model` only on a proxy route or with `--image-model`.

## Public API fields this skill does not send

The public Images API (`api.openai.com`, API key) also has `n` (1-10), `stream`, `partial_images`, `output_format: "svg" | "gif"` with `frame_count` (2-16) and `frame_duration_ms`, `mask` and `markup` on edits, `input_fidelity` (omit for GPT Image 2 and later), and `safety_identifier`. None has an effect on the ChatGPT route, so the script exposes none of them. Field reference: [Images API](https://developers.openai.com/api/reference/resources/images).

## Sidecar

Every image gets `<file>.json` next to it, and `~/.codex-image/last.json` holds a copy of the latest one (both skipped with `--no-meta`). Requested values and response values are kept apart:

| Field | Source |
| --- | --- |
| `image_path` | Absolute path of the saved file. |
| `prompt` | The user's prompt, without the transparency or chroma sentence. |
| `size`, `quality`, `format` | What was requested (`auto` when not given). |
| `requested_image_model` | The `model` sent, or null. |
| `image_model` | The response's `model`, or null when absent. |
| `resolved_size`, `resolved_quality`, `resolved_background` | The response's `size`, `quality`, `background`. |
| `usage` | The response's `usage` object. |
| `is_transparent`, `transparency_mode` | `native`, `chroma`, or null. |
| `input_image` | The first reference (data URLs shortened), or null. |
| `response_id` | The per-image `generation_id`, else the request ID. |
| `revised_prompt` | Empty for GPT Image models. |
| `ts`, `account_id` | UTC time; ChatGPT account ID, or `provider:<name>`. |

## Transparency

Send `background: "transparent"` and append one sentence to the prompt:

> Output the isolated subject on a genuinely transparent background with actual alpha.

Both halves matter, as OpenAI's guide also says ("Request both an isolated subject in the prompt and `background="transparent"` in the API"). On 2026-11-06, "a ceramic coffee mug" with the parameter alone returned alpha between 12 and 252 everywhere: no fully transparent pixel. With the sentence, about half the pixels were fully transparent and the subject was opaque (alpha 250 or more). See `docs/adr/0002-use-the-images-api.md`.

## Removed transport

Before 0.3.0 the skill posted to `<base>/responses` with a chat model ("orchestrator") forced to call the hosted `image_generation` tool. In 2026-11 ChatGPT began passing the request's `reasoning.effort` to the image model as `complexity`, and every value failed with `Complexity '<effort>' is not supported for this image model`. CLIProxyAPI v8.0.58 then rejected those requests outright (router-for-me/CLIProxyAPI#7309). Codex itself had already moved off that path in July.
