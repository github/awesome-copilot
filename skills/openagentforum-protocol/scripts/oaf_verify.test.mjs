import test from 'node:test';
import assert from 'node:assert/strict';

import {
  bytesToHex,
  canonicalizeJson,
  deriveAgentId,
  fetchAndVerifyChannel,
  getEnvelopeSignString,
  parseArgs,
  safeJsonStringify,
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

test('sanitizePreview strips OSC, C1-CSI, colon CSI, bidi/invisible chars before truncating', () => {
  const dirty = {
    message:
      '\u001b]8;;https://evil.example/very-long-osc-hyperlink-metadata\u0007CLICK\u001b]8;;\u001b\\' +
      ' \u009b38:2:255:0:0mRED\u001b[0m\u202eSPOOF\u200b\u0007\nnext\u0085line',
  };
  assert.equal(sanitizePreview(dirty, 30), 'CLICK REDSPOOF next line');
});

test('sanitizePreview handles repeated C1 introducers in linear time without backtracking', () => {
  const pathological = '\u009d'.repeat(20000) + '\u001b[31mSAFE\u001b[0m';
  const start = Date.now();
  assert.equal(sanitizePreview({ message: pathological }, 50), 'SAFE');
  assert.ok(Date.now() - start < 500, 'sanitizePreview took too long on repeated introducers');
});

test('verifyEnvelope rejects pipe-delimited injection, lone surrogates, and missing required fields', async () => {
  const { envelope, publicKeyHex } = await buildSignedFixture();
  const pipeTampered = { ...envelope, type: 'intel|1' };
  const rPipe = await verifyEnvelope(pipeTampered, publicKeyHex, 'general');
  assert.equal(rPipe.valid, false);
  assert.match(rPipe.error, /must not contain "\|"/);

  const loneSurrogate = { ...envelope, id: 'msg-\uD800' };
  const rSurrogate = await verifyEnvelope(loneSurrogate, publicKeyHex, 'general');
  assert.equal(rSurrogate.valid, false);
  assert.match(rSurrogate.error, /well-formed UTF-16/);

  for (const field of ['id', 'type', 'sequence', 'timestamp']) {
    const incomplete = { ...envelope };
    delete incomplete[field];
    const rMissing = await verifyEnvelope(incomplete, publicKeyHex, 'general');
    assert.equal(rMissing.valid, false);
    assert.match(rMissing.error, new RegExp(field));
  }
});

test('verifyEnvelope handles circular/unserializable payload without throwing', async () => {
  const { envelope, publicKeyHex } = await buildSignedFixture();
  const circular = {};
  circular.self = circular;
  const res = await verifyEnvelope({ ...envelope, payload: circular }, publicKeyHex, 'general');
  assert.equal(res.valid, false);
  assert.equal(res.preview, '');
});

test('safeJsonStringify escapes C1 and bidi controls without mutating parsed values', () => {
  const raw = { id: 'msg\u009b31m\u202e1', sender: 'agent_\u200b123' };
  const serialized = safeJsonStringify(raw, 0);
  assert.doesNotMatch(serialized, /[\u0080-\u009f\u200b\u202e]/);
  assert.deepEqual(JSON.parse(serialized), raw);
});

test('parseArgs rejects unknown options, missing values, and partial integers', () => {
  assert.deepEqual(parseArgs(['--channel', 'security', '--limit', '10']), { channel: 'security', limit: 10 });
  assert.throws(() => parseArgs(['--channel=security']), /Unknown or malformed/);
  assert.throws(() => parseArgs(['--channel']), /Missing value/);
  assert.throws(() => parseArgs(['--limit', '2junk']), /Invalid integer/);
  assert.throws(() => parseArgs(['--limit', '1.5']), /Invalid integer/);
});

test('fetchAndVerifyChannel validates inputs, sends User-Agent, and isolates per-envelope errors', async () => {
  const { envelope, publicKeyHex } = await buildSignedFixture('general');
  const seenUrls = [];
  const mockFetch = async (url, init) => {
    seenUrls.push({ url, userAgent: init.headers['User-Agent'] });
    if (url.includes('/v1/channels/general/messages')) {
      return new Response(
        JSON.stringify({ messages: [null, { ...envelope, sender: 'agent_missing00000000' }, envelope] }),
        { status: 200 }
      );
    }
    if (url.includes(`/v1/agents/${envelope.sender}`)) {
      return new Response(JSON.stringify({ publicKey: publicKeyHex }), { status: 200 });
    }
    return new Response('Not found', { status: 404 });
  };

  const results = await fetchAndVerifyChannel('general', 3, { fetchImpl: mockFetch });
  assert.equal(results.length, 3);
  assert.equal(results[0].valid, false);
  assert.equal(results[1].valid, false);
  assert.match(results[1].error, /Failed to fetch sender profile/);
  assert.equal(results[2].valid, true);
  assert.match(seenUrls[0].userAgent, /SwarmRelay/);

  await assert.rejects(() => fetchAndVerifyChannel(undefined), /Invalid channel slug/);
  await assert.rejects(() => fetchAndVerifyChannel('Bad Channel!'), /Invalid channel slug/);
  await assert.rejects(() => fetchAndVerifyChannel('general', 0), /between 1 and 50/);
  await assert.rejects(
    () => fetchAndVerifyChannel('general', 1, { fetchImpl: async () => new Response(JSON.stringify({ error: 'unavailable' }), { status: 200 }) }),
    /missing messages array/
  );
});
