/* Export the browser calculation as auditable JSON/CSV and one offline HTML. */
const fs = require('node:fs');
const path = require('node:path');
const { createHash } = require('node:crypto');
const root = path.resolve(__dirname, '..');
const python = fs.existsSync(path.join(root,'.venv/Scripts/python.exe')) ? path.join(root,'.venv/Scripts/python.exe') : 'python';
require('node:child_process').execFileSync(python,['-m','scripts.build_539_best_eight'],{cwd:root,stdio:'inherit'});
const core = require('../docs/539-frequency-top8-core.js');
const read = p => fs.readFileSync(path.join(root, p), 'utf8');
const raw = read('docs/data/539-workbench.json');
const history = JSON.parse(raw), official = JSON.parse(read('docs/data/daily539.json'));
core.assertSourcesAgree(history.draws, official);
const report = core.analyze(history.draws);
report.optimized_eight = JSON.parse(read('docs/data/539-best-eight.json'));
core.assertOptimizedSources(report.optimized_eight,report.records);
report.optimized_matches = core.summarizeOptimizedMatches(report.optimized_eight,report.records);
report.separate_top8 = Object.fromEntries([3, 4, 5].map(size => [size, core.rankCombinations(report.combinations[size].groups.filter(group => size === 5 || group.count >= 2)).slice(0, 8)]));
report.source_sha256 = createHash('sha256').update(raw).digest('hex');
report.method = '完整搜尋01至39任選8碼的61,523,748個候選，分別以308期中同一期剛好開出5、4、3碼的期數最大化，三種目標獨立搜尋；同最高期數時採號碼順序最小的一組。另保留個別號碼次數、組合明細及逐期第一格重建資料。';
const out = path.join(root, 'outputs/539-frequency-top8');
fs.mkdirSync(out, { recursive: true });
fs.mkdirSync(path.join(out,'optimized'), { recursive: true });
fs.writeFileSync(path.join(out, 'analysis.json'), JSON.stringify(report, null, 2) + '\n');
fs.writeFileSync(path.join(out, 'optimized/best-eight-hits.csv'), core.toOptimizedEightCSV(report.optimized_eight));
fs.writeFileSync(path.join(out, 'optimized/best-eight-comparison.csv'), core.toOptimizedComparisonCSV(report.optimized_eight));
const groupedMatches = [...report.optimized_matches].sort((a,b)=>b.target-a.target || b.hit_count-a.hit_count || b.draw_date.localeCompare(a.draw_date));
fs.writeFileSync(path.join(out, 'optimized/best-eight-all-hits.csv'), core.toOptimizedMatchesCSV(groupedMatches));
const fixed = report.fixed_top8_cooccurrence;
const fixedMatches = [5,4,3].flatMap(count => fixed.records.filter(row=>row.hit_count===count));
fs.writeFileSync(path.join(out, 'fixed-eight-cooccurrence.json'), JSON.stringify({ start_date: report.start_date, end_date: report.end_date, ...fixed }, null, 2) + '\n');
fs.writeFileSync(path.join(out, 'fixed-eight-cooccurrence.csv'), core.toFixedTop8CSV(fixed, fixedMatches));
fs.writeFileSync(path.join(out, 'fixed-eight-all-308.csv'), core.toFixedTop8CSV(fixed));
fs.writeFileSync(path.join(out, 'top8-number-frequency.csv'), core.toNumberFrequencyCSV(report.number_frequency.slice(0, 8)));
fs.writeFileSync(path.join(out, 'all39-number-frequency.csv'), core.toNumberFrequencyCSV(report.number_frequency));
fs.writeFileSync(path.join(out, 'top8-combinations-by-size.csv'), core.toCombinationsCSV([3, 4, 5].flatMap(size => report.separate_top8[size])));
for (const size of [5, 4, 3]) fs.writeFileSync(path.join(out, `combinations-${size}.csv`), core.toCombinationsCSV(report.combinations[size].groups));
const repeatedGroups = core.rankCombinations([3, 4, 5].flatMap(size => report.combinations[size].groups).filter(group => group.count >= 2));
fs.writeFileSync(path.join(out, 'repeated-combinations-all.csv'), core.toCombinationsCSV(repeatedGroups));
for (const size of [3, 4, 5]) fs.writeFileSync(path.join(out, `repeated-combinations-${size}.csv`), core.toCombinationsCSV(core.rankCombinations(repeatedGroups.filter(group => group.size === size))));
fs.writeFileSync(path.join(out, 'all-308.csv'), core.toCSV(report.records));
let html = read('docs/539-frequency-top8.html')
  .replace('href="index.html"', 'href="https://hsu7183.github.io/Numeris-Cloud/"')
  .replace('href="daily539-report.html"', 'href="https://hsu7183.github.io/Numeris-Cloud/daily539-report.html"')
  .replace('<link rel="stylesheet" href="539-frequency-top8.css?v=14">', () => `<style>${read('docs/539-frequency-top8.css')}</style>`)
  .replace('<script src="539-frequency-top8-core.js?v=14" defer></script>', '')
  .replace('<script src="539-frequency-top8.js?v=14" defer></script>', '')
  .replace('每次開啟重新計算最近308期。', `此離線快照截止 ${report.end_date}，共308個核對期。`)
  .replace('</body>', () => `<script>${read('docs/539-frequency-top8-core.js')}</script><script>window.frequencyTop8Snapshot=${JSON.stringify(report)};</script><script>${read('docs/539-frequency-top8.js')}</script></body>`);
fs.writeFileSync(path.join(out, 'index.html'), html);
console.log(JSON.stringify({ range: [report.start_date, report.end_date], trials: report.trial_count,
  optimized_sets: report.optimized_eight.sets.map(group=>({target:group.target,numbers:group.numbers,match_count:group.match_count})), output: out }));
