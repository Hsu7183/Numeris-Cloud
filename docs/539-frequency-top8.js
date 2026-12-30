(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const api = window.frequencyTop8;
  let result, filter = 'all', visible = [];
  const pad = n => String(n).padStart(2, '0');
  const ball = (n, hit) => `<span class="ball${hit ? ' hit' : ''}"${hit ? ' title="命中"' : ''}>${pad(n)}</span>`;

  function render() {
    visible = result.records.filter(row => filter === 'all' ||
      (filter === 'matches' ? row.hit_count >= 3 : row.hit_count === Number(filter)));
    document.querySelectorAll('[data-filter]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.filter === filter)));
    $('visible-count').textContent = `顯示 ${visible.length} 期／共 ${result.trial_count} 期`;
    $('download').disabled = !visible.length;
    $('rows').innerHTML = visible.map(row => {
      const hit = new Set(row.hit_numbers), drawn = new Set(row.numbers);
      return `<tr data-issue="${row.draw_no}" data-hits="${row.hit_count}">
        <td class="record-info"><span class="issue"><span class="near">${row.latest_index}</span>${row.draw_no}</span><span class="draw-date">${row.draw_date}</span><span class="cutoff">統計截至 ${row.cutoff_date}<br>第${row.cutoff_no}期</span><p class="field-label">當期開獎5碼</p><div class="balls actual">${row.numbers.map(n => ball(n, hit.has(n))).join('')}</div><p class="result">前8名命中${row.hit_count}碼</p><div class="balls hit-combination">${row.hit_numbers.map(n => ball(n, true)).join('') || '—'}</div></td>
        <td class="ranking-cell"><div class="window-label">第一格完整39碼 · ${row.window_start}～${row.cutoff_date}</div><div class="ranking-grid">${row.ranking.map((x, i) => `<div class="rank-cell${i < 8 ? ' top-eight' : ''}" data-rank="${i + 1}" data-number="${x.number}" aria-label="第${i + 1}名，${pad(x.number)}號，頻${x.frequency}，漏${x.gap}${i < 8 ? '，前8名' : ''}${drawn.has(x.number) ? '，當期開出' : ''}"><span class="rank-position">${i + 1}</span>${ball(x.number, drawn.has(x.number))}<small>頻${x.frequency}<br>漏${x.gap}</small></div>`).join('')}</div></td>
      </tr>`;
    }).join('');
    $('empty').hidden = visible.length > 0;
    $('empty').textContent = filter === 'matches' ? '這308期沒有命中3至5碼的紀錄。' : `這308期沒有精確命中${filter}碼的紀錄。`;
  }

  async function load() {
    try {
      const stamp = Date.now();
      const read = async path => {
        const response = await fetch(`${path}?top8=${stamp}`, { cache: 'no-store' });
        if (!response.ok) throw new Error('官方歷史資料載入失敗，請稍後重試。');
        return response.json();
      };
      if (window.frequencyTop8Snapshot) {
        result = window.frequencyTop8Snapshot;
      } else {
        const [history, official] = await Promise.all([read('data/539-workbench.json'), read('data/daily539.json')]);
        api.assertSourcesAgree(history.draws, official);
        result = api.analyze(history.draws);
      }
      $('date-range').textContent = `${result.start_date} ～ ${result.end_date} · 完整308期`;
      $('cutoff').textContent = `最新第${result.latest_draw_no}期`;
      for (const n of [5, 4, 3]) {
        $('count-' + n).textContent = result.histogram[n];
        $('rate-' + n).textContent = (result.histogram[n] / result.trial_count * 100).toFixed(2) + '%';
      }
      $('distribution').innerHTML = [5, 4, 3, 2, 1, 0].map(n => `<span>中${n}碼 <strong>${result.histogram[n]}</strong> 期</span>`).join('');
      document.querySelectorAll('[data-filter]').forEach(button => button.addEventListener('click', () => {
        filter = button.dataset.filter; render();
      }));
      $('download').addEventListener('click', () => {
        const blob = new Blob([api.toCSV(visible)], { type: 'text/csv;charset=utf-8' });
        const url = URL.createObjectURL(blob), anchor = document.createElement('a');
        anchor.href = url; anchor.download = `539頻漏前8名_308期_${filter}_${result.end_date}.csv`;
        document.body.append(anchor); anchor.click(); anchor.remove();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      });
      render(); $('report').hidden = false; $('load-status').hidden = true;
    } catch (error) {
      $('load-status').textContent = error.message || '資料驗證失敗，請稍後重試。';
      $('load-status').setAttribute('role', 'alert');
    }
  }
  load();
})();
