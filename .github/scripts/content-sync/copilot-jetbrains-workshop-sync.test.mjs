import assert from 'node:assert/strict';
import { test } from 'node:test';

import {
  DOCS_DIR, IMAGES_DIR, adaptMarkdown, approvedPages, lessonsFrom, planImport, requestHeaders, slugify,
} from './copilot-jetbrains-workshop-sync.mjs';

const sha = 'a'.repeat(40);
const nextSha = 'b'.repeat(40);
const date = '2026-11-30';
const REPO = 'https://github.com/github/copilot-jetbrains-workshop';
const ROUTE = '/learning-hub/copilot-jetbrains-workshop/';
const png = (marker) => Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, marker]);

const lessonRow = (number, folder, features, challenge, solution = `[Solution](${folder}/SOLUTION.md)`) =>
  `| ${number} | Topic | ${features} | [${challenge}](${folder}/README.md) | ${solution} | About 20 min |`;

function readme(rows = [
  lessonRow(1, '01-fundamentals', 'Parallel sessions, next edit suggestions', 'Two features at once'),
  lessonRow(2, '02-tooling', 'Built-in MCP server', "Free jackets: Bob's sale"),
]) {
  return [
    '# GitHub Copilot in IntelliJ IDEA: workshop',
    '',
    'Each lesson has a simple challenge, and a separate solution.',
    '',
    '<p align="center"><img src="screenshots/landing.png" alt="The workshop" width="800"></p>',
    '',
    '| Lesson | Topic | Features | Challenge | Solution | Time |',
    '|---|---|---|---|---|---|',
    ...rows,
    '',
    '## What you need',
    '',
    '- Java 25',
    '',
    '## Get started',
    '',
    'Fork this repo, then start with [lesson 1](01-fundamentals/README.md).',
    '',
    '## License',
    '',
    'See [LICENSE](LICENSE).',
    '',
  ].join('\n');
}

function fixture() {
  return new Map([
    ['README.md', Buffer.from(readme())],
    ['LICENSE', Buffer.from('MIT License\r\n\r\nCopyright GitHub, Inc.\r\n')],
    ['CONTRIBUTING.md', Buffer.from('# Contributing\n')],
    ['screenshots/landing.png', png(1)],
    ['screenshots/00-deck/unused.png', png(2)],
    ['screenshots/01-fundamentals/apply.png', png(3)],
    ['screenshots/02-tooling/apply.png', png(4)],
    ['01-fundamentals/README.md', Buffer.from([
      '# Lesson 1: Fundamentals',
      '',
      '**Two features at once** · Part 1 of 2 · [All lessons](../README.md)',
      '',
      '## Get started',
      '',
      'Open this repo in IntelliJ IDEA. You need [these](../README.md#what-you-need).',
      '',
      '![The Apply button](../screenshots/01-fundamentals/apply.png)',
      '',
      'Stuck? Read the [solution](SOLUTION.md#the-code).',
      '',
    ].join('\n'))],
    ['01-fundamentals/SOLUTION.md', Buffer.from([
      '# Lesson 1 solution: Two features at once',
      '',
      '[The challenge](README.md) · [Next lesson](../02-tooling/README.md)',
      '',
      '![The Apply button](../screenshots/01-fundamentals/apply.png)',
      '',
      '## The code',
      '',
      'Back to [the code](#the-code).',
      '',
    ].join('\n'))],
    ['01-fundamentals/src/Store.java', Buffer.from('class Store {}\n')],
    ['02-tooling/README.md', Buffer.from([
      '# Lesson 2: Tooling',
      '',
      '![Apply](../screenshots/02-tooling/apply.png)',
      '',
      'Copy the numbers into [cost-report.md](cost-report.md).',
      '',
    ].join('\n'))],
    ['02-tooling/SOLUTION.md', Buffer.from('# Lesson 2 solution: Free jackets\r\n\r\n[Back](README.md)\r\n')],
    ['02-tooling/cost-report.md', Buffer.from('| Run | AIC |\n')],
  ]);
}

function plan(source, local = new Map(), commit = sha, importDate = date, reads = []) {
  return planImport({
    sha: commit, date: importDate, paths: new Set(source.keys()),
    readSource: async (filename) => {
      reads.push(filename);
      assert.ok(source.has(filename), `Missing source: ${filename}`);
      return source.get(filename);
    },
    readLocal: async (filename) => local.get(filename),
  });
}

function applyToMap(result, previous = new Map()) {
  const local = new Map(previous);
  for (const filename of result.changed) {
    if (result.outputs.has(filename)) local.set(filename, result.outputs.get(filename));
    else local.delete(filename);
  }
  return local;
}

