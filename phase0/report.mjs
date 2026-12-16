// 只读入仓库内脱敏样本，按终端、目标档复算，不读取 SDK 回放和页面控制数据。
import { readFile } from 'node:fs/promises';
import { inventory, measure, terminals, candidates } from './coverage.mjs';

const ledger = JSON.parse(await readFile(new URL('../docs/phase0/samples.json', import.meta.url)));
const { titles } = ledger;
const { totals, episodes, excluded } = inventory(titles);
const results = terminals.flatMap(terminal => [1080, 720].map(q =>
  measure(titles, terminal, q, ledger.evidenceSufficient === true)));

console.log(JSON.stringify({
  totals, excluded, n: episodes.length,
  status: episodes.length ? '按各终端证据核对' : '无可用数据',
  streams: episodes.map(e => ({ id: e.id, candidates: candidates(e) })),
  results,
}, null, 2));
