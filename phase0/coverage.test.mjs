import test from 'node:test';
import assert from 'node:assert/strict';
import { groups, terminals, positions, inventory, candidates, measure, bucket, columns } from './coverage.mjs';

const terminal = terminals[0];
const environment = { device: '模拟', os: '模拟系统', browser: '模拟浏览器' };
const direct = { ...environment, delivery: 'verified', seconds: 30, duration: 50,
  av: true, seek: true, resume: true, original: true, ffmpeg: false, remux: false, transcode: false };
const stream = (quality, trial = direct, codec = 'H.264') => ({ quality, codec, trials: { [terminal]: trial } });
const episode = (number, streams, authorized = true) => ({
  id: 'E' + number, number, authorized, catalogComplete: true, streams,
});
const title = (...episodes) => ({ id: 'A', group: groups[0], total: 3, episodes });
const failure = need => ({ ...environment, need, completed: true });

test('九个终端两档 N=0 不给比率或建议，未知授权单列', () => {
  for (const name of terminals) for (const q of [1080, 720]) {
    const r = measure([title(episode(1, [stream(q)], null), episode(2, [], false))], name, q);
    assert.equal(r.n, 0);
    assert.equal(r.excluded, 2);
    assert.equal(r.sources.percent, null);
    assert.equal(r.exact.coverage.percent, null);
    assert.equal(r.lower.breakdown.direct.percent, null);
    assert.equal(r.gainPoints, null);
    assert.equal(r.recommendation, null);
  }
});

test('模拟六组各五部，首中末去重、短剧缺口和跨组重复', () => {
  assert.deepEqual(positions(1), [1]);
  assert.deepEqual(positions(2), [1, 2]);
  assert.deepEqual(positions(8), [1, 4, 8]);
  const sample = groups.flatMap((group, i) => Array.from({ length: 5 }, (_, j) => {
    const id = 'S' + i + j;
    return { group, id, total: 11, episodes: positions(11).map(k =>
      ({ ...episode(k, [stream(720)]), id: id + 'E' + k })) };
  }));
  const r = measure(sample, terminal, 1080, true);
  assert.equal(r.n, 90);
  assert.equal(r.gainPoints, 100);
  assert.equal(r.recommendation, '优先纯直通');
  assert.equal(r.lower.groupCoverage[groups[5]].count, 15);
  sample[5].id = sample[0].id;
  assert.throws(() => inventory(sample), /重复剧/);
  assert.throws(() => inventory([title(episode(1, []), episode(1, []))]), /重复分集/);
});

test('同集多流只算一次，编码可重叠，同档优先，720p 不能向上选', () => {
  const one = episode(1, [stream(720), stream(1080, direct, 'HEVC'), stream(1080), stream(1080)]);
  const sample = [title(one, episode(2, [stream(720)]), episode(3, [stream(1080, null)]))];
  const r = measure(sample, terminal, 1080);
  assert.equal(r.n, 3);
  assert.equal(r.sources.count, 2);
  assert.equal(r.codecs.HEVC.count, 1);
  assert.equal(r.codecs['H.264'].count, 3);
  assert.equal(r.exact.breakdown.direct.count, 1);
  assert.equal(r.lower.breakdown.direct.count, 2);
  assert.equal(r.lower.breakdown.pending.count, 1);
  assert.equal(r.lower.coverage.count, 2);
  assert.equal(r.gainPoints, 100 / 3);
  assert.equal(r.lower.distribution[1080].count, 1);
  assert.equal(r.lower.distribution[720].count, 1);
  const rows = candidates(one);
  assert.deepEqual(rows[1].same, [2, 3]);
  assert.deepEqual(rows[1].lower, [0]);
  assert.ok(columns.every(c => Object.hasOwn(rows[0], c)));
  assert.equal(rows[0].bitDepth, null);
  const low = measure([title(episode(1, [stream(1080)]))], terminal, 720);
  assert.equal(low.lower.breakdown.noPath.count, 1);
  assert.equal(low.lower.coverage.count, 0);
  assert.equal(low.recommendation, null);
});

test('仅浏览器可播、依赖代理、终端不符或证据不足均不算直通', () => {
  for (const change of [{ delivery: 'proxyPending' }, { delivery: 'browserOnly' }, { seconds: 29 },
    { seek: false }, { resume: false }, { original: false }, { ffmpeg: true }, { remux: true },
    { transcode: true }, { browser: '' }, { av: false }, { seconds: 2, duration: 3, ended: true }]) {
    const r = measure([title(episode(1, [stream(1080, { ...direct, ...change })]))], terminal, 1080);
    assert.equal(r.lower.breakdown.pending.count, 1);
    assert.equal(r.lower.browserOnly.count, change.delivery ? 1 : 0);
  }
  const sample = [title(episode(1, [stream(720, { ...direct, seconds: 5, duration: 5, ended: true })]))];
  assert.equal(measure(sample, terminal, 720).exact.breakdown.direct.count, 1);
  assert.equal(measure(sample, terminals[1], 720).exact.breakdown.direct.count, 0);
});

test('最低处理需求互斥，未完成的候选保留待验证，分母闭合', () => {
  const sample = [title(episode(1, [stream(1080, failure('transcode')), stream(720, failure('remux'))]),
    episode(2, [stream(1080, failure('noPath'))]), episode(3, [stream(null)]))];
  const r = measure(sample, terminal, 1080);
  assert.equal(r.exact.breakdown.transcode.count, 1);
  assert.equal(r.lower.breakdown.remux.count, 1);
  assert.equal(r.lower.breakdown.noPath.count, 1);
  assert.equal(r.lower.breakdown.pending.count, 1);
  for (const mode of [r.exact, r.lower]) {
    assert.equal(Object.values(mode.breakdown).reduce((sum, row) => sum + row.count, 0), r.n);
    assert.ok(Math.abs(Object.values(mode.breakdown).reduce((sum, row) => sum + row.percent, 0) - 100) < 1e-8);
  }
});

test('95、85、70 边界和缺测可能跨档时暂不定档', () => {
  for (const [success, expected] of [[95, '优先纯直通'], [94, '评估仅重封装'], [85, '评估仅重封装'],
    [84, '优化选流与降档'], [70, '优化选流与降档'], [69, '重评画质、终端与主机']]) {
    assert.equal(bucket(success, 100, 0, true), expected);
  }
  for (const count of [94, 84, 69]) assert.equal(bucket(count, 100, 1, true), null);
  assert.equal(bucket(99, 100, 1, true), '优先纯直通');
  assert.equal(bucket(3, 3), null);
  assert.equal(bucket(0, 0, 0, true), null);
});
