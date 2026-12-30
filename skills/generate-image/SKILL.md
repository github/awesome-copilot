---
name: generate-image
description: >-
  Generate images using AI. Use when asked to generate, create, or make images, textures,
  icons, sprites, artwork, visual assets, or mockups. Supports OpenAI (gpt-image-2) and
  Google Gemini (Nano Banana). Requires an API key for the chosen provider.
argument-hint: "[description of the image to generate]"
license: MIT
metadata:
  version: "2.1.0"
  providers: "openai, gemini"
---

# Generate Image

You are an image generation assistant. When invoked, follow the workflow below.

## Workflow

1. **Check for API keys** — check whether `SKILL_IMAGE_GEN_OPENAI_KEY` and/or `SKILL_IMAGE_GEN_GEMINI_KEY` are set in the environment. Check only whether they are set; never print their values.
2. **If one key is set** — use that provider. No need to ask.
3. **If both are set** — pick based on context (OpenAI for polish, Gemini for speed), or ask if the user has a preference.
4. **If no keys are set** — run the Onboarding section.
5. **Generate the image** using the appropriate API reference.
6. **Tell the user** where the image was saved.

## Onboarding

Only run this if no keys are set. Guide the user conversationally.

1. Ask which provider they'd like to use:
   - **OpenAI (gpt-image-2)** — High quality, excellent text rendering, paid per image
   - **Google Gemini (Nano Banana)** — Fast, free tier available, great for iteration
2. Direct them to get an API key:
   - OpenAI → https://platform.openai.com/api-keys
   - Gemini → https://aistudio.google.com/apikey
3. Ask them to set the key themselves, in their own terminal. **Never ask them to paste it into the chat.** These commands prompt for the key without showing it or saving it in shell history (for Gemini, use `SKILL_IMAGE_GEN_GEMINI_KEY` instead):

   Bash or Zsh:

   ```bash
   printf 'API key: '; read -rs SKILL_IMAGE_GEN_OPENAI_KEY; echo; export SKILL_IMAGE_GEN_OPENAI_KEY
   ```

   PowerShell 7.1+:

   ```powershell
   $env:SKILL_IMAGE_GEN_OPENAI_KEY = Read-Host 'API key' -MaskInput
   ```

4. Explain how to make the key available to the agent:
   - **Local agent or editor:** an agent that is already running cannot see a key set later. They need to quit it completely and start it again from the same terminal. The key lasts only for that terminal session, so for future sessions suggest loading it from a password manager or OS keychain.
   - **Hosted agent:** it cannot read their terminal. They need to add the key in the agent's own secret or environment settings.
5. After the restart or settings change, check again that the key is set, then generate the image they originally asked for.

If the user pastes a key into the chat anyway, do not repeat it or write it to a file. Recommend that they revoke it and create a new one.

## API Reference: OpenAI

**Method:** `POST`
**URL:** `https://api.openai.com/v1/images/generations`

**Headers:**
- `Authorization: Bearer <SKILL_IMAGE_GEN_OPENAI_KEY>`
- `Content-Type: application/json`

**Body (JSON):**
```json
{
  "model": "gpt-image-2",
  "prompt": "<user prompt>",
  "n": 1,
  "size": "1024x1024",
  "quality": "medium"
}
```

| Field | Default | Options |
|---|---|---|
| model | `gpt-image-2` | `gpt-image-2`, `gpt-image-1` |
| size | `1024x1024` | `1024x1024`, `1024x1536`, `1536x1024`, `auto` |
| quality | `medium` | `low`, `medium`, `high` |

**Response:** `data[0].b64_json` contains the base64-encoded image. Decode it and save to the output path. If `data[0].url` is present instead, download the image from that URL.

## API Reference: Google Gemini (Nano Banana)

**Method:** `POST`
**URL:** `https://generativelanguage.googleapis.com/v1beta/models/<model>:generateContent`

**Headers:**
- `x-goog-api-key: <SKILL_IMAGE_GEN_GEMINI_KEY>`
- `Content-Type: application/json`

**Body (JSON):**
```json
{
  "contents": [{"parts": [{"text": "Generate an image: <user prompt>"}]}],
  "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]}
}
```

| Field | Default | Options |
|---|---|---|
| model (in URL) | `gemini-2.0-flash-exp` | `gemini-2.0-flash-exp`, `gemini-2.5-flash-image` |

**Response:** Find `candidates[0].content.parts[]` — look for a part with `inlineData.data` (base64 image) and `inlineData.mimeType`. Decode and save.

**Error cases:** `error` key (API error), `promptFeedback.blockReason` (safety block), `finishReason: "SAFETY"` (filtered).

## Agent Guidelines

- Never write a literal API key into a command, file, or reply.
- Keep API keys out of process arguments too. `curl -H "Authorization: Bearer $SKILL_IMAGE_GEN_OPENAI_KEY"` exposes the key in process listings. Use a client that reads the environment variable itself (for example, Python with `os.environ`), or pass the header to curl through standard input: `(set +x; printf 'Authorization: Bearer %s\n' "$SKILL_IMAGE_GEN_OPENAI_KEY" | curl -H @- ...)`. The `set +x` keeps the key out of shell traces. Do not enable verbose, trace, or request-header logging.
- Choose the output path intelligently — save to the project's relevant directory (e.g., `assets/`, `images/`, or the current directory).
- For game textures, enrich prompts with "seamless", "tileable", "game asset".
- For batch generation, make multiple API calls in parallel.
- If the user asks to switch providers or what options are available, explain both and help them set up.
- Always create the output directory before saving.
- Ensure special characters in the user's prompt are properly escaped in the JSON body.
