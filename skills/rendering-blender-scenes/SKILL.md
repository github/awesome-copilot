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
     `Authorization: Bearer $BLENDERAPI_API_KEY`, passed to `curl` from a
     private header file so the key never appears in process arguments. Take
     `project_id` from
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

     Every part `PUT` and the `complete` `POST` must return HTTP 2xx before
     you continue. Read the status with `curl -w '%{http_code}'` and treat any
     other code as a failure, including 3xx redirects (do not pass `-L`). Each
     part's 2xx response is JSON with an `etag` field; a missing or empty
     `etag` is a failure too. On any failure, `DELETE /{upload_id}` and start
     again from step 1.

   ```bash
   # Over 50 MiB. Needs curl and jq. PROJECT_ID, UPLOAD_ID and PART_SIZE_BYTES
   # come from step 1; SHA256 is the hex digest from above.
   (
   umask 077
   [ -n "$BLENDERAPI_API_KEY" ] || { echo "Set BLENDERAPI_API_KEY first." >&2; exit 1; }
   BASE="https://blenderapi.com/v1/projects/$PROJECT_ID/uploads/multipart/$UPLOAD_ID"
   work_dir="$(mktemp -d)" || exit 1
   chmod 700 "$work_dir"
   trap 'rm -rf "$work_dir"; exit 1' HUP INT TERM
   # printf is a shell builtin, so the key stays out of process arguments
   printf 'Authorization: Bearer %s\n' "$BLENDERAPI_API_KEY" > "$work_dir/auth.hdr"
   AUTH="@$work_dir/auth.hdr"
   mkdir -p "$work_dir/chunks" "$work_dir/responses"
   split -b "$PART_SIZE_BYTES" -a 4 scene.blend "$work_dir/chunks/part_"
   ok=1; n=1
   for f in "$work_dir"/chunks/part_*; do
     resp="$work_dir/responses/part_$n.json"
     code="$(curl -sS -X PUT -H "$AUTH" --data-binary "@$f" -o "$resp" \
       -w '%{http_code}' "$BASE/parts/$n")" || code=000
     case "$code" in 2??) ;; *) ok=0; break ;; esac
     [ -n "$(jq -r '.etag // empty' "$resp")" ] || { ok=0; break; }
     n=$((n + 1))
   done
   if [ "$ok" -eq 1 ]; then
     i=1
     while [ "$i" -lt "$n" ]; do
       cat "$work_dir/responses/part_$i.json"; i=$((i + 1))
     done |
       jq -s --arg sha "$SHA256" \
         '{sha256: $sha, parts: [to_entries[] | {part_number: (.key + 1), etag: .value.etag}]}' \
         > "$work_dir/complete.json" || ok=0
   fi
   if [ "$ok" -eq 1 ]; then
     code="$(curl -sS -X POST -H "$AUTH" -H "Content-Type: application/json" \
       --data-binary "@$work_dir/complete.json" -o "$work_dir/complete.out" \
       -w '%{http_code}' "$BASE/complete")" || code=000
     case "$code" in 2??) ;; *) ok=0 ;; esac
   fi
   if [ "$ok" -ne 1 ]; then
     curl -sS -o /dev/null -X DELETE -H "$AUTH" "$BASE"
     echo "Multipart upload failed; aborted. Start again from step 1." >&2
   fi
   rm -rf "$work_dir"
   [ "$ok" -eq 1 ]
   )
   ```

   The script writes the `Authorization` header to `$work_dir/auth.hdr`
   (mode `0600` inside a mode `0700` temporary directory) and passes it to
   every `curl` call with `-H @file`, so the key never shows up in `ps`. It
   keeps each part's response in `$work_dir/responses/part_<n>.json`, builds
   the `complete` body from those `etag` values in part order, and removes the
   whole directory, header file included, when it finishes, aborts or is
   interrupted. It never writes or deletes files in the current directory,
   and it exits non-zero on failure.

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
5. **Quote.** Call `blenderapi_estimate`. Show the user the estimate and the
   maximum charge (`max_charge.cents` in the response) as exact dollar
   amounts, and wait for an explicit yes to that maximum. The approved amount
   is the spend ceiling for this render. The server rejects a cap below the
   quote's `max_charge`, so if the user wants a lower ceiling, reduce frames,
   samples or resolution and quote again. Quotes expire after 15 minutes.
