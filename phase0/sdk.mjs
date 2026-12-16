// Node 22 容器内运行。真实 SDK，所有传输均回放固定样本，不发送网络请求。
import assert from 'node:assert/strict';
import { readFile, writeFile, stat, open, readdir, mkdir, chmod } from 'node:fs/promises';
import * as sdk from 'openhongguo';

const [stage, arch] = process.argv.slice(2);
assert.equal(process.arch, arch === 'amd64' ? 'x64' : 'arm64');
assert.equal(process.versions.node.split('.')[0], '22');
assert.equal(process.getuid(), 1000);
assert.equal(JSON.parse(await readFile('node_modules/openhongguo/package.json')).version, '0.4.1');
await assert.rejects(writeFile('/home/node/p0', ''), { code: 'EROFS' });
const fixtures = JSON.parse(await readFile('fixtures.json'));
const deviceProfilePath = '/data/device-profile.json';
const store = sdk.fileProfileStore(deviceProfilePath);
const options = { profile: deviceProfilePath, retryAttempts: 1, deviceResets: 0 };
const show = data => console.log(JSON.stringify(data));
const keys = obj => Object.keys(obj ?? {}).sort();
const series = '7100000000000101';
const episode = '7100000000000201';

let calls = 0, registrations = 0, external = 0;
let response;
const reply = (obj, status = 200, headers = {}) => ({
  status, headers, body: Buffer.from(JSON.stringify(obj)),
});
async function transport({ url }) {
  calls++;
  const target = new URL(url);
  if (target.hostname === 'signer.invalid') {
    external++;
    throw Error('offline');
  }
  if (target.pathname.includes('device_register')) {
    registrations++;
    // 纯合成会话标记。上游测试 JSON 不带响应 Cookie，缺失时每次搜索会重走注册。
    return { ...reply(fixtures['register-response']), cookies: { ttreq: 'synthetic' } };
  }
  return response(target);
}
async function client(extra = {}) {
  return sdk.createClient({ ...options, transport, ...extra });
}
const search = () => reply(fixtures['search-response']);
response = search;
const c = await client();
assert.ok(globalThis.__openhongguo);
if (stage === 'first') {
  assert.equal(await store.load(), null);
  const inode = async () => (await stat(deviceProfilePath)).ino;
  const result = await c.search('P0');
  assert.ok(result.items.length > 0);
  assert.equal(registrations, 1);
  const before = await store.load();
  assert.ok(JSON.parse(before).device_id_str);
  assert.equal((await stat(deviceProfilePath)).mode & 0o777, 0o600);
  // 保持旧描述符打开，验证旧读者读到原文、新路径指向替换后的完整 JSON。
  const reader = await open(deviceProfilePath);
  const oldInode = await inode();
  await store.save(before + '\n');
  assert.notEqual(oldInode, await inode());
  assert.equal(await reader.readFile('utf8'), before);
  await reader.close();
  assert.equal(await store.load(), before + '\n');
  assert.ok(!(await readdir('/data')).some(n => n.endsWith('.tmp')));
  await mkdir('locked', { mode: 0o500 });
  const locked = sdk.fileProfileStore('/data/locked/denied.json');
  await assert.rejects(locked.save('{}'), { code: 'EACCES' });
  assert.equal(await locked.load(), null);
  await chmod('locked', 0o700);
  show({ node: process.version, arch: process.arch, exports: keys(sdk), wasm: true,
    uid: process.getuid(), rootWrite: 'EROFS', profileMode: '0600', replaced: true,
    denied: 'EACCES', registrations, calls });
} else {
  assert.equal(stage, 'restart');
  for (let i = 0; i < 10; i++) {
    const page = await (await client()).search('P0');
    assert.equal(page.items[0].id, series);
  }
  assert.equal(calls, 10);
  assert.equal(registrations, 0);
  const catalog = {};
  for (const [method, fixture, ...args] of [
    ['discover', 'discover-response'], ['shortFilterPanel', 'short-filter-panel'],
    ['shortFilter', 'short-filter-content'], ['categories', 'category-front', '1'],
    ['categoryLanding', 'category-landing', '1'], ['shortRank', 'short-rank'],
    ['shortRank', 'short-rank-actors', { content: 'ranklist_celebrity' }],
    ['search', 'search-response', 'P0'], ['hotSearch', 'hot-search'],
    ['searchCues', 'cue-response'], ['suggest', 'suggest-response', 'P0'],
    ['getSeries', 'series-response', series], ['listEpisodes', 'series-response', series],
    ['seasons', 'series-seasons', series], ['getSeriesBatch', 'series-batch', [series]],
  ]) {
    response = target => {
      if (method === 'seasons' && target.pathname.includes('video_detail')) return reply(fixtures['series-response']);
      if (method === 'shortRank') {
        assert.equal(target.searchParams.get('selected_items') === 'ranklist_celebrity',
          fixture === 'short-rank-actors');
      }
      return reply(fixtures[fixture]);
    };
    const start = calls;
    const out = await c[method](...args);
    if (method === 'seasons') assert.equal(out.seasons.length, 3);
    const value = Array.isArray(out) ? out[0] : out;
    assert.ok(value);
    const shape = v => typeof v === 'object' ? keys(v) : [typeof v];
    catalog[args[0]?.content ? 'shortRankActors' : method] = {
      calls: calls - start, keys: shape(value),
      itemKeys: shape((value.items ?? value.rows ?? value.episodes)?.[0] ?? {}),
    };
  }

  const optional = { duration_seconds: 'video_duration', expires_at: 'url_expire',
    codec: 'codec_type', definition: 'definition', bitrate: 'bitrate', size: 'size' };
  const playback = {};
  for (const missing of [[], ...keys(optional).map(k => [k]), keys(optional)]) {
    const raw = structuredClone(fixtures['clear-playback']);
    const model = JSON.parse(raw.data.video_model);
    for (const name of missing) {
      delete model[optional[name]];
      for (const stream of model.video_list) delete stream.video_meta[optional[name]];
    }
    raw.data.video_model = JSON.stringify(model);
    response = () => reply(raw);
    const start = calls;
    const { playback: p } = await c.resolvePlayback(episode);
    assert.ok(!p.protected && p.streams.length);
    const fields = { ...p, ...p.streams[0] };
    const absent = keys(optional).filter(k => fields[k] == null);
    playback[missing.length === 6 ? 'allMissing' : missing[0] ?? 'complete'] = {
      calls: calls - start, absent,
    };
    assert.deepEqual(absent, missing);
  }

  const errors = {};
  for (const [label, serve, action] of [
    ['end', () => reply({ code: 101, message: 'ALL_CONTENT_SHOWN' }), () => c.search('P0')],
    ['emptyTabs', () => reply({ code: 0, search_tabs: [] }), () => c.search('P0')],
    ['denied', () => reply(fixtures['account-required'])],
    ['challenge', () => reply({ code: 111 })],
    ['forbidden', () => reply({}, 403)],
    ['missingMaterial', () => reply(fixtures['drm-playback'])],
    ['exception', () => { throw Error('offline'); }],
    ['timeout', () => { throw Error('request timed out'); }],
    ['rateLimited', () => reply({}, 429, { 'Retry-After': '5' })],
    ['expired', () => {
      const raw = structuredClone(fixtures['clear-playback']);
      const model = JSON.parse(raw.data.video_model);
      model.url_expire = 1;
      raw.data.video_model = JSON.stringify(model);
      return reply(raw);
    }],
    ['externalDown', search, async () =>
      (await client({ signerUrl: 'http://signer.invalid:19830' })).search('P0')],
  ]) {
    const start = calls;
    response = serve;
    try {
      const out = await (action ? action() : c.resolvePlayback(episode));
      if (label === 'end') assert.equal(out.items?.length ?? 0, 0);
      errors[label] = { code: out.contentKeyError?.code ?? 'OK',
        expired: Boolean(out.playback?.expires_at && out.playback.expires_at < Date.now() / 1000) };
    } catch (e) {
      if (!(e instanceof sdk.OpenhongguoError)) throw e;
      errors[label] = { code: e.code, retryable: e.retryable, retryAfterMs: e.retryAfterMs };
    }
    errors[label].calls = calls - start;
  }
  assert.equal(registrations, 0);
  assert.equal(errors.end.code, 'OK');
  assert.equal(errors.emptyTabs.code, 'ANONYMOUS_LIMITED');
  assert.equal(errors.denied.code, 'AUTHENTICATION_REQUIRED');
  assert.equal(errors.missingMaterial.code, 'DRM_PROTECTED');
  assert.ok(errors.expired.expired);
  assert.equal(errors.rateLimited.code, 'RATE_LIMITED');
  assert.ok(Object.values(errors).every(e => e.calls === 1));
  assert.equal(errors.externalDown.code, 'SIGNER_UNAVAILABLE');
  assert.equal(external, 1);
  const noSession = { calls: 0, registrations: 0 };
  const control = await client({ profile: sdk.memoryProfileStore(), transport: async ({ url }) => {
    noSession.calls++;
    if (new URL(url).pathname.includes('device_register')) {
      noSession.registrations++;
      return reply(fixtures['register-response']);
    }
    return search();
  } });
  for (let i = 0; i < 10; i++) await control.search('P0');
  assert.deepEqual(noSession, { calls: 20, registrations: 10 });
  show({ repeated: 10, registrations, calls, catalog, playback, errors, external, noSession });
}
