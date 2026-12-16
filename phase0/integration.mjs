// P0 只在无外网的容器内运行。用不同监听端口检查三类请求的实际路由，禁止注入 transport。
import assert from 'node:assert/strict';
import { channel } from 'node:diagnostics_channel';
import { once } from 'node:events';
import { readFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { networkInterfaces } from 'node:os';
import { gzipSync, gunzipSync } from 'node:zlib';
import { createClient, OpenhongguoError } from 'openhongguo';

assert.ok(Object.values(networkInterfaces()).flat().every(i => i.internal));
assert.equal(process.arch, process.argv[2] === 'amd64' ? 'x64' : 'arm64');
assert.ok(process.env.SIGNER_TOKEN);
const samples = JSON.parse(await readFile('fixtures.json'));
const routes = {
  'register POST /service/2/device_register/': 'register-response',
  'api GET /reading/bookapi/bookmall/tab/v': 'discover-response',
  'api GET /reading/bookapi/search/tab/v': 'search-response',
  'api GET /reading/bookapi/new_category/front/v1/': 'category-front',
  'api GET /reading/bookapi/new_category/landing/v1/': 'category-landing',
  'distribution POST /reading/distribution/category/landpage/v1/': 'short-filter-content',
  'api GET /reading/bookapi/bookmall/cell/change/v1/': 'short-rank',
  'api POST /novel/player/video_detail/v1/': 'series-response',
  'api GET /reading/bookapi/plan/v1/': 'series-seasons',
  'api POST /novel/player/multi_video_detail/player/v1': 'series-batch',
  'api POST /novel/player/multi_video_model/player/v1': 'clear-playback',
};

const ports = new Map([['127.0.0.1:19830', 'signer']]);
const outgoing = [], received = [], batchSizes = [];
let fault, selected, episode;
channel('http.client.request.start').subscribe(({ request }) => {
  outgoing.push(ports.get(request.getHeader('host')) ?? 'unexpected');
});

async function handle(role, req, res) {
  const url = new URL(req.url, 'http://localhost');
  let name = routes[[role, req.method, url.pathname].join(' ')];
  assert.ok(name && samples[name], '未匹配到协议测试样本');
  const chunks = [];
  for await (const part of req) chunks.push(part);
  const body = Buffer.concat(chunks);
  if (name === 'short-filter-content' && body.includes('"only_panel"')) name = 'short-filter-panel';
  if (name === 'short-rank' && url.searchParams.get('selected_items') === 'ranklist_celebrity') {
    name = 'short-rank-actors';
  }
  received.push(name);
  if (name === 'register-response') {
    assert.ok(body.length);
    res.setHeader('Set-Cookie', 'ttreq=synthetic; Path=/; HttpOnly');
  }
  if (name === 'search-response' && fault) {
    if (fault === 'timeout') return; // 保持连接，等待 SDK 自身的 socket 超时。
    if (fault === 'reset') return req.socket.destroy();
    res.writeHead(fault, fault === 429 ? { 'Retry-After': '5' } : {});
    return res.end('{}');
  }
  if (name === 'series-response') assert.equal(JSON.parse(body).series_id, selected);
  if (name === 'clear-playback') {
    const ids = Object.values(JSON.parse(gunzipSync(body)).mixed_video_id_map).flat();
    assert.deepEqual(ids, [episode]);
  }
  let payload = samples[name];
  if (name === 'series-batch') {
    const ids = JSON.parse(body).series_id.split(',');
    batchSizes.push(ids.length);
    payload = { ...payload, data: Object.fromEntries(ids.filter(id => payload.data[id])
      .map(id => [id, payload.data[id]])) };
  }
  res.writeHead(200, { 'Content-Type': 'application/json', 'Content-Encoding': 'gzip' });
  res.end(gzipSync(JSON.stringify(payload)));
}

const servers = [];
async function listen(role) {
  const server = createServer((req, res) => {
    handle(role, req, res).catch(() => {
      received.push('contractMismatch');
      res.writeHead(400).end();
    });
  });
  servers.push(server);
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  const host = '127.0.0.1:' + server.address().port;
  ports.set(host, role);
  return 'http://' + host;
}

async function errors(options, client) {
  const records = {};
  for (const [name, input, code] of [
    ['denied', 403, 'AUTHENTICATION_REQUIRED'], ['limited', 429, 'RATE_LIMITED'],
    ['reset', 'reset', 'TRANSPORT'], ['timeout', 'timeout', 'TRANSPORT'],
  ]) {
    const start = received.length;
    fault = input;
    const current = name === 'timeout' ? await createClient({ ...options, timeoutMs: 800 }) : client;
    await assert.rejects(current.search('P0'), e => {
      assert.ok(e instanceof OpenhongguoError);
      assert.equal(e.code, code);
      records[name] = { code: e.code, retryable: e.retryable, retryAfterMs: e.retryAfterMs };
      return true;
    });
    assert.deepEqual(received.slice(start), ['search-response']);
    fault = undefined;
  }
  return records;
}

async function run() {
  const options = {
    apiOrigin: await listen('api'), registerOrigin: await listen('register'),
    distributionOrigin: await listen('distribution'), profile: '/data/device-profile.json',
    retryAttempts: 1, deviceResets: 0,
  };
  const builtin = await createClient(options);
  const page = await builtin.discover();
  const found = await builtin.search('P0');
  selected = found.items[0].id;
  assert.ok(selected && page.items.some(item => item.id === selected));
  assert.ok((await builtin.categories('1')).tabs.length);
  assert.ok((await builtin.categoryLanding('1')).items.length);
  assert.ok((await builtin.shortFilterPanel()).length);
  assert.ok((await builtin.shortFilter()).items.length);
  assert.ok((await builtin.shortRank()).items[0].series_id);
  assert.ok((await builtin.shortRank({ content: 'ranklist_celebrity' })).items[0].actor_id);
  const details = await builtin.getSeries(selected);
  assert.equal(details.id, selected);
  const list = await builtin.listEpisodes(details.id);
  episode = list.items[0].id;
  assert.ok(episode && list.items[0].series_id === selected);
  const { seasons } = await builtin.seasons(selected);
  assert.ok(seasons.some(s => s.series_id === selected));
  const second = page.items[1].id;
  const sent = outgoing.length;
  await assert.rejects(builtin.getSeriesBatch(['100']), { code: 'UNKNOWN' });
  assert.equal(outgoing.length, sent);
  const unknown = Array.from({ length: 9 }, (_, i) => String(1000 + i));
  const batch = await builtin.getSeriesBatch([second, ...unknown, selected, second]);
  assert.deepEqual(batchSizes, [10, 1]);
  assert.deepEqual(batch.map(item => item.series.id), [second, selected]);
  const { playback } = await builtin.resolvePlayback(episode);
  assert.equal(playback.episode_id, episode);
  assert.ok(!playback.protected && playback.streams.length > 0);
  const builtinSuccessfulRequests = received.length;
  assert.equal(builtinSuccessfulRequests, 16);
  const failures = await errors(options, builtin);

  // 两个客户端共享刚才的合成档案。认证失败必须止于外置服务。
  const signerUrl = 'http://127.0.0.1:19830';
  const before = outgoing.length;
  const missing = await createClient({ ...options, signerUrl });
  await assert.rejects(missing.search('P0'), { code: 'SIGNER_UNAVAILABLE' });
  assert.deepEqual(outgoing.slice(before), ['signer']);
  const authenticated = await createClient({ ...options, signerUrl, signerToken: process.env.SIGNER_TOKEN });
  const signed = await authenticated.search('P0');
  assert.equal(signed.items[0].id, selected);
  assert.deepEqual(outgoing.slice(before + 1), ['signer', 'api']);
  assert.equal(received.filter(s => s === 'register-response').length, 1);
  assert.equal(outgoing.length, received.length + 2);
  assert.ok(!outgoing.includes('unexpected') && !received.includes('contractMismatch'));
  return {
    node: process.version, arch: process.arch, mode: 'nodeTransport', responseSource: 'fixtures',
    builtinSuccessfulRequests, requests: Object.fromEntries(['register', 'api', 'distribution', 'signer']
      .map(role => [role, outgoing.filter(x => x === role).length])),
    seasonCount: seasons.length, episodes: list.items.length, streams: playback.streams.length,
    batchSizes, batchFound: batch.length, invalidIdRequests: 0, failures,
    external: { arch: 'amd64', withoutAuth: 'SIGNER_UNAVAILABLE', withAuth: 'searchOK' },
  };
}

try {
  console.log(JSON.stringify(await run()));
} finally {
  for (const server of servers) {
    server.closeAllConnections();
    server.close();
  }
}
