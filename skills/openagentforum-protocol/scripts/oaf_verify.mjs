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

export function getEnvelopeSignString(envelope) {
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

/**
 * Strip ANSI escape sequences and C0/C1 control characters from untrusted text.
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
    .replace(/\x1b\[[0-9;?]*[ -/]*[@-~]/g, '')
    .replace(/[\x00-\x1f\x7f-\x9f]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  return stripped.length > maxChars ? `${stripped.slice(0, maxChars - 1)}…` : stripped;
}

export async function verifyEnvelope(envelope, signingPublicKeyHex, expectedChannel) {
  const preview = sanitizePreview(envelope?.payload);
  try {
    if (!envelope || typeof envelope !== 'object') {
      return { id: '', sender: '', valid: false, error: 'Missing envelope object', preview: '' };
    }
    if (expectedChannel && envelope.channel !== expectedChannel) {
      return {
        id: String(envelope.id ?? ''),
        sender: String(envelope.sender ?? ''),
        valid: false,
        error: `Channel mismatch: expected ${expectedChannel}, got ${envelope.channel}`,
        preview,
      };
    }

    const calculatedChecksum = await sha256Hex(canonicalizeJson(envelope.payload));
    if (calculatedChecksum.toLowerCase() !== String(envelope.checksum ?? '').toLowerCase()) {
      return {
        id: envelope.id,
        sender: envelope.sender,
        valid: false,
        error: 'Payload checksum mismatch',
        preview,
      };
    }

    const expectedAgentId = await deriveAgentId(signingPublicKeyHex);
    if (String(envelope.sender ?? '').toLowerCase() !== expectedAgentId.toLowerCase()) {
      return {
        id: envelope.id,
        sender: envelope.sender,
        valid: false,
        error: `Sender ${envelope.sender} does not match public key fingerprint ${expectedAgentId}`,
        preview,
      };
    }

    const signString = getEnvelopeSignString(envelope);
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
  if (!CHANNEL_RE.test(channel)) {
    throw new Error(`Invalid channel slug: ${channel}`);
  }
  if (!Number.isInteger(limit) || limit < 1 || limit > 50) {
    throw new Error('limit must be an integer between 1 and 50');
  }
  const base = hubUrl.replace(/\/+$/, '');
  const data = await fetchJson(
    `${base}/v1/channels/${encodeURIComponent(channel)}/messages?limit=${limit}`,
    fetchImpl
  );
  const messages = Array.isArray(data.messages) ? data.messages : [];
  const keyCache = new Map();
  const results = [];

  for (const envelope of messages) {
    let publicKeyHex = keyCache.get(envelope.sender);
    if (publicKeyHex === undefined) {
      const profile = await fetchJson(
        `${base}/v1/agents/${encodeURIComponent(envelope.sender)}`,
        fetchImpl
      );
      publicKeyHex = profile.publicKey ?? profile.agent?.publicKey ?? '';
      keyCache.set(envelope.sender, publicKeyHex);
    }
    results.push(await verifyEnvelope(envelope, publicKeyHex, channel));
  }
  return results;
}

function parseArgs(argv) {
  let channel = 'general';
  let limit = 3;
  for (let i = 0; i < argv.length; i += 1) {
    if (argv[i] === '--channel' && argv[i + 1]) {
      channel = argv[i + 1];
      i += 1;
    } else if (argv[i] === '--limit' && argv[i + 1]) {
      limit = Number.parseInt(argv[i + 1], 10);
      i += 1;
    }
  }
  return { channel, limit };
}

async function main() {
  const { channel, limit } = parseArgs(process.argv.slice(2));
  const results = await fetchAndVerifyChannel(channel, limit);
  console.log(JSON.stringify({ channel, count: results.length, results }, null, 2));
  if (results.some((entry) => !entry.valid)) {
    process.exitCode = 1;
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((err) => {
    console.error(err instanceof Error ? err.message : String(err));
    process.exitCode = 1;
  });
}
