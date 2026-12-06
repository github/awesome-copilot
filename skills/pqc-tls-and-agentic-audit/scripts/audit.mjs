#!/usr/bin/env node
/**
 * Read-Only Post-Quantum TLS (ML-KEM / NIST P-256 / DNSSEC Alg 13) &
 * Agentic/GEO Readiness (AI crawlers, /llms.txt, /.well-known, JSON-LD) Auditor.
 *
 * Zero npm dependencies, zero API keys, zero proxies, strictly read-only.
 * Enforces DNS-resolved SSRF protection and 3-hop manual redirect validation.
 *
 * Usage:
 *   node scripts/audit.mjs --domain stripe.com
 *   node scripts/audit.mjs --domain anthropic.com --mode pqc
 *   node scripts/audit.mjs --domain cloudflare.com --mode agentic
 */
import dns from 'node:dns/promises';
import tls from 'node:tls';

const BLOCKED_TLD_RE = /\.(ru|by|su|xn--p1ai|xn--90ais)$/i;
const SSRF_HOST_RE = /(?:^|\.)(?:localhost|local|internal|lan|home|arpa|nip\.io|xip\.io|sslip\.io|localtest\.me)$/i;
const IPV4_RE = /^(?:\d{1,3}\.){3}\d{1,3}$/;
const IP_EMBEDDED_RE = /(?:^|[^0-9])(?:127|10|169\.254|192\.168|172\.(?:1[6-9]|2\d|3[01])|0)(?:\.\d{1,3}){2,3}/;

const AI_CRAWLERS = [
  'GPTBot',
  'OAI-SearchBot',
  'ClaudeBot',
  'PerplexityBot',
  'Google-Extended',
  'Applebot-Extended',
];

function isPrivateOrReservedIp(rawIp) {
  const ip = String(rawIp || '').trim().toLowerCase().replace(/^::ffff:/, '');
  if (!ip) return true;
  if (IPV4_RE.test(ip)) {
    const [a, b] = ip.split('.').map(Number);
    if (a === 0 || a === 10 || a === 127 || a >= 224) return true;
    if (a === 169 && b === 254) return true;
    if (a === 172 && b >= 16 && b <= 31) return true;
    if (a === 192 && b === 168) return true;
    if (a === 100 && b >= 64 && b <= 127) return true;
    return false;
  }
  if (ip === '::' || ip === '::1') return true;
  if (/^(?:fc|fd|fe[89ab]|ff)/i.test(ip)) return true;
  return false;
}

function normalizeHost(raw) {
  return String(raw || '')
    .trim()
    .replace(/^https?:\/\//i, '')
    .replace(/\/.*$/, '')
    .replace(/:\d+$/, '')
    .toLowerCase()
    .replace(/^\[|\]$/g, '')
    .replace(/\.+$/, '');
}

async function assertSafeResolvedHost(rawHost) {
  const host = normalizeHost(rawHost);
  if (!host || host.includes('/') || host.includes('@') || host.includes(':') || !host.includes('.')) {
    throw new Error(`Invalid public domain: ${rawHost}`);
  }
  if (BLOCKED_TLD_RE.test(host)) {
    throw new Error(`Blocked domain (${host}): unsupported TLD`);
  }
  if (SSRF_HOST_RE.test(host) || IPV4_RE.test(host) || IP_EMBEDDED_RE.test(host)) {
    throw new Error(`Blocked non-public or internal host: ${host}`);
  }
  const records = await dns.lookup(host, { all: true });
  if (!Array.isArray(records) || !records.length) {
    throw new Error(`DNS lookup returned no addresses for ${host}`);
  }
  for (const r of records) {
    if (isPrivateOrReservedIp(r.address)) {
      throw new Error(`Blocked SSRF target (${host} resolves to non-public IP)`);
    }
  }
  return host;
}

async function fetchSafeText(
  url,
  { timeoutMs = 8000, maxBytes = 256 * 1024, maxHops = 3, accept = 'text/plain,application/json,text/html;q=0.8,*/*;q=0.5' } = {}
) {
  let current = url;
  for (let hop = 0; hop <= maxHops; hop++) {
    const parsed = new URL(current);
    if (parsed.protocol !== 'https:' && parsed.protocol !== 'http:') {
      throw new Error(`Blocked non-HTTP protocol: ${parsed.protocol}`);
    }
    await assertSafeResolvedHost(parsed.hostname);
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeoutMs);
    try {
      const res = await fetch(current, {
        headers: { Accept: accept },
        redirect: 'manual',
        signal: ctrl.signal,
      });
      if (res.status >= 300 && res.status < 400 && res.headers.get('location')) {
        if (hop === maxHops) return { ok: false, status: res.status, text: '' };
        current = new URL(res.headers.get('location'), current).toString();
        continue;
      }
      const text = res.ok ? (await res.text()).slice(0, maxBytes) : '';
      return { ok: res.ok, status: res.status, text };
    } catch {
      return { ok: false, status: 0, text: '' };
    } finally {
      clearTimeout(timer);
    }
  }
  return { ok: false, status: 0, text: '' };
}

