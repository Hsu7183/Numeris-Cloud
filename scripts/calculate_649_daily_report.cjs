/* Reuse the published ranking and sliding-window algorithms verbatim. */
const fs = require('fs');
const path = require('path');
const root = path.resolve(__dirname, '..');
const read = file => fs.readFileSync(path.join(root, file), 'utf8');
const page = read('docs/workbench/649-sliding-window.html');
const a = page.indexOf('function mulberry32('), b = page.indexOf('function countHits(');
if (a < 0 || b < a) throw Error('Sliding-window algorithm markers changed');
const engine = new Function('rows', 'var POOL=49,PICK=6,PRIZE={6:180000000,5:150000,4:8000,3:380,2:0,1:0,0:0};\n' +
  page.slice(a, b) + '\nREAL_ROWS=rows;return {simDataset,realDataset,windowStats,pickNums};');
const W = 18, seedBase = 1120715, seedEpoch = '2026-12-12';
function groups(e, data) {
  const stats = e.windowStats(data, data.length, W);
  return ['hot', 'cold', 'overdue', 'hybrid'].map(strategy => ({
    strategy, numbers: e.pickNums(strategy, stats),
  }));
}

// Both page 1 and every row on page 4 use the preceding completed draw.
function simulate(e, seedDate, legacy = false) {
  const simN = legacy ? 600 : W;
  const seed = legacy ? 20261025 : seedBase + (Date.parse(seedDate) - Date.parse(seedEpoch)) / 86400000;
  if (!Number.isSafeInteger(seed)) throw Error('Invalid simulation seed date');
  return {seed, simN, ...(legacy ? {} : {seedDate, seedBase, seedEpoch}),
    sim: groups(e, e.simDataset(simN, seed))};
}

// The five-panel calculation needs only dates, never the target winning balls.
if (process.argv.includes('--simulation-cutoffs')) {
  const e = engine([]);
  const cutoffs = JSON.parse(fs.readFileSync(0, 'utf8'));
  process.stdout.write(JSON.stringify(cutoffs.map(day => simulate(e, day))));
  return;
}

const payload = JSON.parse(read('docs/data/lotto649.json'));
const workbench = JSON.parse(read('docs/data/649-history.json'));
const source = read('docs/lotto649/lotto649_output.js');
const start = source.indexOf('  const latestNumbers');
const end = source.indexOf('  const scoreStrip');
if (start < 0 || end < start) throw Error('Ranking algorithm markers changed');
const calculate = new Function('payload', source.slice(start, end) + '\nreturn scores;');
const draws = workbench.draws;
if (!payload.draws[0].special_numbers || payload.draws[0].special_numbers.length !== 1) throw Error("Missing special number");
if (payload.draws.length < 200 || draws.length < 200) throw Error('Insufficient source history');
for (const [i, row] of draws.entries()) {
  if (!/^\d{8,9}$/.test(row.draw_no) || !/^\d{4}-\d{2}-\d{2}$/.test(row.draw_date) ||
      row.numbers.length !== 6 || new Set(row.numbers).size !== 6 ||
      row.numbers.some(n => !Number.isInteger(n) || n < 1 || n > 49) ||
      (i && row.draw_date >= draws[i - 1].draw_date)) throw Error('Invalid workbench source');
}
for (let i = 0; i < 200; i++) {
  if (draws[i].draw_no !== payload.draws[i].draw_no ||
      JSON.stringify(draws[i].numbers) !== JSON.stringify(payload.draws[i].numbers)) {
    throw Error('Workbench and official statistics disagree');
  }
}
const e = engine(draws.slice().reverse().map(r => [r.draw_no, r.draw_date, r.numbers.join(' ')]));
const real = e.realDataset();
const simulation = simulate(e, draws[0].draw_date, process.argv.includes('--legacy-600'));
const ranking = calculate(payload);
const snapshotStats = e.windowStats(real, real.length, W);
const lastWindowSnapshot = Array.from({length:49}, (_,i) => i+1)
  .sort((a,b) => snapshotStats.freq[b]-snapshotStats.freq[a] || snapshotStats.gap[b]-snapshotStats.gap[a] || a-b)
  .map(number => ({number, frequency:snapshotStats.freq[number], gap:snapshotStats.gap[number]}));
if (ranking.length !== 49 || new Set(ranking.map(r => r.number)).size !== 49) throw Error('Invalid ranking');
process.stdout.write(JSON.stringify({cutoff: draws[0], W, ...simulation, realCount: real.length,
  windowStart: real[real.length - W], lastWindowSnapshot, ranking, real: groups(e, real), draws}));

