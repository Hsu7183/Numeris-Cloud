const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '..');
const core = require('../docs/539-frequency-top8-core.js');
const history = JSON.parse(fs.readFileSync(path.join(root, 'docs/data/539-workbench.json'), 'utf8'));
const official = JSON.parse(fs.readFileSync(path.join(root, 'docs/data/daily539.json'), 'utf8'));
core.assertSourcesAgree(history.draws, official);
const result = core.analyze(history.draws), rows = core.orderedDraws(history.draws);
const optimized = JSON.parse(fs.readFileSync(path.join(root,'docs/data/539-best-eight.json'),'utf8'));
core.assertOptimizedSources(optimized,result.records);
const wrongSource = structuredClone(optimized); wrongSource.source_draws[0].numbers[0] = 39;
assert.throws(()=>core.assertOptimizedSources(wrongSource,result.records),/三組8碼/);
const wrongCount = structuredClone(optimized); wrongCount.sets[0].match_count++;
assert.throws(()=>core.assertOptimizedSources(wrongCount,result.records),/三組8碼/);
assert.equal(core.toOptimizedEightCSV(optimized).split('\r\n').length,optimized.sets.reduce((sum,group)=>sum+group.records.length,0)+1);
assert.equal(result.records.length, 308);
assert.equal(result.histogram.reduce((a, b) => a + b, 0), 308);
assert.equal(result.total_number_occurrences, 1540);
assert.equal(result.number_frequency.length, 39);
assert.equal(result.number_frequency.reduce((sum, row) => sum + row.count, 0), 1540);
const expectedCounts = new Map(Array.from({ length: 39 }, (_, i) => [i + 1, 0]));
for (const draw of result.records) for (const number of draw.numbers) expectedCounts.set(number, expectedCounts.get(number) + 1);
const expectedOrder = [...expectedCounts.keys()].sort((a,b) => expectedCounts.get(b) - expectedCounts.get(a) || a - b);
assert.deepEqual(result.number_frequency.map(row => row.number), expectedOrder);
for (const [i, row] of result.number_frequency.entries()) {
  assert.equal(row.rank, i + 1);
  assert.equal(row.count, expectedCounts.get(row.number));
  assert.deepEqual(row.draws, result.records.filter(draw => draw.numbers.includes(row.number)).map(draw => ({ draw_no: draw.draw_no, draw_date: draw.draw_date })));
}
assert.equal(core.toNumberFrequencyCSV(result.number_frequency.slice(0,8)).split('\r\n').length, 9);
const fixed = result.fixed_top8_cooccurrence;
assert.deepEqual(fixed.fixed_numbers, result.number_frequency.slice(0,8).map(row => row.number));
assert.equal(fixed.exact_counts.reduce((a,b)=>a+b,0), 308);
assert.equal(fixed.records.length, 308);
for (const row of fixed.records) {
  const source = result.records.find(draw => draw.draw_no === row.draw_no);
  const hits = source.numbers.filter(n => fixed.fixed_numbers.includes(n));
  assert.deepEqual(row.hit_numbers, hits);
  assert.deepEqual(row.numbers, source.numbers);
  assert.equal(row.hit_count, hits.length);
}
for (let count=0; count<=5; count++) assert.equal(fixed.exact_counts[count], fixed.records.filter(row=>row.hit_count===count).length);
const fixedFixture = core.summarizeFixedTop8([
  { draw_no:'115000003',draw_date:'2026-01-03',numbers:[1,2,3,9,10] },
  { draw_no:'115000002',draw_date:'2026-01-02',numbers:[1,2,3,4,9] },
  { draw_no:'115000001',draw_date:'2026-01-01',numbers:[1,2,3,4,5] },
], [1,2,3,4,5,6,7,8]);
assert.deepEqual(fixedFixture.exact_counts,[0,0,0,1,1,1]);
assert.throws(()=>core.summarizeFixedTop8([], [1,1,2,3,4,5,6,7]), /8/);
assert.equal(core.toFixedTop8CSV(fixed).split('\r\n').length,309);
assert.equal(result.start_date, rows.at(-308).draw_date);
assert.equal(result.end_date, rows.at(-1).draw_date);
// Independent oracle: the exact windowStats used by the A4 calculator.
const page = fs.readFileSync(path.join(root, 'docs/workbench/539-sliding-window.html'), 'utf8');
const start = page.indexOf('function windowStats('), end = page.indexOf('var STRAT_NAME', start);
assert(start >= 0 && end > start);
const stats = new Function(page.slice(start, end) + ';return windowStats;')();
const source = rows.map(r => ({ nums: r.numbers }));
for (const record of result.records) {
  const i = rows.findIndex(r => r.draw_no === record.draw_no), st = stats(source, i, 18);
  const expected = Array.from({ length: 39 }, (_, n) => n + 1)
    .sort((a, b) => st.freq[b] - st.freq[a] || st.gap[b] - st.gap[a] || a - b);
  assert.equal(record.ranking.length, 39);
  assert.deepEqual(record.ranking, expected.map(number => ({ number, frequency: st.freq[number], gap: st.gap[number] })));
  assert.deepEqual(record.top8.map(x => x.number), expected.slice(0, 8));
  assert.deepEqual(record.hit_numbers, record.numbers.filter(n => expected.slice(0, 8).includes(n)));
  assert(record.cutoff_date < record.draw_date);
  assert.equal(record.cutoff_no, rows[i - 1].draw_no);
}
const metadata = JSON.parse(fs.readFileSync(path.join(root, 'docs/reports/daily539/latest.json'), 'utf8'));
assert.equal(metadata.cutoff.draw_date, result.end_date);
assert.deepEqual(result.next_top8, metadata.lastWindowSnapshot.slice(0, 8));
// The target draw itself must not influence its pre-draw selection.
const altered = history.draws.map(r => ({ ...r, numbers: [...r.numbers] }));
altered.find(r => r.draw_no === result.latest_draw_no).numbers = [1, 2, 3, 4, 5];
assert.deepEqual(core.analyze(altered).records[0].top8, result.records[0].top8);
assert.deepEqual(core.analyze(altered).records[0].ranking, result.records[0].ranking);
assert.throws(() => core.analyze(history.draws.slice(0, 325)), /326/);
assert.throws(() => core.orderedDraws([...history.draws, history.draws[0]]), /驗證/);
const gap = history.draws.slice(); gap.splice(20, 1);
assert.throws(() => core.analyze(gap), /不連續/);
const bad = history.draws.map(r => ({ ...r })); bad[0] = { ...bad[0], numbers: [1, 2, 3, 4, 40] };
assert.throws(() => core.analyze(bad), /驗證/);
const tieRows = Array.from({ length: 18 }, (_, i) => ({ draw_date: `2026-01-${String(i + 1).padStart(2, '0')}`, numbers: i < 16 ? [11,12,13,14,15] : i === 16 ? [6,7,8,9,10] : [1,2,3,4,5] }));
assert.deepEqual(core.snapshot(tieRows, 18).slice(0, 8).map(x => x.number), [11,12,13,14,15,6,7,8]);
assert.equal(core.snapshot(tieRows, 18).find(x => x.number === 39).gap, 19);
assert.equal(core.toCSV(result.records).split('\r\n').length, 309);
// All 39 balls contribute combinations; top8 is a visual annotation only.
const fixture = [
  { draw_no: '115000001', draw_date: '2026-01-01', numbers: [1, 2, 3, 4, 5] },
  { draw_no: '115000002', draw_date: '2026-01-02', numbers: [1, 2, 3, 4, 6] },
];
const groups = core.summarizeCombinations(fixture);
assert.deepEqual([5, 4, 3].map(k => groups[k].distinct_count), [2, 9, 16]);
assert.deepEqual([5, 4, 3].map(k => groups[k].total_occurrences), [2, 10, 20]);
assert.equal(groups[4].groups.find(g => g.numbers.join() === '1,2,3,4').count, 2);
assert.equal(groups[3].groups.filter(g => g.count === 2).length, 4);
for (const size of [5, 4, 3]) {
  const summary = result.combinations[size];
  assert.equal(summary.total_occurrences, 308 * ({ 5: 1, 4: 5, 3: 10 })[size]);
  assert.equal(summary.distinct_count, summary.groups.length);
  assert.equal(new Set(summary.groups.map(g => g.numbers.join('-'))).size, summary.groups.length);
  assert(summary.groups.some(g => g.numbers.includes(39)));
  for (const group of summary.groups) {
    assert.equal(group.numbers.length, size);
    const expected = result.records.filter(row => group.numbers.every(n => row.numbers.includes(n)));
    assert.equal(group.count, expected.length);
    assert.deepEqual(group.draws, expected.map(row => ({ draw_no: row.draw_no, draw_date: row.draw_date })));
  }
  const csv = core.toCombinationsCSV(summary.groups);
  assert.equal(csv.split('\r\n').length, summary.groups.length + 1);
}
const ranking = core.rankCombinations([3,4,5].flatMap(size => result.combinations[size].groups).filter(group => group.count >= 2));
assert(ranking.every((group, i) => group.rank === i + 1 && group.is_top8 === (i < 8)));
assert(ranking.every((group, i) => !i || ranking[i-1].count >= group.count));
assert(ranking.every((group, i) => !i || ranking[i-1].count !== group.count || ranking[i-1].draws[0].draw_date >= group.draws[0].draw_date));
assert.deepEqual(core.rankCombinations(groups[4].groups)[0].numbers, [1,2,3,4]);
assert.deepEqual(core.rankCombinations(groups[5].groups)[0].numbers, [1,2,3,4,6]);
assert(core.toCombinationsCSV(ranking).split('\r\n')[0].includes('組合榜前8名'));
console.log('PASS: all 12,012 ball positions, frequencies and gaps match A4 windowStats; top8, target leakage, ties, history and CSV checked.');
console.log('PASS: every 5/4/3-ball combination and occurrence independently verified against all 308 draws, including ball 39.');
console.log(JSON.stringify({ range: [result.start_date, result.end_date], combinations: Object.fromEntries([5,4,3].map(k => [k, { distinct: result.combinations[k].distinct_count, occurrences: result.combinations[k].total_occurrences }])) }));