function probeTlsSocket(host, timeoutMs = 6000) {
  return new Promise((resolve, reject) => {
    const socket = tls.connect({ host, port: 443, servername: host, rejectUnauthorized: true }, () => {
      const cert = socket.getPeerCertificate();
      const eph = socket.getEphemeralKeyInfo?.() || {};
      const protocol = socket.getProtocol();
      const cipher = socket.getCipher()?.name || null;
      socket.end();
      resolve({
        protocol,
        cipher,
        keyExchange: eph.name || eph.type || null,
        keyExchangeBits: eph.size || null,
        certCurve: cert.asn1Curve || cert.nistCurve || null,
        certKeyBits: cert.bits || null,
        certIssuer: cert.issuer?.O || cert.issuer?.CN || null,
      });
    });
    socket.setTimeout(timeoutMs, () => {
      socket.destroy();
      reject(new Error(`TLS timeout connecting to ${host}:443`));
    });
    socket.on('error', reject);
  });
}

async function probeDnssecKeys(host) {
  const apex = host.replace(/^www\./, '');
  const res = await fetchSafeText(`https://cloudflare-dns.com/dns-query?name=${encodeURIComponent(apex)}&type=DNSKEY`, {
    timeoutMs: 5000,
    maxBytes: 64 * 1024,
    maxHops: 1,
    accept: 'application/dns-json',
  });
  if (!res.ok) return { enabled: false, algorithms: [], usesP256Alg13: false };
  try {
    const j = JSON.parse(res.text);
    const answers = (j.Answer || []).filter(a => a.type === 48);
    const algs = [...new Set(answers.map(a => Number(String(a.data || '').split(/\s+/)[2])).filter(Boolean))];
    return { enabled: answers.length > 0, algorithms: algs, usesP256Alg13: algs.includes(13) };
  } catch {
    return { enabled: false, algorithms: [], usesP256Alg13: false };
  }
}

async function auditPqc(host) {
  const t0 = Date.now();
  const [tlsInfo, dnssec] = await Promise.all([probeTlsSocket(host), probeDnssecKeys(host)]);
  const kex = String(tlsInfo.keyExchange || '');
  const pqcHybridKex = /mlkem|kyber/i.test(kex);
  const leafUsesP256 = /prime256v1|secp256r1|p-256/i.test(String(tlsInfo.certCurve || ''));
  let score = 0;
  if (tlsInfo.protocol === 'TLSv1.3') score += 30;
  if (pqcHybridKex) score += 45;
  if (!leafUsesP256) score += 15;
  if (!dnssec.usesP256Alg13) score += 10;
  return {
    domain: host,
    latencyMs: Date.now() - t0,
    pqcReadinessScore: score,
    grade: score >= 85 ? 'A' : score >= 70 ? 'B' : score >= 45 ? 'C' : 'D',
    pqcHybridKex,
    leafUsesP256,
    tls: tlsInfo,
    dnssec,
  };
}

