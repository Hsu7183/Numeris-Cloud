/* Batch 6/49 replay; only completed draws before each target enter the engine. */
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const read = p => fs.readFileSync(path.join(root, p), 'utf8');
const source = read('docs/lotto649/lotto649_output.js');
const start = source.indexOf('  const latestNumbers'), end = source.indexOf('  const scoreStrip');
const page = read('docs/workbench/649-sliding-window.html');
const a = page.indexOf('function mulberry32('), b = page.indexOf('function countHits(');
if (start < 0 || end <= start || a < 0 || b <= a) throw Error('Report algorithm markers changed');
const rank = new Function('payload', source.slice(start, end) + '\nreturn scores;');
const engine = new Function('rows',
  'var POOL=49,PICK=6,PRIZE={6:180000000,5:150000,4:8000,3:380,2:0,1:0,0:0};\n' +
  page.slice(a, b) + '\nREAL_ROWS=rows;return {simDataset,realDataset,windowStats,pickNums};');

function replay(history, target) {
  const draws = history.filter(r => r.draw_date < target).slice(-420).reverse();
  if (draws.length < 420) throw Error(`Insufficient preceding history: ${target}`);
  const e = engine(draws.slice().reverse().map(r => [r.draw_no, r.draw_date, r.numbers.join(' ')]));
  // Match the A4 calculator: 18 simulated draws, seeded by the previous draw date.
  const cutoff = draws[0].draw_date;
  const seed = 1120715 + (Date.parse(cutoff) - Date.parse('2026-12-12')) / 86400000;
  if (!Number.isSafeInteger(seed)) throw Error('Invalid simulation date');
  const union = data => [...new Set(['hot', 'cold', 'overdue', 'hybrid']
    .flatMap(s => e.pickNums(s, e.windowStats(data, data.length, 18))))].sort((a, b) => a - b);
  return {target, cutoff, seed, seedDate: cutoff, simN: 18,
    ranking: rank({draws: draws.slice(0, 200)}),
    sim: union(e.simDataset(18, seed)), real: union(e.realDataset())};
}
if (require.main === module) {
  const input = JSON.parse(fs.readFileSync(0, 'utf8'));
  process.stdout.write(JSON.stringify(input.targets.map(t => replay(input.history, t))));
}
module.exports = {replay};
