function trendDates(data) {
  const rows = data.frequency.rows;
  const writing = data.write_in_dates?.length === 3
    ? '手寫列預計開獎日 ' + data.write_in_dates.join('、')
    : '最新一期下方留 3 列供手寫';
  return '近 ' + rows.length + ' 期開獎日 ' + rows[0].date + ' ～ ' +
    rows.at(-1).date + '｜製表日 ' + data.report_date + '｜' + writing;
}

function setTrendDownloads(report, data, version) {
  const lotto = report === 'lotto649';
  const game = lotto ? '大樂透' : '今彩539';
  const names = {
    'latest-with-trends.pdf': (lotto ? '開獎總表' : '每日總表') + '_頻漏_次數_五區球號對照表',
    'frequency.pdf': '頻漏_近30期',
    'counts.pdf': '次數_近30期',
    'five-groups.pdf': '五區球號對照表_近18期',
  };
  for (const [file, name] of Object.entries(names)) {
    const path = 'reports/' + report + '/trends/' + file;
    for (const link of document.querySelectorAll(`a[download][href="${path}"]`)) {
      link.href = path + version;
      link.download = `${game}_${name}_開獎至${data.cutoff}.pdf`;
    }
  }
}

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
    el('trend-status').textContent = trendDates(data);
    setTrendDownloads(report, data, version);
    for (const img of document.querySelectorAll('.trend-preview')) img.src = base + img.dataset.kind + '.png' + version;
    el('trend-coverage').textContent = ['frequency','counts'].map(kind => {
      const table = data[kind];
      const total = table.totals.reduce((a,b) => a+b,0);
      return (kind === 'frequency' ? '頻漏' : '次數') + ' ' + table.verified_rows + ' 期，共 ' +
        total + ' 個命中球號，其中 ' + table.reconstructed_rows.length + ' 期回推';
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
    dates.textContent = trendDates(data);
    const version = '?v=' + encodeURIComponent(data.generated_at);
    for (const img of section.querySelectorAll('img')) img.src += version;
    setTrendDownloads('lotto649', data, version);
  } catch {
    dates.textContent = '大樂透日期暫時無法核對，請以表內日期為準。';
  }
})();
