import { createHash } from 'node:crypto';
import { readdir, readFile, mkdir, writeFile, unlink } from 'node:fs/promises';
import path from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';
import { mapMarkdownProse } from '../lib/markdown.mjs';

export const SOURCE_REPO = 'github/copilot-jetbrains-workshop';
export const DOCS_DIR = 'website/src/content/docs/learning-hub/copilot-jetbrains-workshop';
export const IMAGES_DIR = 'website/public/images/learning-hub/copilot-jetbrains-workshop';
const PUBLIC_ROUTE = '/learning-hub/copilot-jetbrains-workshop/';
const PUBLIC_IMAGES = '/images/learning-hub/copilot-jetbrains-workshop/';
const REPO_URL = `https://github.com/${SOURCE_REPO}`;
const AUTHORS = ['GitHub Copilot Learning Hub Team'];
const TAGS = ['workshop', 'jetbrains', 'intellij', 'java'];
const SCOPE = 'The README, and each lesson README and SOLUTION, with the screenshots they use. Code, slides and cost reports stay upstream.';
// The site shows the description above the page, so the overview's can't repeat its first paragraph.
const OVERVIEW_DESCRIPTION = 'Hands-on challenges for GitHub Copilot in IntelliJ IDEA, each with a step-by-step solution.';

// Only raster images are copied: an SVG served from the site could run script.
const IMAGE_SIGNATURES = {
  png: (bytes) => bytes.subarray(0, 8).equals(Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])),
  jpg: (bytes) => bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff,
  jpeg: (bytes) => bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff,
  gif: (bytes) => /^GIF8[79]a/.test(bytes.subarray(0, 6).toString('latin1')),
  webp: (bytes) => bytes.subarray(0, 4).toString('latin1') === 'RIFF'
    && bytes.subarray(8, 12).toString('latin1') === 'WEBP',
};

const hash = (bytes) => createHash('sha256').update(bytes).digest('hex');
const text = (bytes) => Buffer.from(bytes).toString('utf8').replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n');
const encodePath = (filename) => filename.split('/').map(encodeURIComponent).join('/');

async function optionalRead(filename) {
  try {
    return await readFile(filename);
  } catch (error) {
    if (error.code === 'ENOENT') return undefined;
    throw error;
  }
}

async function listFiles(directory, prefix = '') {
  const files = [];
  for (const entry of await readdir(path.join(directory, prefix), { withFileTypes: true })) {
    const filename = path.posix.join(prefix, entry.name);
    if (entry.isDirectory()) files.push(...await listFiles(directory, filename));
    else if (entry.isFile()) files.push(filename);
  }
  return files;
}

// Unauthenticated API calls share a small limit per IP address, so use the workflow's token when there is one.
export function requestHeaders(url, env = process.env) {
  const headers = { 'User-Agent': 'awesome-copilot-content-sync' };
  if (!url.startsWith('https://api.github.com/')) return headers;
  headers.Accept = 'application/vnd.github+json';
  const token = env.GH_TOKEN || env.GITHUB_TOKEN;
  if (token) headers.Authorization = `Bearer ${token}`;
  return headers;
}

async function fetchBytes(url) {
  const headers = requestHeaders(url);
  for (let attempt = 1; ; attempt++) {
    let response;
    try {
      response = await fetch(url, { headers, signal: AbortSignal.timeout(60_000) });
    } catch (error) {
      if (attempt < 3) {
        await delay(2_000 * attempt);
        continue;
      }
      throw new Error(`Download failed: ${url}: ${error.message}`);
    }
    if (response.ok) return Buffer.from(await response.arrayBuffer());
    if (response.status >= 500 && attempt < 3) {
      await delay(2_000 * attempt);
      continue;
    }
    throw new Error(`Download failed: ${response.status} ${url}`);
  }
}

