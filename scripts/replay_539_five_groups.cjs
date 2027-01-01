/* Batch replay of the current report rules, with each target draw withheld. */
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const read = p => fs.readFileSync(path.join(root, p), 'utf8');
const source = read('docs/daily539_output.js');
const start = source.indexOf('  const latestNumbers');
const end = source.indexOf('  const scoreStrip');
const page = read('docs/workbench/539-sliding-window.html');
const a = page.indexOf('function mulberry32('), b = page.indexOf('function countHits(');
if (start < 0 || end <= start || a < 0 || b <= a) throw Error('Report algorithm markers changed');
const rank = new Function('payload', source.slice(start, end) + '\nreturn scores;');
const engine = new Function('rows',
  'var PRIZE={5:8000000,4:20000,3:300,2:50,1:0,0:0};\n' + page.slice(a, b) +
  '\nREAL_ROWS=rows;return {simDataset,realDataset,windowStats,pickNums};');

function replay(history, target) {
  const draws = history.filter(r => r.draw_date < target).slice(-420).reverse();
  if (draws.length < 420) throw Error(`Insufficient preceding history: ${target}`);
  const e = engine(draws.slice().reverse().map(r => [r.draw_no, r.draw_date, r.numbers.join(' ')]));
  const seed = 1120715 + Math.max(0, Math.round(
    (Date.parse(target + 'T00:00:00Z') - Date.parse('2026-12-12T00:00:00Z')) / 86400000));
  const union = data => [...new Set(['hot', 'cold', 'overdue', 'hybrid']
    .flatMap(s => e.pickNums(s, e.windowStats(data, data.length, 18))))].sort((a, b) => a - b);
  return {target, cutoff: draws[0].draw_date, seed, simN: 15,
    ranking: rank({draws: draws.slice(0, 200)}),
    sim: union(e.simDataset(15, seed)), real: union(e.realDataset())};
}

if (require.main === module) {
  const input = JSON.parse(fs.readFileSync(0, 'utf8'));
  process.stdout.write(JSON.stringify(input.targets.map(t => replay(input.history, t))));
}
module.exports = {replay};