function parseRobotsAiPolicy(robotsText) {
  const groups = new Map();
  let active = [];
  let sawRule = false;
  for (const rawLine of String(robotsText || '').split(/\r?\n/)) {
    const line = rawLine.replace(/#.*$/, '').trim();
    if (!line) {
      active = [];
      sawRule = false;
      continue;
    }
    const idx = line.indexOf(':');
    if (idx === -1) continue;
    const key = line.slice(0, idx).trim().toLowerCase();
    const val = line.slice(idx + 1).trim();
    if (key === 'user-agent') {
      if (sawRule) {
        active = [];
        sawRule = false;
      }
      const ua = val.toLowerCase();
      if (!groups.has(ua)) groups.set(ua, { allow: [], disallow: [] });
      active.push(ua);
    } else if ((key === 'allow' || key === 'disallow') && active.length) {
      sawRule = true;
      for (const ua of active) groups.get(ua)[key].push(val);
    }
  }
  const wildcard = groups.get('*') || { allow: [], disallow: [] };
  const wildcardBlocked = wildcard.disallow.includes('/') && !wildcard.allow.includes('/');
  const policy = {};
  for (const bot of AI_CRAWLERS) {
    const g = groups.get(bot.toLowerCase());
    if (g) {
      const blocked = g.disallow.includes('/') && !g.allow.includes('/');
      policy[bot] = blocked ? 'disallowed' : 'allowed_explicit';
    } else {
      policy[bot] = wildcardBlocked ? 'disallowed_wildcard' : 'allowed_default';
    }
  }
  return policy;
}

function isRealText(res) {
  if (!res.ok) return false;
  const t = res.text.trim();
  return t.length >= 15 && !/^\s*<(?:!doctype|html|head|body)/i.test(t.slice(0, 200));
}

function isRealJson(res) {
  if (!res.ok) return false;
  try {
    const p = JSON.parse(res.text);
    return Boolean(p && typeof p === 'object');
  } catch {
    return false;
  }
}

async function auditAgentic(host) {
  const t0 = Date.now();
  const base = `https://${host}`;
  const [homeRes, robotsRes, llmsRes, x402Res, agentCardRes, ucpRes, erc8004Res] = await Promise.all([
    fetchSafeText(`${base}/`),
    fetchSafeText(`${base}/robots.txt`),
    fetchSafeText(`${base}/llms.txt`),
    fetchSafeText(`${base}/.well-known/x402`),
    fetchSafeText(`${base}/.well-known/agent-card.json`),
    fetchSafeText(`${base}/.well-known/ucp`),
    fetchSafeText(`${base}/.well-known/agent-registration.json`),
  ]);

  const hasRobots = isRealText(robotsRes);
  const fallback = robotsRes.status === 404 || robotsRes.status === 410 ? 'allowed_no_robots' : `unknown_http_${robotsRes.status || 0}`;
  const aiCrawlerPolicy = hasRobots ? parseRobotsAiPolicy(robotsRes.text) : Object.fromEntries(AI_CRAWLERS.map(b => [b, fallback]));
  const allowedBots = Object.values(aiCrawlerPolicy).filter(v => v.startsWith('allowed')).length;
  const hasLlmsTxt = isRealText(llmsRes);
  const hasX402 = isRealJson(x402Res);
  const hasAgentCard = isRealJson(agentCardRes);
  const hasUcp = isRealJson(ucpRes);
  const hasErc8004 = isRealJson(erc8004Res);

  const jsonLdTypes = [];
  if (homeRes.ok) {
    for (const m of homeRes.text.matchAll(/<script[^>]+type=["']application\/ld\+json["'][^>]*>([\s\S]*?)<\/script>/gi)) {
      try {
        const parsed = JSON.parse(m[1].trim());
        const list = Array.isArray(parsed) ? parsed : parsed['@graph'] ? parsed['@graph'] : [parsed];
        for (const node of list) {
          if (node?.['@type']) {
            const types = Array.isArray(node['@type']) ? node['@type'] : [node['@type']];
            jsonLdTypes.push(...types.map(String));
          }
        }
      } catch {
        // skip malformed JSON-LD blocks
      }
    }
  }
  const uniqueJsonLd = [...new Set(jsonLdTypes)];
  let score = Math.round((allowedBots / AI_CRAWLERS.length) * 35);
  if (hasLlmsTxt) score += 25;
  if (uniqueJsonLd.length > 0) score += 20;
  if (hasAgentCard || hasX402 || hasUcp || hasErc8004) score += 20;

  return {
    domain: host,
    latencyMs: Date.now() - t0,
    agenticReadinessScore: score,
    grade: score >= 80 ? 'A' : score >= 60 ? 'B' : score >= 40 ? 'C' : 'D',
    allowedAiCrawlers: `${allowedBots}/${AI_CRAWLERS.length}`,
    aiCrawlerPolicy,
    manifests: {
      robotsTxt: hasRobots,
      llmsTxt: hasLlmsTxt,
      llmsTxtBytes: hasLlmsTxt ? Buffer.byteLength(llmsRes.text, 'utf8') : 0,
      x402: hasX402,
      agentCardA2A: hasAgentCard,
      ucpCommerce: hasUcp,
      erc8004Registration: hasErc8004,
    },
    jsonLdTypes: uniqueJsonLd,
  };
}

const argv = process.argv.slice(2);
const getArg = flag => {
  const i = argv.indexOf(flag);
  return i !== -1 ? argv[i + 1] : null;
};

const rawDomain = getArg('--domain');
const mode = (getArg('--mode') || 'all').toLowerCase();
if (!rawDomain || !['all', 'pqc', 'agentic'].includes(mode)) {
  console.error('Usage: node scripts/audit.mjs --domain <public-domain> [--mode all|pqc|agentic]');
  process.exit(1);
}

const host = await assertSafeResolvedHost(rawDomain);
const output = { domain: host, mode, auditedAt: new Date().toISOString() };
if (mode === 'all' || mode === 'pqc') output.pqc = await auditPqc(host);
if (mode === 'all' || mode === 'agentic') output.agentic = await auditAgentic(host);
console.log(JSON.stringify(output, null, 2));