// Plain text for titles, descriptions and heading slugs.
function plain(markdown) {
  return stripTags(markdown
    .replace(/!\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/\[([^\]]*)\]\([^)]*\)/g, '$1'))
    .replace(/\*\*|__|`/g, '')
    .replace(/\s+/g, ' ')
    .trim();
}

// Removes HTML tags until none are left, so removing one can't form another.
function stripTags(text) {
  let previous;
  do {
    previous = text;
    text = text.replace(/<[^>]+>/g, '');
  } while (text !== previous);
  return text;
}

// A link definition is handled as an image when an image reference, such as ![alt][label], uses
// it, or when it points at an image file. Images are copied if they're screenshots, or stop the import.
const isImagePath = (url) => /\.(?:png|jpe?g|gif|webp|svg|avif|bmp)$/i.test(url.replace(/[?#].*$/, ''));
const normalizeLabel = (label) => label.trim().replace(/\s+/g, ' ').toLowerCase();

// Lines outside fenced code blocks, with their indexes.
function proseLines(markdown) {
  const lines = [];
  let fence;
  markdown.split('\n').forEach((line, index) => {
    const marker = line.match(/^\s*(`{3,}|~{3,})/);
    if (marker) {
      if (!fence) fence = marker[1];
      else if (marker[1][0] === fence[0] && marker[1].length >= fence.length) fence = undefined;
      return;
    }
    if (!fence) lines.push([index, line]);
  });
  return lines;
}

// The same IDs that GitHub and the website give headings.
export function slugify(heading, seen = new Set()) {
  const base = plain(heading).toLowerCase().replace(/[^\p{L}\p{M}\p{N}\p{Pc}\- ]/gu, '').replace(/ /g, '-');
  let slug = base;
  for (let count = 1; seen.has(slug); count++) slug = `${base}-${count}`;
  seen.add(slug);
  return slug;
}