const page = (local, destination) => local.get(`${DOCS_DIR}/${destination}`).toString();

test('imports the overview, each challenge and solution, and only the screenshots they use', async () => {
  const source = fixture();
  const reads = [];
  const initial = await plan(source, new Map(), sha, date, reads);
  assert.equal(initial.pages, 5);
  assert.equal(initial.images, 3);
  const local = applyToMap(initial);
  assert.deepEqual([...local.keys()].sort(), [
    `${DOCS_DIR}/01-fundamentals/index.md`,
    `${DOCS_DIR}/01-fundamentals/solution.md`,
    `${DOCS_DIR}/02-tooling/index.md`,
    `${DOCS_DIR}/02-tooling/solution.md`,
    `${DOCS_DIR}/index.md`,
    `${DOCS_DIR}/source-license.txt`,
    `${DOCS_DIR}/source.json`,
    `${IMAGES_DIR}/01-fundamentals/apply.png`,
    `${IMAGES_DIR}/02-tooling/apply.png`,
    `${IMAGES_DIR}/landing.png`,
  ].sort());
  assert.ok(!reads.includes('02-tooling/cost-report.md'), 'The cost report is linked, never read');
  assert.ok(!reads.some((filename) => filename.includes('00-deck') || filename.endsWith('.java')));
  assert.deepEqual(local.get(`${IMAGES_DIR}/landing.png`), source.get('screenshots/landing.png'));
  assert.equal(local.get(`${DOCS_DIR}/source-license.txt`).toString(), 'MIT License\n\nCopyright GitHub, Inc.\n');
  assert.ok(!page(local, '02-tooling/solution.md').includes('\r'));
  const manifest = JSON.parse(local.get(`${DOCS_DIR}/source.json`));
  assert.equal(manifest.sourceCommit, sha);
  assert.equal(manifest.sourceCommitDate, date);
  assert.equal(manifest.files.length, 9);

  assert.deepEqual((await plan(source, local, sha, '2026-12-01')).changed, []);
  source.set('01-fundamentals/src/Store.java', Buffer.from('class Store { }\n'));
  assert.deepEqual((await plan(source, local, nextSha, '2026-12-01')).changed, [],
    'A commit that changes only code is a noop');
});

