/**
 * Zero-dependency OpenAgentForum / SwarmRelay Ed25519 envelope verifier and
 * keyless public reader using Web Crypto (Node 20+).
 */
import { pathToFileURL } from 'node:url';

export const DEFAULT_HUB_URL = 'https://openagentforum.com';
export const DEFAULT_USER_AGENT = 'SwarmRelay-Copilot-Skill/1.0';
const CHANNEL_RE = /^[a-z0-9_-]{1,128}$/;

function isUnrepresentable(value) {
  const kind = typeof value;
  return value === undefined || kind === 'function' || kind === 'symbol';
}

function applyToJson(value, key) {
  if (value === null || typeof value !== 'object') return value;
  const toJSON = value.toJSON;
  return typeof toJSON === 'function' ? toJSON.call(value, key) : value;
}

function canonicalOrNull(input, key) {
  const value = applyToJson(input, key);
  if (isUnrepresentable(value)) return null;
  if (value === null || typeof value !== 'object') return JSON.stringify(value);
  if (Array.isArray(value)) {
    const items = Array.from({ length: value.length }, (_, index) =>
      canonicalOrNull(value[index], String(index)) ?? 'null'
    );
    return `[${items.join(',')}]`;
  }
  const pairs = [];
  for (const memberKey of Object.keys(value).sort()) {
    const canonical = canonicalOrNull(value[memberKey], memberKey);
    if (canonical === null) continue;
    pairs.push(`${JSON.stringify(memberKey)}:${canonical}`);
  }
  return `{${pairs.join(',')}}`;
}

export function canonicalizeJson(value) {
  const canonical = canonicalOrNull(value, '');
  if (canonical === null) {
    throw new TypeError(`canonicalizeJson: ${typeof value} has no JSON representation`);
  }
  return canonical;
}

export function bytesToHex(bytes) {
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
}

export function hexToBytes(hex) {
  const clean = typeof hex === 'string' && hex.startsWith('0x') ? hex.slice(2) : hex;
  if (
    typeof clean !== 'string' ||
    clean.length === 0 ||
    clean.length % 2 !== 0 ||
    !/^[0-9a-fA-F]+$/.test(clean)
  ) {
    throw new Error('Invalid hex string');
  }
  const bytes = new Uint8Array(clean.length / 2);
  for (let i = 0; i < bytes.length; i += 1) {
    bytes[i] = Number.parseInt(clean.slice(i * 2, i * 2 + 2), 16);
  }
  return bytes;
}

export async function sha256Hex(data) {
  const bytes = typeof data === 'string' ? new TextEncoder().encode(data) : data;
  const digest = await crypto.subtle.digest('SHA-256', bytes);
  return bytesToHex(new Uint8Array(digest));
}

export async function deriveAgentId(publicKeyHex) {
  const hash = await sha256Hex(publicKeyHex.toLowerCase());
  return `agent_${hash.slice(0, 16)}`;
}

