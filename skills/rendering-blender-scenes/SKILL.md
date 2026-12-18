---
name: 'rendering-blender-scenes'
description: 'Render Blender .blend scenes with Cycles on a remote GPU through the BlenderAPI MCP server. Use when asked to render a .blend file, a frame range or a turntable without a local GPU or Blender install. Covers hashing and uploading the scene, preflight, quotes with a hard spend cap, polling, and SHA-256 verification of the output. Not for modeling, scene editing or driving a local Blender session.'
---

# Rendering Blender Scenes

Render `.blend` files with Cycles (or EEVEE) on cloud NVIDIA GPUs through the
BlenderAPI remote MCP server. Every paid call is quoted first and capped, so the
agent never spends more than the cap the user approved.

## When to Use This Skill

- The user asks to render a `.blend` file, a frame range or a turntable
- The machine has no suitable GPU or no Blender install
- The user wants a cost quote before committing to a render

## Prerequisites

- An API key from [blenderapi.com/mcp](https://blenderapi.com/mcp). Renders
  draw on prepaid credit ($5 minimum); preflight and quotes are free.
- The server added to `.vscode/mcp.json`, with the key prompted and stored by
  VS Code rather than written to the file:

```json
{
  "inputs": [
    {
      "type": "promptString",
      "id": "blenderapi-key",
      "description": "BlenderAPI API key",
      "password": true
    }
  ],
  "servers": {
    "blenderapi": {
      "type": "http",
      "url": "https://blenderapi.com/mcp",
      "headers": { "Authorization": "Bearer ${input:blenderapi-key}" }
    }
  }
}
```

- For scenes over 50 MiB, the multipart upload runs over plain HTTPS. Export
  the same key in the shell as `BLENDERAPI_API_KEY` and reference the variable.
  Never paste the key into commands, scripts or files.

## Limitations

- 1 to 60 frames per render, up to 3840x2160 and 4096 samples
- `.blend` uploads up to 5 GiB: up to 50 MiB in one `PUT`, larger files
  through the multipart upload sequence in step 2
- Python scripts and drivers do not run on the render workers

## Workflow

1. **Check the account.** Call `blenderapi_describe` for supported Blender
   versions, pricing and the deposit status. If there is no deposit, call
   `blenderapi_checkout` and give the user the URL. Never pay on their behalf.
2. **Hash and upload.** Tell the user the `.blend` file will be uploaded to
   BlenderAPI (`blenderapi.com`) and get their permission first, unless they
   already asked you to upload and render it. Then run
   `shasum -a 256 scene.blend` (or `sha256sum scene.blend`) and keep the hex
   digest.
   - **Up to 50 MiB:** call `blenderapi_upload_url` with `filename` and
     `sha256`, then `PUT` the file to the returned `upload_url`. If the
     response has `already_uploaded: true`, the scene is already stored.
   - **Over 50 MiB (up to 5 GiB):** use the multipart REST API with the header
     `Authorization: Bearer $BLENDERAPI_API_KEY`. Take `project_id` from
     `blenderapi_describe`. All paths start with
     `https://blenderapi.com/v1/projects/{project_id}/uploads/multipart`.
     1. `POST` to that path with
        `{"filename": "scene.blend", "sha256": "<hex>", "total_bytes": <size>}`.
        The response has `upload_id`, `part_size_bytes` (16 MiB by default) and
        `part_count`. If it has `already_uploaded: true` instead, the scene is
        stored; go on to **Build the spec**.
     2. Split the file into `part_size_bytes` chunks (the last one may be
        shorter) and `PUT` each chunk's raw bytes to `/{upload_id}/parts/{n}`
        for `n` from 1 to `part_count`. Record the `etag` from each response.
     3. `POST` to `/{upload_id}/complete` with
        `{"sha256": "<hex>", "parts": [{"part_number": 1, "etag": "..."}, ...]}`
        listing every part in order. The server checks the full-file SHA-256.
        If any step fails, `DELETE /{upload_id}` and start again.

   ```bash
   # Over 50 MiB: upload part n (repeat for every part)
   split -b "$PART_SIZE_BYTES" -a 4 scene.blend part_
   curl -sS -X PUT -H "Authorization: Bearer $BLENDERAPI_API_KEY" \
     --data-binary @part_aaaa \
     "https://blenderapi.com/v1/projects/$PROJECT_ID/uploads/multipart/$UPLOAD_ID/parts/1"
   ```

   With either path, the scene is now stored under its hash. Later steps find
   it through `input_manifest_hash`, so no scene URL is needed.
3. **Build the spec.** `input_manifest_hash` is `sha256:<hex>`. If a local
   Blender CLI or `.blend` metadata reader is available, read
   `blender_version`, `engine`, `resolution`, `samples` and the frame range
   from the scene. Without one, ask the user for these values. Never guess
   them. Limits: 1 to 60 frames, up to 3840x2160, up to 4096 samples. `mode`
   is `fast` (now) or `batch` (24 h, 40% off).
4. **Preflight.** Call `blenderapi_preflight` with the spec. Check that
   `input_ready` is `true` and fix every reported problem before going further.
5. **Quote.** Call `blenderapi_estimate`. Show the user the quote and the cap in
   dollars and wait for a yes. Quotes expire after 15 minutes.
6. **Render.** Call `blenderapi_render` with `confirm: true`, the `quote_id`,
   `budget_cap` (`{"currency": "USD", "cents": N}`), the same spec, and an
   `idempotency_key`. Generate the key (for example a UUID) once per logical
   render and reuse it unchanged on every retry after a timeout or transient
   error. A new key makes a separate, billable request.
7. **Poll and verify.** Poll `blenderapi_render_status` until the run settles,
   then call `blenderapi_render_result`. Download the signed URL to
   `output.png` for a single frame or `output.zip` for a frame range, and
   compare its SHA-256 with `output_sha256` in the result.

## Final check

```bash
# Single frame (PNG)
shasum -a 256 output.png   # must equal output_sha256 from blenderapi_render_result

# Frame range (ZIP)
shasum -a 256 output.zip   # must equal output_sha256 from blenderapi_render_result
```

On Linux, `sha256sum` prints the same digest.

Report the run ID, the settled charge, and the output path to the user.

## Gotchas

- **Pink or missing textures**: images are linked from paths on the user's
  machine. Run `File > External Data > Pack Resources` and save before hashing.
- **Hash mismatch on upload**: the file was saved after hashing. Hash the exact
  bytes you upload.
- **Expired quote**: more than 15 minutes passed. Estimate again; do not reuse
  an old `quote_id`.
- **Python-driven scenes render wrong**: scripts and Python drivers do not run
  on the render workers. Bake drivers and simulations before uploading.
- **Cost surprise on long ranges**: cost scales with pixels x samples x frames.
  Quote a single frame first, then the full range.
