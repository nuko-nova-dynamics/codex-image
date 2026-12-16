# Prompting cookbook for GPT Image

Sources, read 2026-12-15: OpenAI's [image prompting guide](https://developers.openai.com/api/docs/guides/image-prompting) (GPT-Image-2.6 section) and the `imagegen` skill bundled with Codex CLI 0.177 (`codex-rs/skills/src/assets/samples/imagegen/`, Apache-2.0). Adapted for this skill, where the prompt is the only control the ChatGPT backend applies.

## What the prompt has to carry here

The public API lets a caller set `size`, `quality`, `complexity` and `model`. On this skill's ChatGPT route the backend ignores all four and reads the prompt instead (see `api-recipe.md`). So:

- **Aspect ratio goes in the prompt.** "Square 1:1", "wide 16:9", "tall vertical 9:16", "landscape 3:2". A prompt with no shape usually comes back `1536x1024`.
- **Detail level goes in the prompt.** Dense small text, legends and labelled diagrams tend to come back at `medium`; say "small legible labels", "readable footnotes" when they matter, then check them.
- **Use and polish level go in the prompt.** "for a landing-page hero", "a real Series A pitch slide", "a shipped iOS app screen".

## Fundamentals

1. **Define the result.** Name the subject and the intended use (product photo, ad, diagram, slide). State composition, aspect ratio and any placement that matters.
2. **Pick a readable format.** One to three sentences for a simple image. Short labeled lines or a JSON object for a complex one (see [JSON prompts](#json-prompts)). Choose whatever makes the requirements easiest to read and change; OpenAI's guide treats prose, labeled lines and JSON-like structures as equivalent. No special syntax is needed.
3. **Describe what is visible.** Materials, light direction, colors, medium. Write "photorealistic" or "real photograph" when that is the goal, plus real texture: pores, fabric wear, material grain, everyday imperfection. Camera terms (35mm film, 50mm lens, shallow depth of field) are appearance cues, not physics. For wide, low-light, rainy or neon scenes, give scale, atmosphere and color instead of mood words.
4. **Specify people and actions.** Body framing, scale, gaze, object interaction: "full body visible, feet included", "looking down at the open book", "hands naturally gripping the handlebars".
5. **Specify exact text.** Quote it, say where it sits and how it looks, and how many times it appears. Spell unusual words letter by letter. Ask for no extra text. Check spelling afterwards.
6. **Separate changes from constraints.** For edits: "change only X", then the list of what stays (identity, geometry, layout, lighting, labels, camera angle). State exclusions: no watermark, no unrelated logos, no extra text.
7. **Give references roles.** Number each input and say what it contributes (subject, style, clothing, background) and how they combine.
8. **Iterate one change at a time.** Feed the last output back (`--from-last`), ask for one change, restate the invariants. Compare before adding instructions.

## Specificity policy

Decide how much to add from how specific the user was.

- **Specific request:** normalize it into a clean spec. Add nothing creative.
- **Generic request:** add only detail that materially improves the result: composition or framing, intended use or polish level, practical layout (negative space for copy), reasonable scene concreteness.

Keep to what the user implied: their subject, their cast, their copy. Extra characters, props, brand names, slogans, palettes, story beats, and left/right placement the layout does not call for all count as invented requirements. The templates below are complete recipes, not the default amount to add.

## The labeled schema

Use the lines that help; drop the rest; add a short labeled line when it clarifies something.

```text
Use case: <slug from the taxonomy below>
Asset type: <where the asset will be used>
Primary request: <the user's main ask>
Input images: <Image 1: role; Image 2: role> (edits and references only)
Scene/backdrop: <environment>
Subject: <main subject>
Style/medium: <photo / illustration / 3D / watercolor / flat vector-like>
Composition/framing: <aspect ratio; wide / close / top-down; placement; negative space>
Lighting/mood: <light source and direction; mood>
Color palette: <palette notes>
Materials/textures: <surface details>
Text (verbatim): "<exact text>"
Constraints: <must keep / must avoid>
Avoid: <negative constraints>
```

`Scene/backdrop` is the visual setting. It is not the `background` request field, which controls transparency.

## JSON prompts

The same spec can go in as one JSON object, which suits detailed briefs, reference sheets and series where each prompt changes one field. The whole object is the prompt text; the backend reads it like any other text, so there is no schema to satisfy. Use whichever keys fit, and keep the user's exact copy in a `text` field.

```json
{
  "use_case": "stylized-concept",
  "asset_type": "game character reference sheet",
  "output": "wide 16:9 turnaround sheet on a plain light-gray background",
  "subject": "desert scout in a long sand-colored coat, leather satchel, wrapped scarf, worn boots",
  "views": ["front", "three-quarter", "side", "back"],
  "pose": "neutral A-pose, arms slightly away from the body, same scale in every view",
  "style": "stylized realism, clean character render",
  "lighting": "even, flat studio light with no cast shadows, so materials read clearly",
  "materials": "waxed canvas coat, cracked leather, faded cotton scarf",
  "palette": ["sand", "rust", "faded indigo"],
  "text": "",
  "constraints": ["identical character in every view", "no props beyond the satchel", "no text", "no watermark"]
}
```

Pass it as a file so the shell leaves the quotes alone:

```bash
bash "<skill-dir>/scripts/generate.sh" "$(cat scout.json)"
```

The rules above still apply inside the object: put the shape in `output`, give `views` or `panels` as lists, list invariants under `constraints` on every edit, and label references (`"input_images": {"1": "edit target", "2": "style reference"}`). The sidecar keeps the full prompt, so the JSON stays next to the image. With `--transparent`, the script appends its sentence after the object; that works as-is.

## Use-case taxonomy

Classify the request, then use the matching tip.

Generate:

| Slug | Tip |
| --- | --- |
| `photorealistic-natural` | Prompt as a real moment captured: lens, light, framing, real texture. No studio polish unless asked. |
| `product-mockup` | Product and materials, clean silhouette, label clarity; verbatim label text with typography. |
| `ui-mockup` | State fidelity first (shipped mockup vs low-fi wireframe). Describe the product as if it exists: layout, hierarchy, spacing, real UI elements. No concept-art language. |
| `infographic-diagram` | Audience and layout flow; list every component and label; say what to leave out; verify facts afterwards. |
| `scientific-educational` | Write an instructional brief: audience, lesson objective, required labels, scientific constraints, arrows, white space. |
| `ads-marketing` | Write a creative brief: brand position, audience, vibe, scene, exact tagline rendered once. |
| `productivity-visual` | Name the artifact (slide, chart, workflow), the canvas and hierarchy, and supply the real numbers and labels. |
| `logo-brand` | Original, simple, scalable: strong silhouette, balanced negative space, flat, minimal strokes. |
| `illustration-story` | One concrete, action-focused beat per panel. |
| `stylized-concept` | Style cues, material finish, rendering approach (3D, painterly, clay), no invented story. |
| `historical-scene` | Place and date; period-accurate clothing, props and setting; check accuracy afterwards. |

Edit:

| Slug | Tip |
| --- | --- |
| `text-localization` | Change only the text; keep layout, typography, spacing, hierarchy. Check for words left untranslated. |
| `identity-preserve` | Lock face, body, pose, hair, expression; change only the named element; match lighting and shadows. |
| `precise-object-edit` | Name exactly what to remove or replace; keep surrounding texture and light; everything else unchanged. |
| `lighting-weather` | Change only light, shadows, atmosphere, precipitation; keep geometry, framing, identity. |
| `background-extraction` | `--transparent`; clean cutout, crisp silhouette, no halos; keep geometry and label legibility. |
| `style-transfer` | Say which of the reference's qualities to take (palette, texture, medium) and describe the new subject separately; "no extra elements". |
| `compositing` | Reference inputs by index; say what moves where; match light, perspective and scale; keep the base framing. |
| `sketch-to-render` | Keep layout, proportions and perspective; add plausible materials and light; "do not add new elements or text". |

## Generation templates

Each opens with the shape, because the backend sizes the image from the prompt.

### Photorealistic

```text
Tall 2:3 photorealistic candid photograph of an elderly sailor on a small fishing boat, adjusting a net while his dog sits on the deck.
Weathered skin with visible wrinkles, pores and sun texture; worn fabric; salt-worn wood.
Shot like a 35mm film photograph, medium close-up at eye level, 50mm lens, soft coastal daylight, shallow depth of field, subtle film grain, natural color balance.
Honest and unposed. No glamorization, no heavy retouching.
```

### Product shot

```text
Use case: product-mockup
Primary request: premium product photo of a matte black shampoo bottle with a minimal label
Composition/framing: square 1:1, centered, slight three-quarter angle, generous padding
Scene/backdrop: clean studio gradient from light gray to white
Lighting/mood: softbox lighting, clean highlights, controlled shadows
Materials/textures: matte plastic, crisp label printing
Constraints: no logos or trademarks; no watermark
```

### UI mockup

```text
Tall 9:16 realistic mobile app screen for a local farmers market, as a shipped, well-designed app.
Simple header, a short list of vendors with small photos and categories, a small "Today's specials" section, location and hours.
White background, subtle natural accent colors, clear typography, minimal decoration. Real readable labels, not lorem ipsum.
Place the UI in an iPhone frame.
```

### Infographic or educational diagram

```text
Use case: scientific-educational
Primary request: biology diagram titled "Cellular Respiration at a Glance" for high school students
Composition/framing: wide 3:2 landscape, slide-style layout, clear hierarchy, generous white space
Subject: glucose to energy inside a cell: glycolysis, Krebs cycle, electron transport chain, connected by arrows
Text (verbatim): "Cellular Respiration at a Glance", "Glucose", "Pyruvate", "ATP", "NADH", "FADH2", "CO2", "O2", "H2O"
Style/medium: flat scientific diagram, consistent simple icons, readable labels
Constraints: scientifically plausible; avoid tiny text and extra decoration; no watermark
```

### Slide or chart

```text
Wide 16:9 pitch-deck slide titled "Market Opportunity", like a real Series A fundraising slide.
Clean white background, modern sans-serif typography, crisp minimal layout.
A TAM/SAM/SOM concentric-circle diagram in muted blues and grays labeled "TAM: $42B", "SAM: $8.7B", "SOM: $340M".
Below it, a clean bar chart of market growth from 2021 to 2026 with a subtle upward trend.
Small footnotes: "AGI Research, 2024" and "Internal analysis".
Highly readable text, clear data hierarchy, polished spacing. No clip art, stock photography, gradients, shadows or decoration.
```

Supply the real numbers; check every figure in the output, including any the model added.

### Ad with a tagline

```text
Tall 4:5 campaign photo for a youth streetwear brand called Thread: a group of friends hanging out in a stylish urban setting.
Polished, contemporary, energetic, tasteful; natural poses; premium fashion photography; strong color direction.
Render the tagline "Yours to Create." exactly once, clearly and legibly, integrated into the layout.
No extra text, no watermarks, no unrelated logos.
```

### Logo

```text
Square 1:1 original, non-infringing logo for "Field & Flour", a local bakery.
Warm, simple, timeless. Clean vector-like shapes, strong silhouette, balanced negative space; reads at small and large sizes.
Flat design, minimal strokes, no gradients unless essential. Single centered mark with generous padding.
```

Add `--transparent` for a mark to place on other backgrounds. The output is raster; vectorize it for real brand use.

### Comic or storyboard

```text
Tall vertical comic with 4 equal panels.
Panel 1: The owner leaves through the front door; the pet watches from the window, small against the glass, paws pressed high.
Panel 2: The door clicks shut. The pet slowly turns toward the empty house, eyes sharp with possibility.
Panel 3: The pet sprawls across the couch like it owns the place, crumbs nearby, sunlight cutting across the room.
Panel 4: The door opens. The pet sits perfectly by the entrance, alert and composed, as if nothing happened.
No text.
```

### Game asset or texture

```text
Use case: stylized-concept
Asset type: tileable game texture
Primary request: worn sandstone blocks
Composition/framing: square 1:1, flat front-on view
Style/medium: seamless tileable texture, PBR-like look, neutral even lighting
Constraints: seamless edges; no obvious focal element; no text; no watermark
```

For a game icon: "centered icon, generous padding, clear silhouette, no background scene elements".

### Wireframe

```text
Use case: ui-mockup
Asset type: website wireframe
Primary request: SaaS homepage layout
Style/medium: low-fi grayscale wireframe
Composition/framing: wide 16:9 desktop layout
Subject: top nav; hero with headline and CTA; three feature cards; testimonial strip; pricing preview; footer
Constraints: label major blocks; no color; no logos; no real photos; no watermark
```

## Edit recipes

Pass the edit target with `--input` (or `--from-last`), then:

```text
Remove the flower from the man's hand. Do not change anything else.
```

```text
Replace only the white chairs with wooden chairs. Preserve the camera angle, room lighting, floor shadows and surrounding objects.
```

```text
Make it look like a winter evening with gentle snowfall. Keep the subject, geometry, camera angle and composition unchanged.
```

```text
Translate the text in the infographic to Spanish. Do not change any other aspect of the image.
```

```text
Image 1: person photo (edit target). Images 2-4: clothing references.
Dress the woman in the clothing from Images 2-4. Do not change her face, facial features, skin tone, body shape, pose, hairstyle or expression. Replace only the clothing, fitted naturally to her pose with realistic fabric behavior. Match lighting, shadows and color temperature. Keep the background, camera angle and framing unchanged; add no accessories, text, logos or watermarks.
```

```text
Image 1: base scene. Image 2: dog photo.
Place the dog from Image 2 into Image 1, right next to the woman, matching the lighting, perspective and scale. Do not change anything else.
```

```text
Turn this drawing into a photorealistic image. Preserve the exact layout, proportions and perspective. Choose realistic materials and lighting consistent with the sketch. Do not add new elements or text.
```

```text
Use the same style as the input image and generate a man riding a motorcycle on a white background. No extra elements.
```

The public API has `mask` and `markup` (draw a circle around the target) fields for local edits; this skill does not send them. Name the target in words instead: "the striped vase on the left of the table".

When part of an image must stay pixel-identical, composite the approved edit back into the original yourself; the model regenerates the whole frame.

## Consistency across turns

1. **Create an anchor.** Generate the character, product or scene once with its defining details: outfit, proportions, palette, style.
2. **Continue from it.** Pass the anchor with `--input` (or `--from-last`) and describe only the new scene or action.
3. **Repeat the defining details** in every prompt: "Same green hooded tunic, same facial features, proportions and color palette. Do not redesign the character."
4. **Restate critical constraints** when the result drifts, rather than piling on new ones.

```text
Image 1: character anchor.
Continue the story with the same young forest hero, now gently helping a frightened squirrel out of a fallen tree in a snowy forest after a winter storm.
Same children's book watercolor style as Image 1. Do not redesign the character: keep facial features, proportions, outfit, color palette and personality. No text, no watermark.
```

## Transparent subjects

Run with `--transparent`; the script adds the transparency request. Write the subject alone:

```text
A matte white ceramic coffee mug, three-quarter view, crisp silhouette.
```

For a cutout from an existing photo:

```text
Extract the product from the input image and isolate it. Centered product, crisp silhouette, no halos or fringing. Preserve product geometry and label legibility exactly. Do not restyle the product.
```

On a follow-up edit of a transparent image, say "keep the transparent background". More in `transparent-image-tips.md`.

## Checks before delivery

- Every word legible and exactly as requested; numbers and labels correct.
- Identities, product shapes, labels and reference details intact.
- An edit changed only what was asked.
- Hands and fingers in complex poses; reading direction in multilingual marks.
- Transparency: the decoded file has transparent pixels, not a drawn checkerboard.

The model interprets color rather than painting exact values, and outputs raster only. Exact brand palettes and vector output need a post-processing step.
