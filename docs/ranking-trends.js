(async () => {
  const el = id => document.getElementById(id);
  const report = document.querySelector('.report-page').dataset.report;
  const base = 'reports/' + report + '/trends/';
  try {
    const result = await fetch(base + 'latest.json', {cache:'no-store'});
    if (!result.ok) throw Error();
    const data = await result.json();
    const rows = data.frequency.rows;
    const version = '?v=' + encodeURIComponent(data.generated_at);
    el('trend-status').textContent = data.report_date + ' 輸出｜' + rows[0].date + ' ～ ' +
      rows.at(-1).date + '｜最新一期下方留 3 列供手寫';
    el('trend-bundle').href = base + 'latest-with-trends.pdf' + version;
    for (const img of document.querySelectorAll('.trend-preview')) img.src = base + img.dataset.kind + '.png' + version;
    for (const link of document.querySelectorAll('.trend-download')) link.href = base + link.dataset.kind + '.pdf' + version;
    el('trend-coverage').textContent = ['frequency','counts'].map(kind => {
      const table = data[kind];
      const total = table.totals.reduce((a,b) => a+b,0);
      return (kind === 'frequency' ? '頻漏' : '次數') + ' ' + table.verified_rows + ' 期，共 ' +
        total + ' 格，其中 ' + table.reconstructed_rows.length + ' 期回推';
    }).join('。') + '。';
    const coverage = el('brief-coverage');
    if (coverage) {
      const skipped = data.counts.replayed_without_brief || [];
      coverage.hidden = skipped.length === 0;
      if (skipped.length) {
        coverage.textContent = '「次數」有 ' + skipped.length + ' 期回推時缺少同期 AI 快報，未計入該項。選擇日期可查看各期來源。';
      }
    }
    const select = el('draw-date');
    rows.forEach((row,i) => select.add(new Option(row.date,i)));
    select.selectedIndex = rows.length - 1;
    function show() {
      const f = rows[select.selectedIndex], c = data.counts.rows[select.selectedIndex];
      const source = el('source');
      source.hidden = !c.source_pdf;
      source.removeAttribute('href');
      if (c.source_pdf) {
        source.href = 'reports/' + report + '/archive/' + c.source_pdf.split('/').map(encodeURIComponent).join('/');
        source.textContent = '查看 ' + c.report_date + ' 原表 ↗';
      }
      el('source-note').textContent = ['第 ' + c.draw_no + ' 期，原表資料截至 ' + c.source_cutoff,
        f.note && '頻漏' + f.note, c.note && '次數' + c.note].filter(Boolean).join('。') + '。';
      const body = el('ball-rows');
      body.replaceChildren();
      const pad = n => String(n).padStart(2,'0');
      c.actual_numbers.forEach((ball,j) => {
        const fp = f.positions_by_ball[j], cp = c.positions_by_ball[j];
        const row = body.insertRow();
        for (const value of [pad(ball), pad(fp), f.cells[fp-1], pad(cp), c.cells[cp-1]]) {
          row.insertCell().textContent = value;
        }
      });
    }
    select.addEventListener('change', show);
    show();
    el('audit').hidden = false;
    if (el('audit-link')) el('audit-link').hidden = false;
  } catch {
    el('trend-status').textContent = '最新資料尚待更新，可先開啟最近保存的 PDF。';
  }
})();

// The Lotto preview has its own draw calendar and must still work if 539 fails.
(async () => {
  const section = document.getElementById('lotto649-trends');
  if (!section) return;
  const dates = section.querySelector('[data-lotto-dates]');
  try {
    const result = await fetch('reports/lotto649/trends/latest.json', {cache:'no-store'});
    if (!result.ok) throw Error();
    const data = await result.json();
    const rows = data.frequency.rows;
    dates.textContent = rows[0].date + ' ～ ' + rows.at(-1).date + '｜最新一期下方留 3 列供手寫';
    const version = '?v=' + encodeURIComponent(data.generated_at);
    for (const img of section.querySelectorAll('img')) img.src += version;
    for (const link of section.querySelectorAll('a[download]')) link.href += version;
  } catch {
    dates.textContent = '大樂透日期暫時無法核對，請以表內日期為準。';
  }
})();
