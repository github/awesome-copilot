---
name: imagineart-media-assets
description: >-
  Plan, cost-check, generate, and verify image or video assets for a project
  with the ImagineArt API. Use when a repo needs hero images, product shots,
  social clips, or short promo video and the user has an ImagineArt API key.
  Paid service: generation spends account credits.
argument-hint: "[asset brief, e.g. 16:9 hero image for landing page]"
license: MIT
metadata:
  version: "1.0.0"
---

# ImagineArt Media Assets

Use this when the job is bigger than "make me a picture": the asset has a
home in a project, a size, a budget, and someone who has to approve the
spend. The workflow keeps those four things explicit so credits are not
burned on the wrong aspect ratio.

## Before you generate

1. **Write the brief down.** Subject, where the asset will live (path in the
   repo), aspect ratio, and any text that must appear. If text must be
   legible, say so in the prompt and plan to check it in the result.
2. **Check the key.** `IMAGINE_API_KEY` must be set. If it is not, stop and
   point the user at https://platform.imagine.art to create one. Never ask
   them to paste the key into chat, and never write it into a file.
3. **Check the cost first.** The public catalog at
   `GET https://api.imagine.art/v1/models` lists each model's inputs, and
   `GET https://api.imagine.art/v1/cost` prices a request. Show the user
   the model and the price, and get a yes before submitting. Generation is
   paid; a batch of ten is ten charges.
4. **Pick the cheapest model that fits.** Default to `imagineart-2.0` for
   images. Reach for a partner model only when the brief needs it, for
   example exact text rendering or a specific video style, and say why.

## Generate

The API is async. Submit, then poll until the job finishes:

```bash
python3 scripts/generate.py image \
  --prompt "matte ceramic mug on a linen tablecloth, soft window light" \
  --aspect-ratio 16:9 \
  --out assets/hero.jpg
```

The script submits `POST /v1/image/generate` (or `/v1/video/generate`),
polls `GET /v1/generations/{id}/status`, and downloads the result.
Output URLs are signed and temporary, so download immediately instead of
saving the URL into the repo.

Use `--dry-run` to print the exact request body without spending anything.
That is the right first step when the user only wants to review the plan.

## After generation

1. **Verify the file, not the response.** Open or stat the downloaded asset:
   it exists, it is not zero bytes, and its dimensions match the brief.
2. **Look at it if you can.** Check composition, hands, and any text.
   Regenerate only with the user's approval, since each retry costs again.
3. **Wire it in.** Reference the asset from the page or component that
   needed it, with real alt text describing the image, not the prompt.
4. **Report the spend.** Tell the user which model ran and what it cost,
   next to the path where the asset landed.

## Guardrails

- Never submit a generation the user has not approved the cost of.
- Never commit the API key, a signed output URL, or a `.env` file.
- Unknown fields are rejected by the API, so send only inputs the chosen
  model lists in the catalog.
- If a job fails, report the API error as-is. Do not silently retry with a
  different model or a rewritten prompt; both change the cost and the result.
