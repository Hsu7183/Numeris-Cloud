/* Reuse the same adjacent-score calculation as the two daily originals.
   Each score window ends with the actual draw on the printed row. */
const fs = require('node:fs');
const path = require('node:path');
const {balls, draws} = JSON.parse(fs.readFileSync(0, 'utf8'));
const files = {39: 'daily539_output.js', 49: 'lotto649/lotto649_output.js'};
if (!files[balls] || draws.length < 200) throw Error('Invalid score history');
const source = fs.readFileSync(path.join(__dirname, '..', 'docs', files[balls]), 'utf8');
const start = source.indexOf('  const latestNumbers');
const end = source.indexOf('  const scoreStrip');
if (start < 0 || end <= start) throw Error('Ranking algorithm markers changed');
const calculate = new Function('payload', source.slice(start, end) + '\nreturn scores;');
const history = {};
for (let i = 0; i <= draws.length - 200; i++) {
  const ranking = calculate({draws: draws.slice(i, i + 200)});
  ranking.sort((a, b) => a.number - b.number);
  if (ranking.length !== balls || ranking.some((r, k) =>
    r.number !== k + 1 || !Number.isFinite(r.score) || r.score < 0)) {
    throw Error('Invalid adjacent scores for ' + draws[i].draw_date);
  }
  history[draws[i].draw_date] = ranking.map(r => r.score);
}
process.stdout.write(JSON.stringify(history));
