// 只处理脱敏台账；不接触原片、地址或认证信息。
import assert from 'node:assert/strict';

export const groups = ['新上线真人', '热门真人', '较早真人', '动态漫或漫剧', '不同题材', '横屏或多季'];
export const terminals = ['Windows Chrome', 'Windows Edge', 'Windows Firefox', 'macOS Safari',
  'macOS Chrome', 'Android Chrome', 'Android WebView', 'iPhone Safari', 'iPad Safari'];
export const columns = ['quality', 'codec', 'profile', 'bitDepth', 'audioCodec', 'container',
  'delivery', 'width', 'height', 'fps', 'bitrate', 'duration', 'size', 'range', 'access', 'expiresAt'];
const classes = ['direct', 'remux', 'transcode', 'noPath', 'pending'];
const ratio = (count, n) => ({ count, n, percent: n ? count * 100 / n : null });
const by = (list, fn) => Object.fromEntries(list.map(x => [x, fn(x)]));

export function positions(total) {
  assert.ok(Number.isInteger(total) && total > 0);
  return [...new Set([1, Math.ceil(total / 2), total])];
}

export function inventory(titles) {
  const selected = new Set(), seen = new Set(), episodes = [];
  const totals = by(groups, () => ({ titles: 0, episodes: 0, authorized: 0 }));
  for (const title of titles) {
    assert.ok(groups.includes(title.group) && title.id && !selected.has(title.id), '重复剧或分组错误');
    selected.add(title.id);
    const row = totals[title.group];
    assert.ok(++row.titles <= 5);
    const picks = new Set(positions(title.total));
    for (const e of title.episodes) {
      assert.ok(e.id && !seen.has(e.id) && picks.delete(e.number), '重复分集或抽样位置不符');
      seen.add(e.id);
      row.episodes++;
      if (e.authorized !== true) continue;
      row.authorized++;
      episodes.push({ ...e, group: title.group });
    }
  }
  return { totals, episodes, excluded: seen.size - episodes.length, selected: selected.size };
}

// 同档优先。候选清单只记录获准的流，元数据未知用 null，不猜画质或编码。
export function candidates(episode) {
  const streams = episode.streams ?? [];
  return streams.map((stream, index) => {
    const known = Number.isInteger(stream.quality) && stream.quality > 0;
    const alternates = streams.map((s, i) => ({ ...s, i })).filter(s =>
      known && s.i !== index && Number.isInteger(s.quality) && s.quality > 0);
    return {
      ...by(columns, k => stream[k] ?? null),
      same: alternates.filter(s => s.quality === stream.quality).map(s => s.i),
      lower: alternates.filter(s => s.quality < stream.quality)
        .sort((a, b) => b.quality - a.quality).map(s => s.i),
    };
  });
}

function browserPass(trial) {
  return trial?.device && trial.os && trial.browser && trial.av === true &&
    Number.isFinite(trial.seconds) && trial.seconds > 0 &&
    trial.seek === true && trial.resume === true && trial.original === true &&
    trial.ffmpeg === false && trial.remux === false && trial.transcode === false &&
    (trial.seconds >= 30 || (trial.duration > 0 && trial.duration < 30 &&
      trial.ended === true && trial.seconds >= trial.duration));
}

function outcome(episode, terminal, quality, allowLower) {
  const options = (episode.streams ?? []).filter(s => Number.isInteger(s.quality) &&
    s.quality > 0 && (allowLower ? s.quality <= quality : s.quality === quality))
    .sort((a, b) => b.quality - a.quality);
  let browserOnly = false, pending = !episode.catalogComplete;
  const needs = new Set();
  for (const stream of options) {
    const trial = stream.trials?.[terminal];
    if (browserPass(trial)) {
      if (trial.delivery === 'verified') return { kind: 'direct', quality: stream.quality, browserOnly };
      browserOnly = true;
    }
    if (trial?.delivery === 'proxyPending' || !trial?.device || !trial.os || !trial.browser ||
        !trial.completed || !['remux', 'transcode', 'noPath'].includes(trial.need)) {
      pending = true;
    } else {
      needs.add(trial.need);
    }
  }
  const unknown = (episode.streams ?? []).some(s => !Number.isInteger(s.quality) || s.quality <= 0);
  const kind = pending || unknown ? 'pending' : classes.find(k => needs.has(k)) ?? 'noPath';
  return { kind, browserOnly, untested: !options.length };
}

export function bucket(success, n, pending = 0, sufficient = false) {
  assert.ok([success, n, pending].every(x => Number.isInteger(x) && x >= 0) && success + pending <= n);
  if (!n || !sufficient) return null;
  const level = x => x * 100 >= 95 * n ? '优先纯直通' : x * 100 >= 85 * n ? '评估仅重封装'
    : x * 100 >= 70 * n ? '优化选流与降档' : '重评画质、终端与主机';
  return level(success) === level(success + pending) ? level(success) : null;
}

export function measure(titles, terminal, target, evidenceSufficient = false) {
  assert.ok(terminals.includes(terminal) && [1080, 720].includes(target));
  const { totals, episodes, excluded } = inventory(titles);
  const n = episodes.length;
  const count = predicate => ratio(episodes.filter(predicate).length, n);
  const has = predicate => count(e => e.streams?.some(predicate));
  const codecs = [...new Set(episodes.flatMap(e => (e.streams ?? []).map(s => s.codec).filter(Boolean)))];
  function summarize(lower) {
    const results = episodes.map(e => outcome(e, terminal, target, lower));
    const breakdown = by(classes, kind => ratio(results.filter(r => r.kind === kind).length, n));
    const successes = results.filter(r => r.kind === 'direct');
    const distribution = by([...new Set(successes.map(r => r.quality))],
      q => ratio(successes.filter(r => r.quality === q).length, n));
    const measured = r => !r.untested && r.kind !== 'pending';
    return {
      breakdown, distribution, coverage: ratio(results.filter(measured).length, n),
      browserOnly: ratio(results.filter(r => r.browserOnly).length, n),
      groupCoverage: by(groups, g => ratio(results.filter((r, i) =>
        episodes[i].group === g && measured(r)).length, totals[g].authorized)),
    };
  }
  const exact = summarize(false), lower = summarize(true);
  const direct = lower.breakdown.direct.count, pending = lower.breakdown.pending.count;
  const sufficient = evidenceSufficient && groups.every(g => totals[g].titles === 5 && totals[g].authorized > 0);
  return {
    terminal, target, n, excluded, sources: has(s => s.quality === target),
    codecs: by(codecs, codec => has(s => s.codec === codec)), exact, lower,
    gainPoints: n ? (direct - exact.breakdown.direct.count) * 100 / n : null,
    recommendation: target === 1080 ? bucket(direct, n, pending, sufficient) : null,
  };
}