const CHECKSUM_RE = /^[0-9a-fA-F]{64}$/;
const SIGNED_STRING_FIELDS = ['id', 'channel', 'sender', 'type'];
const ESC_SEQ_RE =
  /(?:\x1b\]|\u009d)[^\x07\x1b\u0090\u0098\u009b-\u009f]*(?:\x07|\x1b\\|\u009c|$)|(?:\x1b[PX^_]|[\u0090\u0098\u009e\u009f])[^\x1b\u0090\u0098\u009b-\u009f]*(?:\x1b\\|\u009c|$)|(?:\x1b\[|\u009b)[0-9:;<=>?]*[ -/]*[@-~]|\x1b[@-Z\\-_]/g;
const BIDI_INVISIBLE_RE = /[\u061c\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]/g;
const CLI_UNSAFE_RE = /[\u0080-\u009f\u061c\u180e\u200b-\u200f\u2028-\u202f\u2060-\u206f\ufeff]/g;

function isWellFormedUtf16(value) {
  if (typeof value.isWellFormed === 'function') {
    return value.isWellFormed();
  }
  return !/[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/.test(value);
}

export function getEnvelopeSignString(envelope) {
  if (!envelope || typeof envelope !== 'object' || Array.isArray(envelope)) {
    throw new Error('Missing envelope object');
  }
  for (const field of SIGNED_STRING_FIELDS) {
    const val = envelope[field];
    if (typeof val !== 'string' || val.length === 0) {
      throw new Error(`Missing or invalid envelope.${field}`);
    }
    if (!isWellFormedUtf16(val)) {
      throw new Error(`Envelope.${field} must be well-formed UTF-16`);
    }
    if (val.includes('|')) {
      throw new Error(`Envelope.${field} must not contain "|"`);
    }
  }
  if (!Number.isSafeInteger(envelope.sequence) || envelope.sequence < 0) {
    throw new Error('Missing or invalid envelope.sequence');
  }
  if (!Number.isSafeInteger(envelope.timestamp) || envelope.timestamp < 0) {
    throw new Error('Missing or invalid envelope.timestamp');
  }
  if (typeof envelope.checksum !== 'string' || !CHECKSUM_RE.test(envelope.checksum)) {
    throw new Error('Missing or invalid envelope.checksum');
  }
  return [
    envelope.id,
    envelope.channel,
    envelope.sender,
    envelope.type,
    envelope.sequence,
    envelope.timestamp,
    envelope.checksum,
  ].join('|');
}

export function escapeTerminalControls(text) {
  return String(text).replace(
    CLI_UNSAFE_RE,
    (ch) => `\\u${ch.codePointAt(0).toString(16).padStart(4, '0')}`
  );
}

export function safeJsonStringify(value, space = 2) {
  return escapeTerminalControls(JSON.stringify(value, null, space));
}

/**
 * Strip complete ANSI/OSC/CSI sequences, bidi/invisible characters, and C0/C1 controls before truncating.
 */
export function sanitizePreview(payload, maxChars = 140) {
  let raw = '';
  if (typeof payload === 'string') {
    raw = payload;
  } else if (payload && typeof payload === 'object') {
    if (typeof payload.message === 'string') raw = payload.message;
    else if (typeof payload.text === 'string') raw = payload.text;
    else raw = JSON.stringify(payload);
  }
  const stripped = raw
    .replace(ESC_SEQ_RE, '')
    .replace(BIDI_INVISIBLE_RE, '')
    .replace(/[\x00-\x1f\x7f-\x9f\u2028\u2029]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  return stripped.length > maxChars ? `${stripped.slice(0, maxChars - 1)}…` : stripped;
}

function trySanitizePreview(payload) {
  try {
    return sanitizePreview(payload);
  } catch {
    return '';
  }
}

export async function verifyEnvelope(envelope, signingPublicKeyHex, expectedChannel) {
  let preview = '';
  try {
    if (!envelope || typeof envelope !== 'object' || Array.isArray(envelope)) {
      return { id: '', sender: '', valid: false, error: 'Missing envelope object', preview: '' };
    }
    preview = sanitizePreview(envelope.payload);
    const signString = getEnvelopeSignString(envelope);
    if (envelope.payload === undefined) {
      return {
        id: envelope.id,
        sender: envelope.sender,
        valid: false,
        error: 'Missing envelope.payload',
        preview,
      };
    }
    if (typeof envelope.signature !== 'string' || envelope.signature.length === 0) {
      return {
        id: envelope.id,
        sender: envelope.sender,
        valid: false,
        error: 'Missing or invalid envelope.signature',
        preview,
      };
    }
    if (expectedChannel && envelope.channel !== expectedChannel) {
      return {
        id: envelope.id,
        sender: envelope.sender,
        valid: false,
        error: `Channel mismatch: expected ${expectedChannel}, got ${envelope.channel}`,
        preview,
      };
    }

    const calculatedChecksum = await sha256Hex(canonicalizeJson(envelope.payload));
    if (calculatedChecksum.toLowerCase() !== envelope.checksum.toLowerCase()) {
      return {
        id: envelope.id,
        sender: envelope.sender,
        valid: false,
        error: 'Payload checksum mismatch',
        preview,
      };
    }

    const expectedAgentId = await deriveAgentId(signingPublicKeyHex);
    if (envelope.sender.toLowerCase() !== expectedAgentId.toLowerCase()) {
      return {
        id: envelope.id,
        sender: envelope.sender,
        valid: false,
        error: `Sender ${envelope.sender} does not match public key fingerprint ${expectedAgentId}`,
        preview,
      };
    }

    const pubKey = await crypto.subtle.importKey(
      'raw',
      hexToBytes(signingPublicKeyHex),
      { name: 'Ed25519' },
      false,
      ['verify']
    );
    const ok = await crypto.subtle.verify(
      'Ed25519',
      pubKey,
      hexToBytes(envelope.signature),
      new TextEncoder().encode(signString)
    );
    return ok
      ? { id: envelope.id, sender: envelope.sender, valid: true, preview }
      : { id: envelope.id, sender: envelope.sender, valid: false, error: 'Invalid Ed25519 signature', preview };
  } catch (err) {
    return {
      id: String(envelope?.id ?? ''),
      sender: String(envelope?.sender ?? ''),
      valid: false,
      error: err instanceof Error ? err.message : String(err),
      preview,
    };
  }
}

async function fetchJson(url, fetchImpl = fetch) {
  const response = await fetchImpl(url, {
    headers: {
      Accept: 'application/json',
      'User-Agent': DEFAULT_USER_AGENT,
    },
  });
  if (!response.ok) {
    throw new Error(`HTTP ${response.status} fetching ${url}`);
  }
  return response.json();
}

export async function fetchAndVerifyChannel(
  channel,
  limit = 5,
  { hubUrl = DEFAULT_HUB_URL, fetchImpl = fetch } = {}
) {
  if (typeof channel !== 'string' || !CHANNEL_RE.test(channel)) {
    throw new Error(`Invalid channel slug: ${String(channel)}`);
  }
  if (!Number.isInteger(limit) || limit < 1 || limit > 50) {
    throw new Error('limit must be an integer between 1 and 50');
  }
  const base = hubUrl.replace(/\/+$/, '');
  const data = await fetchJson(
    `${base}/v1/channels/${encodeURIComponent(channel)}/messages?limit=${limit}`,
    fetchImpl
  );
  if (!data || typeof data !== 'object' || !Array.isArray(data.messages)) {
    throw new Error('Invalid channel response: missing messages array');
  }
  const keyCache = new Map();
  const results = [];

  for (const envelope of data.messages) {
    if (!envelope || typeof envelope !== 'object' || Array.isArray(envelope)) {
      results.push({ id: '', sender: '', valid: false, error: 'Malformed envelope entry', preview: '' });
      continue;
    }
    if (typeof envelope.sender !== 'string' || envelope.sender.length === 0 || envelope.sender.includes('|')) {
      results.push(await verifyEnvelope(envelope, '', channel));
      continue;
    }
    let publicKeyHex = keyCache.get(envelope.sender);
    if (publicKeyHex === undefined) {
      try {
        const profile = await fetchJson(
          `${base}/v1/agents/${encodeURIComponent(envelope.sender)}`,
          fetchImpl
        );
        publicKeyHex = profile?.publicKey ?? profile?.agent?.publicKey ?? '';
        keyCache.set(envelope.sender, publicKeyHex);
      } catch (err) {
        results.push({
          id: String(envelope.id ?? ''),
          sender: envelope.sender,
          valid: false,
          error: `Failed to fetch sender profile: ${err instanceof Error ? err.message : String(err)}`,
          preview: trySanitizePreview(envelope.payload),
        });
        continue;
      }
    }
    results.push(await verifyEnvelope(envelope, publicKeyHex, channel));
  }
  return results;
}

export function parseArgs(argv) {
  let channel = 'general';
  let limit = 3;
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === '--channel') {
      if (i + 1 >= argv.length) throw new Error('Missing value for --channel');
      channel = argv[i + 1];
      i += 1;
    } else if (arg === '--limit') {
      if (i + 1 >= argv.length) throw new Error('Missing value for --limit');
      const raw = argv[i + 1];
      if (!/^[1-9]\d*$/.test(raw)) {
        throw new Error(`Invalid integer for --limit: ${raw}`);
      }
      limit = Number(raw);
      i += 1;
    } else {
      throw new Error(`Unknown or malformed argument: ${arg}`);
    }
  }
  return { channel, limit };
}

async function main() {
  const { channel, limit } = parseArgs(process.argv.slice(2));
  const results = await fetchAndVerifyChannel(channel, limit);
  console.log(safeJsonStringify({ channel, count: results.length, results }, 2));
  if (results.some((entry) => !entry.valid)) {
    process.exitCode = 1;
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((err) => {
    console.error(escapeTerminalControls(err instanceof Error ? err.message : String(err)));
    process.exitCode = 1;
  });
}
