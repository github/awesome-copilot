---
name: enterprise-image-generation
description: Use when generating images for a company or product — social posts, banners, hero images, diagrams, thumbnails, marketing assets. Asks for the brand (logo, colors, manual) before generating, confirms light/dark and formal/playful, prefers a local open model when available, and checks every word and number in the image before delivering.
---

# Enterprise Image Generation

Generating an image for a business is not "make something pretty". It has to look like **that** company, say exactly the right words, and be usable where it's going. Work through these steps in order — do not skip to generation.

## 1. Get the brand first — ask, don't guess

Before generating anything, ask for (or find in the repo/workspace):

- **Logo** file (prefer SVG/PNG with transparency) and where it's allowed to appear.
- **Color palette** — exact hex values, primary and accent. Never invent a brand color from memory.
- **Brand manual / style guide** if one exists: fonts, spacing, do's and don'ts, tone.
- **Typography** — the official font for headlines and body. If the image model can't render it, plan to overlay real text afterwards instead of letting the model fake it.

If the user has none of these, say so explicitly and agree on a palette/font in writing before generating — don't silently pick.

## 2. Confirm the brief in one short pass

- **Destination and size**: Instagram post (1080×1080 / 1080×1350), story/reel (1080×1920), LinkedIn (1200×627), website hero, slide (16:9), print (300 DPI + bleed). Aspect ratio follows destination, not taste.
- **Light or dark** background — and check it against where it will sit (feed, dark-mode site, slide deck).
- **Formal or playful** tone — a bank and a game studio don't get the same image. Confirm, don't assume.
- **Exact text** that must appear: headline, numbers, dates, prices, URLs. Get it verbatim; you will check it character by character later.
- **What must NOT appear**: competitors' logos, real people's faces, unlicensed characters, sensitive data.

## 3. Choose the model — local/open first when available

- If a local open model is available (e.g. **FLUX Klein / FLUX.1 via ComfyUI**, SDXL), prefer it: no per-image cost, brand assets stay on the machine, reproducible seeds, and you can iterate freely.
- Use a hosted model when quality/text rendering demands it or local isn't available, but only after an explicit data-handling check: confirm the provider is approved for this material and that uploading brand assets, logos, screenshots, or prompts is permitted under privacy, confidentiality, and retention terms; if approval is absent or unclear, stop and keep generation local (or ask) instead of uploading — and say which one you used.
- Record the **seed and settings** so the asset can be regenerated as closely as possible — seed and settings alone do not guarantee reproduction across model, version, workflow, nodes, or inputs, so also record the model/checkpoint name, version or hash, workflow/nodes, sampler, steps, CFG/guidance, dimensions, full prompt, and the versions of any reference assets or varied later.

## 4. Prompt like a brief, not a wish

- State subject, composition (where the logo/headline space goes — leave negative space for overlay), palette hexes, lighting, style references from the manual, and aspect ratio.
- Keep **text out of the generated image** when possible: generate the visual, then overlay the real logo and typography with a tool (HTML/CSS screenshot, Pillow, Figma, ImageMagick). Model-rendered text is where typos and wrong numbers come from.
- One concept per generation; vary one thing at a time between iterations.

## 5. Check before delivering — every word, every number

Look at the actual output image and verify:

- [ ] Every word spelled exactly as briefed; every number, date, and price correct.
- [ ] Logo is the real logo, undistorted, with clear space around it.
- [ ] Colors match the palette (sample them if unsure).
- [ ] Contrast: text readable on its background (aim WCAG AA, 4.5:1 for body text) — check on both light and dark if it will appear on both.
- [ ] No extra fingers, garbled signs, fake UI, watermarks, or accidental competitor branding.
- [ ] Correct dimensions/format for the destination (PNG for graphics with text, JPG/WebP for photos; sRGB for web).

If text is wrong, regenerate or fix by overlay — never deliver "close enough" text.

## 6. Deliver like a professional

- The **file** (correct name: `campaign-piece-1080x1080.png`, plus alt text for informative images that includes the key information, data, labels, and any text baked into the image (empty alt only for purely decorative images)`, not `image_final2.png`).
- The **prompt used**, model, and seed — so anyone can reproduce or adapt it.
- One line on choices you made (palette source, font, light/dark) and anything you couldn't verify.

## Red flags — stop and ask

- No brand assets and no agreement on palette/font.
- Text/numbers in the image that nobody has approved verbatim.
- A real person's likeness, a competitor's logo, or copyrighted characters requested.
- "Just generate something, we'll fix the text later" for a final deliverable.