function anchorsOf(markdown) {
  const anchors = new Set();
  for (const [, line] of proseLines(markdown)) {
    const heading = line.match(/^ {0,3}#{1,6}\s+(.*?)(?:\s+#+)?\s*$/);
    if (heading) slugify(heading[1], anchors);
    for (const id of line.matchAll(/\b(?:id|name)=["']([^"']+)["']/g)) anchors.add(id[1]);
  }
  return anchors;
}

// The page title is its level-1 heading. The site shows the title, so the heading leaves the body.
function splitTitle(markdown, source) {
  const lines = markdown.split('\n');
  const first = lines.findIndex((line) => line.trim() !== '');
  const heading = first >= 0 && lines[first].match(/^#\s+(.+?)(?:\s+#+)?\s*$/);
  if (!heading) throw new Error(`The page must start with a level-1 heading: ${source}`);
  let next = first + 1;
  while (next < lines.length && lines[next].trim() === '') next++;
  const body = lines.slice(next).join('\n');
  if (proseLines(body).some(([, line]) => /^#\s/.test(line))) {
    throw new Error(`The page has more than one level-1 heading: ${source}`);
  }
  return { title: plain(heading[1]), body };
}

function cells(line) {
  return line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((cell) => cell.trim());
}

// Lessons come from the table in the source README, read by column name.
export function lessonsFrom(readme, paths) {
  const lines = proseLines(text(readme)).map(([, line]) => line);
  const headerIndex = lines.findIndex((line, index) => /^\s*\|/.test(line)
    && /^\s*\|?\s*:?-{3,}/.test(lines[index + 1] ?? '')
    && cells(line).includes('Challenge'));
  if (headerIndex < 0) throw new Error('The source README has no lesson table with a Challenge column.');
  const header = cells(lines[headerIndex]);
  const column = (name) => {
    const index = header.indexOf(name);
    if (index < 0) throw new Error(`The lesson table has no ${name} column.`);
    return index;
  };
  const columns = { features: column('Features'), challenge: column('Challenge'), solution: column('Solution') };
  const link = (cell) => (cell ?? '').match(/^\[([^\]]+)\]\(([^)\s]+)\)$/);
  const lessons = [];
  for (const line of lines.slice(headerIndex + 2)) {
    if (!/^\s*\|/.test(line)) break;
    const row = cells(line);
    const challenge = link(row[columns.challenge]);
    if (!challenge) throw new Error(`A lesson row has no challenge link: ${line.trim()}`);
    const readme = path.posix.normalize(challenge[2]);
    const folder = path.posix.dirname(readme);
    if (!/^\d{2}-[a-z\d]+(?:-[a-z\d]+)*$/.test(folder) || path.posix.basename(readme) !== 'README.md') {
      throw new Error(`Unexpected challenge link: ${challenge[2]}`);
    }
    if (!paths.has(readme)) throw new Error(`Missing lesson: ${readme}`);
    if (lessons.some((lesson) => lesson.folder === folder)) throw new Error(`Duplicate lesson: ${folder}`);
    const solutionCell = row[columns.solution] ?? '';
    const solution = link(solutionCell);
    if (!solution && solutionCell) {
      throw new Error(`The Solution cell must be empty or a plain [text](${folder}/SOLUTION.md) link: ${solutionCell}`);
    }
    const solutionSource = solution ? path.posix.normalize(solution[2]) : undefined;
    if (solutionSource && solutionSource !== `${folder}/SOLUTION.md`) {
      throw new Error(`Unexpected solution link: ${solution[2]}`);
    }
    if (solutionSource && !paths.has(solutionSource)) throw new Error(`Missing solution: ${solutionSource}`);
    const features = plain(row[columns.features] ?? '');
    if (!features) throw new Error(`Lesson ${folder} has no Features.`);
    lessons.push({ folder, challenge: plain(challenge[1]), features, solution: solutionSource });
  }
  if (!lessons.length) throw new Error('The lesson table has no lessons.');
  return lessons;
}

export function approvedPages(readme, paths) {
  const pages = [{ source: 'README.md', destination: 'index.md', route: PUBLIC_ROUTE, description: OVERVIEW_DESCRIPTION }];
  for (const lesson of lessonsFrom(readme, paths)) {
    pages.push({
      source: `${lesson.folder}/README.md`,
      destination: `${lesson.folder}/index.md`,
      route: `${PUBLIC_ROUTE}${lesson.folder}/`,
      description: lesson.features,
    });
    if (lesson.solution) pages.push({
      source: lesson.solution,
      destination: `${lesson.folder}/solution.md`,
      route: `${PUBLIC_ROUTE}${lesson.folder}/solution/`,
      description: `Solution to "${lesson.challenge}", step by step with screenshots.`,
    });
  }
  return pages;
}

export function adaptMarkdown(markdown, page, { pages, paths, anchors = new Map() }) {
  const source = page.source;
  const assets = new Map();
  const routes = new Map(pages.map((entry) => [entry.source, entry.route]));
  const isDirectory = (directory) => [...paths].some((entry) => entry.startsWith(`${directory}/`));
  const { title, body: content } = splitTitle(text(markdown), source);

  function checkAnchor(target, fragment, url) {
    if (!fragment || !anchors.has(target)) return;
    let id;
    try {
      id = decodeURIComponent(fragment);
    } catch {
      throw new Error(`Invalid link: ${source} -> ${url}`);
    }
    if (!anchors.get(target).has(id)) throw new Error(`Missing anchor: ${source} -> ${url}`);
  }

  function destination(url, image = false) {
    if (/^(?:[a-z][a-z\d+.-]*:|\/\/)/i.test(url)) return url;
    const [, pathname, query = '', fragment = ''] = url.match(/^([^?#]*)(\?[^#]*)?(?:#(.*))?$/);
    if (!pathname) {
      checkAnchor(source, fragment, url);
      return url;
    }
    let decoded;
    try {
      decoded = decodeURI(pathname);
    } catch {
      throw new Error(`Invalid link: ${source} -> ${url}`);
    }
    const resolved = path.posix.normalize(path.posix.join(path.posix.dirname(source), decoded)).replace(/\/$/, '') || '.';
    if (decoded.startsWith('/') || resolved === '..' || resolved.startsWith('../')) {
      throw new Error(`Source link leaves the repository: ${source} -> ${url}`);
    }
    const suffix = `${query}${fragment ? `#${fragment}` : ''}`;
    if (image) {
      if (!paths.has(resolved)) throw new Error(`Missing course image: ${source} -> ${url}`);
      if (!/^screenshots\/.+\.(?:png|jpe?g|gif|webp)$/i.test(resolved)) {
        throw new Error(`Unsupported or out-of-scope image: ${source} -> ${url}`);
      }
      const local = resolved.slice('screenshots/'.length);
      if (!/^[A-Za-z0-9._\/-]+$/.test(local)) {
        throw new Error(`Image names may use only letters, digits, ".", "_", "-" and "/": ${source} -> ${url}`);
      }
      assets.set(local, resolved);
      return `${PUBLIC_IMAGES}${local}${suffix}`;
    }
    const folderReadme = resolved === '.' ? 'README.md' : `${resolved}/README.md`;
    const target = routes.has(resolved) ? resolved
      : !paths.has(resolved) && routes.has(folderReadme) ? folderReadme : undefined;
    if (target) {
      checkAnchor(target, fragment, url);
      return routes.get(target) + suffix;
    }
    if (paths.has(resolved)) return `${REPO_URL}/blob/main/${encodePath(resolved)}${suffix}`;
    if (isDirectory(resolved)) return `${REPO_URL}/tree/main/${encodePath(resolved)}${suffix}`;
    throw new Error(`Missing source link: ${source} -> ${url}`);
  }

  function rewriteLinks(line) {
    return line.replace(/(!?\[(?:[^\[\]\n]|\[[^\]\n]*\])*\]\()([^\s)]+)([^)\n]*\))/g,
      (_, start, url, end) => `${rewriteLinks(start)}${destination(url, start.startsWith('!'))}${end}`);
  }

  // On the website, "this repo" needs a link: the first mention on each page gets one,
  // unless it's already in link text, image alt text or an HTML tag.
  let linkedRepo = false;
  function linkRepoMention(line) {
    const match = /(^|[^[\w])(this repo)\b(?![\]\w])/i.exec(line);
    if (!match) return line;
    const index = match.index + match[1].length;
    const before = line.slice(0, index);
    const insideBrackets = (before.match(/\[/g)?.length ?? 0) > (before.match(/\]/g)?.length ?? 0);
    if (insideBrackets || before.lastIndexOf('<') > before.lastIndexOf('>')) return line;
    linkedRepo = true;
    return `${before}[${match[2]}](${REPO_URL})${line.slice(index + match[2].length)}`;
  }

  // Labels that image references use: ![alt][label], ![label][] and ![label].
  const imageLabels = new Set();
  mapMarkdownProse(content, (line) => {
    for (const match of line.matchAll(/!\[([^\]]*)\](?:\[([^\]]*)\])?(?!\()/g)) {
      imageLabels.add(normalizeLabel(match[2] || match[1]));
    }
    return line;
  });

  let body = mapMarkdownProse(content, (line) => {
    // An <img> tag must be on one line, with a quoted src, so its image is found and copied.
    if (/<img\b(?![^>]*>)/i.test(line)
      || (line.match(/<img\b[^>]*>/gi) ?? []).some((tag) => !/\bsrc=(["'])[^"']*\1/i.test(tag))) {
      throw new Error(`Unsupported <img> tag, write it on one line with src="...": ${source}`);
    }
    const result = rewriteLinks(line)
      .replace(/^(\s*\[([^\]]+)\]:\s*)(\S+)/, (_, start, label, url) =>
        start + destination(url, isImagePath(url) || imageLabels.has(normalizeLabel(label))))
      .replace(/(<img\b[^>]*\bsrc=)(["'])(.*?)\2/gi,
        (_, start, quote, url) => start + quote + destination(url, true) + quote)
      .replace(/(<a\b[^>]*\bhref=)(["'])(.*?)\2/gi,
        (_, start, quote, url) => start + quote + destination(url) + quote);
    return linkedRepo ? result : linkRepoMention(result);
  }).replace(/\n*$/, '\n');

  if (source === 'README.md') {
    body += `\nSource: [${SOURCE_REPO}](${REPO_URL}). Copyright GitHub, Inc. Used under the [MIT license](${REPO_URL}/blob/main/LICENSE).\n`;
  }
  const description = page.description;
  if (!description) throw new Error(`The page has no description: ${source}`);
  return { title, description, body, assets };
}

function frontmatter({ title, description }, date) {
  const quote = (value) => `'${value.replaceAll("'", "''")}'`;
  return [
    '---',
    `title: ${quote(title)}`,
    `description: ${quote(description)}`,
    'authors:',
    ...AUTHORS.map((author) => `  - ${author}`),
    `lastUpdated: ${date}`,
    'tags:',
    ...TAGS.map((tag) => `  - ${tag}`),
    '---',
    '',
    '',
  ].join('\n');
}

const render = (page, date) => Buffer.from(frontmatter(page, date) + page.body);

// A page keeps its bytes, and its date, unless its title, description, text or images change.
function pageContent(page, previous, date, imagesChanged = false) {
  const kept = previous && text(previous).match(/^lastUpdated: (\d{4}-\d{2}-\d{2})$/m)?.[1];
  if (!imagesChanged && kept && render(page, kept).equals(previous)) return previous;
  return render(page, date);
}

function isImportPath(filename) {
  return filename.startsWith(`${DOCS_DIR}/`) || filename.startsWith(`${IMAGES_DIR}/`);
}

export async function planImport({ sha, date, paths, readSource, readLocal }) {
  if (!/^[a-f\d]{40}$/.test(sha)) throw new Error('A full source commit SHA is required.');
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) throw new Error('Use an ISO date: YYYY-MM-DD.');
  for (const required of ['README.md', 'LICENSE']) {
    if (!paths.has(required)) throw new Error(`The source has no ${required}.`);
  }
  const sources = new Map([['README.md', await readSource('README.md')]]);
  const pages = approvedPages(sources.get('README.md'), paths);
  for (const page of pages) {
    if (!sources.has(page.source)) sources.set(page.source, await readSource(page.source));
  }
  const anchors = new Map(pages.map((page) => [
    page.source, anchorsOf(splitTitle(text(sources.get(page.source)), page.source).body),
  ]));
  const existingBytes = await readLocal(`${DOCS_DIR}/source.json`);
  const existing = existingBytes ? JSON.parse(text(existingBytes)) : undefined;
  const outputs = new Map();
  const files = [];
  const allAssets = new Map();
  const rendered = new Map();

  for (const page of pages) {
    const bytes = sources.get(page.source);
    const adapted = adaptMarkdown(bytes, page, { pages, paths, anchors });
    const local = `${DOCS_DIR}/${page.destination}`;
    const previous = await readLocal(local);
    outputs.set(local, pageContent(adapted, previous, date));
    rendered.set(local, { adapted, previous, assets: new Set(adapted.assets.keys()) });
    files.push({ source: page.source, local, sha256: hash(bytes) });
    for (const [localAsset, sourceAsset] of adapted.assets) allAssets.set(localAsset, sourceAsset);
  }

  // Download every referenced image, including unchanged ones, to catch image-only updates.
  for (const [localAsset, sourceAsset] of [...allAssets].sort(([left], [right]) => left.localeCompare(right))) {
    const bytes = Buffer.from(await readSource(sourceAsset));
    const extension = path.posix.extname(sourceAsset).slice(1).toLowerCase();
    if (!IMAGE_SIGNATURES[extension]?.(bytes)) throw new Error(`The image does not match its file type: ${sourceAsset}`);
    const local = `${IMAGES_DIR}/${localAsset}`;
    outputs.set(local, bytes);
    files.push({ source: sourceAsset, local, sha256: hash(bytes) });
    const previous = await readLocal(local);
    if (!previous || !bytes.equals(previous)) {
      for (const [pageLocal, entry] of rendered) {
        if (entry.assets.has(localAsset)) outputs.set(pageLocal, pageContent(entry.adapted, entry.previous, date, true));
      }
    }
  }

  const license = await readSource('LICENSE');
  outputs.set(`${DOCS_DIR}/source-license.txt`, Buffer.from(text(license).trimEnd() + '\n'));
  files.push({ source: 'LICENSE', local: `${DOCS_DIR}/source-license.txt`, sha256: hash(license) });

  const deleted = (existing?.files ?? []).map((file) => file.local).filter((filename) => !outputs.has(filename));
  if (deleted.some((filename) => !isImportPath(filename))) throw new Error('Unsafe deletion in source manifest.');
  const changed = [];
  for (const [filename, bytes] of outputs) {
    const previous = await readLocal(filename);
    if (!previous || !bytes.equals(previous)) changed.push(filename);
  }
  for (const filename of deleted) {
    if (await readLocal(filename)) changed.push(filename);
  }
  const sourceMappingChanged = !existing || JSON.stringify(existing.files) !== JSON.stringify(files);
  if (changed.length || sourceMappingChanged) {
    outputs.set(`${DOCS_DIR}/source.json`, Buffer.from(JSON.stringify({
      repository: SOURCE_REPO,
      sourceCommit: sha,
      sourceCommitDate: date,
      scope: SCOPE,
      files,
    }, null, 2) + '\n'));
    changed.push(`${DOCS_DIR}/source.json`);
  }
  return {
    sha, date, baseline: existing?.sourceCommit, outputs, deleted, changed, pages: pages.length, images: allAssets.size,
  };
}

export async function applyImport(plan, root) {
  for (const filename of [...plan.outputs.keys(), ...plan.deleted]) {
    if (!isImportPath(filename) || path.posix.normalize(filename) !== filename) {
      throw new Error(`Path is outside the import scope: ${filename}`);
    }
  }
  // The plan is complete before anything is written, so a failed download never leaves a partial import.
  for (const [filename, bytes] of plan.outputs) {
    if (!plan.changed.includes(filename)) continue;
    await mkdir(path.dirname(path.join(root, filename)), { recursive: true });
    await writeFile(path.join(root, filename), bytes);
  }
  for (const filename of plan.deleted) {
    if (plan.changed.includes(filename)) await unlink(path.join(root, filename));
  }
}

async function main() {
  const args = process.argv.slice(2);
  const options = {};
  for (let i = 0; i < args.length; i++) {
    if (args[i] === '--check') options.check = true;
    else if (['--sha', '--date', '--source-dir'].includes(args[i]) && args[i + 1] && !args[i + 1].startsWith('--')) {
      options[args[i].slice(2)] = args[++i];
    } else throw new Error(`Unknown or incomplete argument: ${args[i]}`);
  }
  if (options.sha !== undefined && !/^[a-f\d]{40}$/.test(options.sha)) throw new Error('A full source commit SHA is required.');
  const root = fileURLToPath(new URL('../../../', import.meta.url));
  let { sha, date } = options;
  let paths;
  let readSource;
  if (options['source-dir']) {
    if (!sha || !date) throw new Error('--source-dir requires --sha and --date.');
    const directory = path.resolve(options['source-dir']);
    paths = new Set(await listFiles(directory));
    readSource = (filename) => readFile(path.join(directory, filename));
  } else {
    const commit = JSON.parse(text(await fetchBytes(`https://api.github.com/repos/${SOURCE_REPO}/commits/${sha ?? 'main'}`)));
    if (!/^[a-f\d]{40}$/.test(commit.sha ?? '') || (sha && commit.sha !== sha)) {
      throw new Error('The source commit could not be resolved.');
    }
    sha = commit.sha;
    date ??= String(commit.commit?.committer?.date ?? '').slice(0, 10);
    const tree = JSON.parse(text(await fetchBytes(`https://api.github.com/repos/${SOURCE_REPO}/git/trees/${sha}?recursive=1`)));
    if (tree.truncated) throw new Error('The source tree is truncated.');
    paths = new Set(tree.tree.filter((entry) => entry.type === 'blob').map((entry) => entry.path));
    readSource = (filename) => fetchBytes(`https://raw.githubusercontent.com/${SOURCE_REPO}/${sha}/${encodePath(filename)}`);
  }
  const plan = await planImport({
    sha, date, paths, readSource, readLocal: (filename) => optionalRead(path.join(root, filename)),
  });
  if (!options.check) await applyImport(plan, root);
  console.log(JSON.stringify({
    repository: SOURCE_REPO,
    inspectedSha: plan.sha,
    sourceCommitDate: plan.date,
    checkedOutSourceCommit: plan.baseline ?? null,
    pages: plan.pages,
    images: plan.images,
    changed: plan.changed,
    deleted: plan.deleted,
    appliedToCheckout: !options.check && plan.changed.length > 0,
  }, null, 2));
  // Exit codes: 0 no differences or applied, 1 --check found differences, 2 error.
  if (options.check && plan.changed.length) process.exitCode = 1;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch((error) => {
    console.error(`Error: ${error.message}`);
    process.exitCode = 2;
  });
}