6. **Render.** Call `blenderapi_render` with `confirm: true`, the `quote_id`,
   `budget_cap` (`{"currency": "USD", "cents": N}`) where `N` is exactly the
   cent amount the user approved, the same spec, and an `idempotency_key`.
   Never send a larger cap. If you quote again for any reason and the new
   `max_charge` differs from the approved amount, show it and get a fresh yes
   before rendering. Generate the key (for example a UUID) once per logical
   render and reuse it unchanged on every retry after a timeout or transient
   error. A new key makes a separate, billable request.
7. **Poll and verify.** Poll `blenderapi_render_status` until the run settles,
   then call `blenderapi_render_result`. Download the signed `download_url` to
   a new file named for the run: `render-<run_id>.png` for a single frame or
   `render-<run_id>.zip` for a frame range. If anything already exists at
   that path, ask the user before replacing it. Compare the SHA-256 of that
   saved file with `output_sha256` in the result.

## Final check

```bash
# RUN_ID and DOWNLOAD_URL come from blenderapi_render_result.
(
case "$RUN_ID" in
  '' | *[!A-Za-z0-9_-]*) echo "Unexpected run_id: $RUN_ID" >&2; exit 1 ;;
esac
OUTPUT_FILE="render-$RUN_ID.png"   # "render-$RUN_ID.zip" for a frame range
set -C
if [ -e "$OUTPUT_FILE" ] || [ -L "$OUTPUT_FILE" ] ||
   ! { exec 3>"$OUTPUT_FILE"; } 2>/dev/null || [ ! -f /dev/fd/3 ]; then
  echo "$OUTPUT_FILE already exists; ask the user before replacing it." >&2
  exit 1
fi
code="$(curl -sS -o /dev/fd/3 -w '%{http_code}' "$DOWNLOAD_URL")" || code=000
exec 3>&-
case "$code" in
  2??) shasum -a 256 "$OUTPUT_FILE" ;;   # must equal output_sha256
  *) rm -f -- "$OUTPUT_FILE"
     echo "Download failed (HTTP $code); removed $OUTPUT_FILE." >&2
     exit 1 ;;
esac
)
```

The `-e` and `-L` tests stop early if anything, including a dangling symlink,
is already at that path. `set -C` (noclobber) then makes the open itself fail
on an existing regular file or a dangling symlink, so a file or link swapped
in after the tests is not overwritten, and the `-f` test rejects anything
else the open accepted, such as a device. `curl` writes through the open
descriptor `/dev/fd/3` and never resolves `$OUTPUT_FILE` again. The snippet
accepts only a `2xx` status, and it deletes the file only after creating it
itself, so a refused path is never touched. On Linux, `sha256sum` prints the
same digest.

Report the run ID, the settled charge, and the output path to the user.

## Gotchas

- **Pink or missing textures**: images are linked from paths on the user's
  machine. Run `File > External Data > Pack Resources` and save before hashing.
- **Hash mismatch on upload**: the file was saved after hashing. Hash the exact
  bytes you upload.
- **Expired quote**: more than 15 minutes passed. Estimate again; do not reuse
  an old `quote_id`. If the new `max_charge` changed, get the user's approval
  again.
- **Python-driven scenes render wrong**: scripts and Python drivers do not run
  on the render workers. Bake drivers and simulations before uploading.
- **Cost surprise on long ranges**: cost scales with pixels x samples x frames.
  Quote a single frame first, then the full range.