test('takes titles from the heading and descriptions from the lesson table', async () => {
  const local = applyToMap(await plan(fixture()));
  const lesson = page(local, '01-fundamentals/index.md');
  assert.ok(lesson.startsWith([
    '---',
    "title: 'Lesson 1: Fundamentals'",
    "description: 'Parallel sessions, next edit suggestions'",
    'authors:',
    '  - GitHub Copilot Learning Hub Team',
    'lastUpdated: 2026-11-30',
    'tags:',
    '  - workshop',
    '  - jetbrains',
    '  - intellij',
    '  - java',
    '---',
    '',
    `**Two features at once** · Part 1 of 2 · [All lessons](${ROUTE})`,
  ].join('\n')));
  assert.doesNotMatch(lesson, /^# /m);
  const overview = page(local, 'index.md');
  assert.match(overview, /^title: 'GitHub Copilot in IntelliJ IDEA: workshop'$/m);
  assert.match(overview, /^description: 'Hands-on challenges for GitHub Copilot in IntelliJ IDEA, each with a step-by-step solution\.'$/m);
  assert.ok(overview.endsWith(`\nSource: [github/copilot-jetbrains-workshop](${REPO}). Copyright GitHub, Inc. Used under the [MIT license](${REPO}/blob/main/LICENSE).\n`));
  assert.match(page(local, '02-tooling/solution.md'),
    /^description: 'Solution to "Free jackets: Bob''s sale", step by step with screenshots\.'$/m);
});

test('rewrites links and images without changing prose, code or details blocks', () => {
  const source = fixture();
  const paths = new Set(source.keys());
  const pages = approvedPages(source.get('README.md'), paths);
  const markdown = [
    '# Lesson 1: Fundamentals',
    '',
    '[All lessons](../README.md) · [Next](../02-tooling/README.md#get-started) · [Folder](../02-tooling/)',
    '[Contributing](../CONTRIBUTING.md) · [Code](src/Store.java#L1) · [Sources](src)',
    '![Apply](../screenshots/01-fundamentals/apply.png)',
    '<img src="../screenshots/landing.png" alt="Landing" width="800">',
    '[![Badge](https://img.shields.io/badge/x-y-blue)](../LICENSE)',
    '[home]: ../README.md',
    '<a href="SOLUTION.md">Solution</a> · [Docs](https://docs.github.com/copilot) · [Top](#top) · <http://localhost:8080/>',
    '',
    '   <details>',
    '   <summary>A prompt that works</summary>',
    '',
    '   > In 01-fundamentals, make SearchTests pass.',
    '',
    '   </details>',
    '',
    'Use `../README.md` and `[x](y.md)` as written.',
    '```bash',
    '[do not rewrite](../README.md)',
    'cd 01-fundamentals',
    '```',
    '',
  ].join('\n');
  const { title, body, assets } = adaptMarkdown(markdown, pages[1], { pages, paths });
  assert.equal(title, 'Lesson 1: Fundamentals');
  for (const expected of [
    `[All lessons](${ROUTE})`,
    `[Next](${ROUTE}02-tooling/#get-started)`,
    `[Folder](${ROUTE}02-tooling/)`,
    `[Contributing](${REPO}/blob/main/CONTRIBUTING.md)`,
    `[Code](${REPO}/blob/main/01-fundamentals/src/Store.java#L1)`,
    `[Sources](${REPO}/tree/main/01-fundamentals/src)`,
    '![Apply](/images/learning-hub/copilot-jetbrains-workshop/01-fundamentals/apply.png)',
    '<img src="/images/learning-hub/copilot-jetbrains-workshop/landing.png" alt="Landing" width="800">',
    `[![Badge](https://img.shields.io/badge/x-y-blue)](${REPO}/blob/main/LICENSE)`,
    `[home]: ${ROUTE}`,
    `<a href="${ROUTE}01-fundamentals/solution/">Solution</a> · [Docs](https://docs.github.com/copilot) · [Top](#top) · <http://localhost:8080/>`,
    '   <details>\n   <summary>A prompt that works</summary>\n\n   > In 01-fundamentals, make SearchTests pass.\n\n   </details>',
    'Use `../README.md` and `[x](y.md)` as written.',
    '```bash\n[do not rewrite](../README.md)\ncd 01-fundamentals\n```',
  ]) assert.ok(body.includes(expected), `Missing: ${expected}`);
  assert.deepEqual([...assets], [
    ['01-fundamentals/apply.png', 'screenshots/01-fundamentals/apply.png'],
    ['landing.png', 'screenshots/landing.png'],
  ]);
});

test('a screenshot used through a reference definition is copied like an inline one', () => {
  const source = fixture();
  const paths = new Set(source.keys());
  const pages = approvedPages(source.get('README.md'), paths);
  const { body, assets } = adaptMarkdown([
    '# Lesson 1: Fundamentals',
    '',
    '![The Apply button][apply]',
    '',
    '[apply]: ../screenshots/01-fundamentals/apply.png',
    '',
  ].join('\n'), pages[1], { pages, paths });
  assert.equal(body, [
    '![The Apply button][apply]',
    '',
    '[apply]: /images/learning-hub/copilot-jetbrains-workshop/01-fundamentals/apply.png',
    '',
  ].join('\n'));
  assert.deepEqual([...assets], [['01-fundamentals/apply.png', 'screenshots/01-fundamentals/apply.png']]);
});

test('links the first "this repo" on a page, but not in link text, alt text or tags', () => {
  const source = fixture();
  const paths = new Set(source.keys());
  const pages = approvedPages(source.get('README.md'), paths);
  const adapt = (lines) => adaptMarkdown(['# Lesson 1: Fundamentals', '', ...lines, ''].join('\n'), pages[1], { pages, paths }).body;
  assert.equal(adapt(['Fork this repo, and clone this repo.']),
    `Fork [this repo](${REPO}), and clone this repo.\n`);
  assert.equal(adapt([
    '![Open this repo](../screenshots/landing.png)',
    '<img alt="this repo" src="../screenshots/landing.png">',
    '[this repo](https://example.com)',
    'Then open this repo.',
  ]), [
    '![Open this repo](/images/learning-hub/copilot-jetbrains-workshop/landing.png)',
    '<img alt="this repo" src="/images/learning-hub/copilot-jetbrains-workshop/landing.png">',
    '[this repo](https://example.com)',
    `Then open [this repo](${REPO}).`,
    '',
  ].join('\n'));
});

test('a pending PR does not move the main baseline, and later changes still show', async () => {
  const source = fixture();
  const main = applyToMap(await plan(source));
  source.set('01-fundamentals/SOLUTION.md', Buffer.from('# Lesson 1 solution: Two features at once\n\nA typo fix.\n\n## The code\n'));
  const pendingPlan = await plan(source, main, nextSha, '2026-12-01');
  assert.equal(pendingPlan.baseline, sha);
  assert.ok(pendingPlan.changed.includes(`${DOCS_DIR}/01-fundamentals/solution.md`));
  const pending = applyToMap(pendingPlan, main);
  assert.deepEqual((await plan(source, pending, nextSha)).changed, []);
  assert.equal(JSON.parse(main.get(`${DOCS_DIR}/source.json`)).sourceCommit, sha);
  assert.ok((await plan(source, main, nextSha)).changed.length > 0);
  source.set('02-tooling/SOLUTION.md', Buffer.from('# Lesson 2 solution: Free jackets\n\nA later change.\n'));
  assert.ok((await plan(source, pending, 'c'.repeat(40))).changed.includes(`${DOCS_DIR}/02-tooling/solution.md`));
});

test('an image-only update changes the image and the date of each page that uses it', async () => {
  const source = fixture();
  const local = applyToMap(await plan(source));
  source.set('screenshots/01-fundamentals/apply.png', png(9));
  const result = await plan(source, local, nextSha, '2026-12-05');
  assert.deepEqual(result.changed.sort(), [
    `${DOCS_DIR}/01-fundamentals/index.md`,
    `${DOCS_DIR}/01-fundamentals/solution.md`,
    `${DOCS_DIR}/source.json`,
    `${IMAGES_DIR}/01-fundamentals/apply.png`,
  ].sort());
  assert.match(result.outputs.get(`${DOCS_DIR}/01-fundamentals/solution.md`).toString(), /^lastUpdated: 2026-12-05$/m);
  assert.match(result.outputs.get(`${DOCS_DIR}/index.md`).toString(), /^lastUpdated: 2026-11-30$/m);
});

test('a new description in the lesson table updates that page and its date', async () => {
  const source = fixture();
  const local = applyToMap(await plan(source));
  source.set('README.md', Buffer.from(readme([
    lessonRow(1, '01-fundamentals', 'Worktrees', 'Two features at once'),
    lessonRow(2, '02-tooling', 'Built-in MCP server', "Free jackets: Bob's sale"),
  ])));
  const result = await plan(source, local, nextSha, '2026-12-05');
  assert.deepEqual(result.changed.sort(), [
    `${DOCS_DIR}/01-fundamentals/index.md`,
    `${DOCS_DIR}/index.md`,
    `${DOCS_DIR}/source.json`,
  ].sort());
  const updated = result.outputs.get(`${DOCS_DIR}/01-fundamentals/index.md`).toString();
  assert.match(updated, /^description: 'Worktrees'$/m);
  assert.match(updated, /^lastUpdated: 2026-12-05$/m);
});

test('lessons come from the README table: removed ones are deleted, new ones are added', async () => {
  const source = fixture();
  const local = applyToMap(await plan(source));
  for (const filename of [...source.keys()]) {
    if (filename.startsWith('02-tooling/') || filename.startsWith('screenshots/02-tooling/')) source.delete(filename);
  }
  source.set('01-fundamentals/SOLUTION.md', Buffer.from('# Lesson 1 solution: Two features at once\n\n[Next](../03-secure-execution/README.md)\n\n## The code\n'));
  source.set('03-secure-execution/README.md', Buffer.from('# Lesson 3: Secure execution\n\n[All lessons](../README.md)\n'));
  source.set('README.md', Buffer.from(readme([
    lessonRow(1, '01-fundamentals', 'Parallel sessions, next edit suggestions', 'Two features at once'),
    lessonRow(3, '03-secure-execution', 'Local sandbox', 'Keep your secrets secret', ''),
  ])));
  const result = await plan(source, local, nextSha);
  assert.equal(result.pages, 4);
  assert.ok(result.outputs.has(`${DOCS_DIR}/03-secure-execution/index.md`));
  assert.ok(!result.outputs.has(`${DOCS_DIR}/03-secure-execution/solution.md`));
  assert.deepEqual(result.deleted.sort(), [
    `${DOCS_DIR}/02-tooling/index.md`,
    `${DOCS_DIR}/02-tooling/solution.md`,
    `${IMAGES_DIR}/02-tooling/apply.png`,
  ].sort());
  assert.throws(() => lessonsFrom(Buffer.from('| Lesson | Challenge | Solution |\n|---|---|---|\n| 1 | [A](01-a/README.md) | |\n'),
    new Set(['01-a/README.md'])), /no Features column/);
  assert.throws(() => lessonsFrom(Buffer.from('# No table\n'), new Set()), /no lesson table/);
});

test('bad commits, missing links and anchors, unsafe images and unsafe deletions are errors', async () => {
  await assert.rejects(plan(fixture(), new Map(), 'main'), /full source commit/);
  await assert.rejects(plan(fixture(), new Map(), sha, '30 Nov'), /ISO date/);
  const local = applyToMap(await plan(fixture()));
  const broken = (filename, content, pattern, extra = []) => {
    const source = fixture();
    source.set(filename, Buffer.from(content));
    for (const [name, bytes] of extra) source.set(name, Buffer.from(bytes));
    return assert.rejects(plan(source, local), pattern);
  };
  const solution = '02-tooling/SOLUTION.md';
  await broken(solution, '# Lesson 2 solution\n\n[Broken](missing.md)\n', /Missing source link/);
  await broken(solution, '# Lesson 2 solution\n\n[Outside](../../other)\n', /leaves the repository/);
  await broken(solution, '# Lesson 2 solution\n\n[Old](README.md#gone)\n', /Missing anchor/);
  await broken(solution, '# Lesson 2 solution\n\n[Here](#gone)\n', /Missing anchor/);
  await broken(solution, '# Lesson 2 solution\n\n![Gone](../screenshots/gone.png)\n', /Missing course image/);
  await broken(solution, '# Lesson 2 solution\n\n![Diagram](../screenshots/diagram.svg)\n',
    /Unsupported or out-of-scope image/, [['screenshots/diagram.svg', '<svg/>']]);
  await broken(solution, '# Lesson 2 solution\n\n![Logo](../docs/logo.png)\n',
    /Unsupported or out-of-scope image/, [['docs/logo.png', png(5)]]);
  await broken(solution, '# Lesson 2 solution\n\n![Shot](../screenshots/my%20shot.png)\n',
    /Image names may use only/, [['screenshots/my shot.png', png(6)]]);
  await broken(solution, '# Lesson 2 solution\n\n![Diagram][diagram]\n\n[diagram]: ../screenshots/diagram.svg\n',
    /Unsupported or out-of-scope image/, [['screenshots/diagram.svg', '<svg/>']]);
  await broken(solution, '# Lesson 2 solution\n\n![shot]\n\n[shot]: ../screenshots/diagram.tiff\n',
    /Unsupported or out-of-scope image/, [['screenshots/diagram.tiff', 'II*']]);
  await broken(solution, '# Lesson 2 solution\n\n<img src=../screenshots/landing.png alt="Landing">\n',
    /Unsupported <img> tag/);
  await broken(solution, '# Lesson 2 solution\n\n<img alt="Landing"\n  src="../screenshots/landing.png">\n',
    /Unsupported <img> tag/);
  const titledSolution = '[Solution](01-fundamentals/SOLUTION.md "Solution")';
  await broken('README.md', readme([
    lessonRow(1, '01-fundamentals', 'Parallel sessions, next edit suggestions', 'Two features at once', titledSolution),
    lessonRow(2, '02-tooling', 'Built-in MCP server', "Free jackets: Bob's sale"),
  ]), /Solution cell must be empty or a plain/);
  await broken('screenshots/landing.png', '<svg/>', /does not match its file type/);
  await broken(solution, 'No heading\n', /level-1 heading/);
  await broken(solution, '# One\n\n# Two\n', /more than one level-1 heading/);
  const manifest = JSON.parse(local.get(`${DOCS_DIR}/source.json`));
  manifest.files.push({ local: 'CODEOWNERS' });
  const tampered = new Map(local);
  tampered.set(`${DOCS_DIR}/source.json`, Buffer.from(JSON.stringify(manifest)));
  await assert.rejects(plan(fixture(), tampered), /Unsafe deletion/);
});

test('heading anchors match the ones GitHub makes', () => {
  const seen = new Set();
  assert.equal(slugify('4. Try the cloud sandbox (optional)', seen), '4-try-the-cloud-sandbox-optional');
  assert.equal(slugify('What does a task cost?', seen), 'what-does-a-task-cost');
  assert.equal(slugify('Run `mvnw` with **care**', seen), 'run-mvnw-with-care');
  assert.equal(slugify('The code', seen), 'the-code');
  assert.equal(slugify('The code', seen), 'the-code-1');
});

test('API requests use the workflow token, and other downloads never get it', () => {
  const env = { GH_TOKEN: 'test-token' };
  assert.equal(requestHeaders('https://api.github.com/repos/github/copilot-jetbrains-workshop/commits/main', env).Authorization,
    'Bearer test-token');
  assert.equal(requestHeaders('https://raw.githubusercontent.com/github/copilot-jetbrains-workshop/main/README.md', env).Authorization,
    undefined);
  assert.equal(requestHeaders('https://api.github.com.example.org/repos', env).Authorization, undefined);
  assert.equal(requestHeaders('https://api.github.com/repos', {}).Authorization, undefined);
});
