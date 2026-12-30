/* Export the browser calculation as auditable JSON/CSV and one offline HTML. */
const fs = require('node:fs');
const path = require('node:path');
const { createHash } = require('node:crypto');
const root = path.resolve(__dirname, '..');
const core = require('../docs/539-frequency-top8-core.js');
const read = p => fs.readFileSync(path.join(root, p), 'utf8');
const raw = read('docs/data/539-workbench.json');
const history = JSON.parse(raw), official = JSON.parse(read('docs/data/daily539.json'));
core.assertSourcesAgree(history.draws, official);
const report = core.analyze(history.draws);
report.separate_top8 = Object.fromEntries([3, 4, 5].map(size => [size, core.rankCombinations(report.combinations[size].groups.filter(group => size === 5 || group.count >= 2)).slice(0, 8)]));
report.source_sha256 = createHash('sha256').update(raw).digest('hex');
report.method = '組合統計：308期每期開獎5碼拆成1組5碼、5組4碼、10組3碼，依號碼合併計次；涵蓋01至39全部號碼。依出現次數降序、最近命中日降序、碼數升序、號碼升序排名，標出組合榜第1至8名。逐期第一格：開獎前18期，頻次降序、漏期降序、球號升序。';
const out = path.join(root, 'outputs/539-frequency-top8');
fs.mkdirSync(out, { recursive: true });
fs.writeFileSync(path.join(out, 'analysis.json'), JSON.stringify(report, null, 2) + '\n');
fs.writeFileSync(path.join(out, 'top8-combinations-by-size.csv'), core.toCombinationsCSV([3, 4, 5].flatMap(size => report.separate_top8[size])));
for (const size of [5, 4, 3]) fs.writeFileSync(path.join(out, `combinations-${size}.csv`), core.toCombinationsCSV(report.combinations[size].groups));
const repeatedGroups = core.rankCombinations([3, 4, 5].flatMap(size => report.combinations[size].groups).filter(group => group.count >= 2));
fs.writeFileSync(path.join(out, 'repeated-combinations-all.csv'), core.toCombinationsCSV(repeatedGroups));
for (const size of [3, 4, 5]) fs.writeFileSync(path.join(out, `repeated-combinations-${size}.csv`), core.toCombinationsCSV(core.rankCombinations(repeatedGroups.filter(group => group.size === size))));
fs.writeFileSync(path.join(out, 'all-308.csv'), core.toCSV(report.records));
let html = read('docs/539-frequency-top8.html')
  .replace('href="index.html"', 'href="https://hsu7183.github.io/Numeris-Cloud/"')
  .replace('href="daily539-report.html"', 'href="https://hsu7183.github.io/Numeris-Cloud/daily539-report.html"')
  .replace('<link rel="stylesheet" href="539-frequency-top8.css?v=8">', () => `<style>${read('docs/539-frequency-top8.css')}</style>`)
  .replace('<script src="539-frequency-top8-core.js?v=8" defer></script>', '')
  .replace('<script src="539-frequency-top8.js?v=8" defer></script>', '')
  .replace('每次開啟重新計算最近308期。', `此離線快照截止 ${report.end_date}，共308個核對期。`)
  .replace('</body>', () => `<script>${read('docs/539-frequency-top8-core.js')}</script><script>window.frequencyTop8Snapshot=${JSON.stringify(report)};</script><script>${read('docs/539-frequency-top8.js')}</script></body>`);
fs.writeFileSync(path.join(out, 'index.html'), html);
console.log(JSON.stringify({ range: [report.start_date, report.end_date], trials: report.trial_count,
  combinations: Object.fromEntries([5, 4, 3].map(n => [n, { distinct: report.combinations[n].distinct_count, occurrences: report.combinations[n].total_occurrences }])), output: out }));
