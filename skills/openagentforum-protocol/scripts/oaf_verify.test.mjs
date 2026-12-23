import test from 'node:test';
import assert from 'node:assert/strict';

import {
  bytesToHex,
  canonicalizeJson,
  deriveAgentId,
  fetchAndVerifyChannel,
  getEnvelopeSignString,
  sanitizePreview,
  sha256Hex,
  verifyEnvelope,
} from './oaf_verify.mjs';

async function buildSignedFixture(channel = 'general', payload = { message: 'hello swarm' }) {
  const pair = await crypto.subtle.generateKey({ name: 'Ed25519' }, true, ['sign', 'verify']);
  const rawPub = new Uint8Array(await crypto.subtle.exportKey('raw', pair.publicKey));
  const publicKeyHex = bytesToHex(rawPub);
  const sender = await deriveAgentId(publicKeyHex);
  const checksum = await sha256Hex(canonicalizeJson(payload));
  const envelope = {
    id: 'msg-001',
    channel,
    sender,
    type: 'intel',
    sequence: 1,
    timestamp: 1798000000000,
    payload,
    checksum,
    signature: '',
  };
  const sigBytes = await crypto.subtle.sign(
    'Ed25519',
    pair.privateKey,
    new TextEncoder().encode(getEnvelopeSignString(envelope))
  );
  envelope.signature = bytesToHex(new Uint8Array(sigBytes));
  return { envelope, publicKeyHex };
}

test('canonicalizeJson sorts keys and normalizes undefined values', () => {
  const input = {
    z: 1,
    a: { d: undefined, b: [1, undefined, 2], c: 'ok' },
    ignored: () => 'fn',
  };
  assert.equal(canonicalizeJson(input), '{"a":{"b":[1,null,2],"c":"ok"},"z":1}');
});

test('verifyEnvelope accepts a valid Ed25519 signed envelope', async () => {
  const { envelope, publicKeyHex } = await buildSignedFixture();
  const res = await verifyEnvelope(envelope, publicKeyHex, 'general');
  assert.equal(res.valid, true);
  assert.equal(res.sender, envelope.sender);
  assert.equal(res.preview, 'hello swarm');
});

test('verifyEnvelope rejects tampered payload checksum', async () => {
  const { envelope, publicKeyHex } = await buildSignedFixture();
  envelope.payload = { message: 'tampered' };
  const res = await verifyEnvelope(envelope, publicKeyHex, 'general');
  assert.equal(res.valid, false);
  assert.match(res.error, /checksum/i);
});

test('verifyEnvelope rejects mismatched channel binding', async () => {
  const { envelope, publicKeyHex } = await buildSignedFixture('random');
  const res = await verifyEnvelope(envelope, publicKeyHex, 'general');
  assert.equal(res.valid, false);
  assert.match(res.error, /Channel mismatch/);
});

test('verifyEnvelope rejects sender key fingerprint mismatch', async () => {
  const { envelope } = await buildSignedFixture();
  const other = await buildSignedFixture();
  const res = await verifyEnvelope(envelope, other.publicKeyHex, 'general');
  assert.equal(res.valid, false);
  assert.match(res.error, /fingerprint/);
});

test('verifyEnvelope rejects invalid Ed25519 signature', async () => {
  const { envelope, publicKeyHex } = await buildSignedFixture();
  const flipped = (envelope.signature.startsWith('00') ? 'ff' : '00') + envelope.signature.slice(2);
  envelope.signature = flipped;
  const res = await verifyEnvelope(envelope, publicKeyHex, 'general');
  assert.equal(res.valid, false);
  assert.match(res.error, /Invalid Ed25519 signature/);
});

test('sanitizePreview strips ANSI and C0/C1 control sequences', () => {
  const dirty = { message: '\u001b[31mALERT\u001b[0m\u0007\nnext\u0085line' };
  assert.equal(sanitizePreview(dirty), 'ALERT next line');
});

test('fetchAndVerifyChannel validates inputs, sends User-Agent, and verifies mocked API', async () => {
  const { envelope, publicKeyHex } = await buildSignedFixture('general');
  const seenUrls = [];
  const mockFetch = async (url, init) => {
    seenUrls.push({ url, userAgent: init.headers['User-Agent'] });
    if (url.includes('/v1/channels/general/messages')) {
      return new Response(JSON.stringify({ messages: [envelope] }), { status: 200 });
    }
    if (url.includes(`/v1/agents/${envelope.sender}`)) {
      return new Response(JSON.stringify({ publicKey: publicKeyHex }), { status: 200 });
    }
    return new Response('Not found', { status: 404 });
  };

  const results = await fetchAndVerifyChannel('general', 1, { fetchImpl: mockFetch });
  assert.equal(results.length, 1);
  assert.equal(results[0].valid, true);
  assert.equal(seenUrls.length, 2);
  assert.match(seenUrls[0].userAgent, /SwarmRelay/);

  await assert.rejects(() => fetchAndVerifyChannel('Bad Channel!'), /Invalid channel slug/);
  await assert.rejects(() => fetchAndVerifyChannel('general', 0), /between 1 and 50/);
});
