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
report.source_sha256 = createHash('sha256').update(raw).digest('hex');
report.method = '前18期，頻次降序、漏期降序、球號升序；每期前8碼與該期開獎交集；開獎前回推。';
const out = path.join(root, 'outputs/539-frequency-top8');
fs.mkdirSync(out, { recursive: true });
fs.writeFileSync(path.join(out, 'analysis.json'), JSON.stringify(report, null, 2) + '\n');
fs.writeFileSync(path.join(out, 'matches.csv'), core.toCSV(report.records.filter(r => r.hit_count >= 3)));
fs.writeFileSync(path.join(out, 'all-308.csv'), core.toCSV(report.records));
let html = read('docs/539-frequency-top8.html')
  .replace('href="index.html"', 'href="https://hsu7183.github.io/Numeris-Cloud/"')
  .replace('href="daily539-report.html"', 'href="https://hsu7183.github.io/Numeris-Cloud/daily539-report.html"')
  .replace('<link rel="stylesheet" href="539-frequency-top8.css?v=2">', () => `<style>${read('docs/539-frequency-top8.css')}</style>`)
  .replace('<script src="539-frequency-top8-core.js?v=2" defer></script>', '')
  .replace('<script src="539-frequency-top8.js?v=2" defer></script>', '')
  .replace('每次開啟重新計算最近308期。', `此離線快照截止 ${report.end_date}，共308個核對期。`)
  .replace('</body>', () => `<script>${read('docs/539-frequency-top8-core.js')}</script><script>window.frequencyTop8Snapshot=${JSON.stringify(report)};</script><script>${read('docs/539-frequency-top8.js')}</script></body>`);
fs.writeFileSync(path.join(out, 'index.html'), html);
console.log(JSON.stringify({ range: [report.start_date, report.end_date], trials: report.trial_count,
  hit5: report.histogram[5], hit4: report.histogram[4], hit3: report.histogram[3], output: out }));
