(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const api = window.frequencyTop8;
  let result, groupSize = 'all', visibleGroups = [], separateTop8 = [];
  const pad = n => String(n).padStart(2, '0');
  const ball = (n, hit) => `<span class="ball${hit ? ' hit' : ''}">${pad(n)}</span>`;

  function renderOptimizedEight() {
    const optimized = result.optimized_eight;
    const comparisonGroups = [...optimized.sets].sort((a,b)=>b.target-a.target);
    $('optimized-comparison-scope').textContent = `${optimized.start_date} ～ ${optimized.end_date}，同一批${optimized.source_draw_count}期逐組核對；每期按剛好命中5碼、4碼、3碼分別計期。`;
    $('optimized-comparison-rows').innerHTML = comparisonGroups.map(group=>`<tr data-target="${group.target}"><th scope="row">${group.target}碼最多組</th><td class="comparison-numbers">${group.numbers.map(pad).join(' ')}</td>${[5,4,3].map(hit=>`<td data-hits="${hit}" class="comparison-count${group.target===hit?' comparison-goal':''}"><strong>${group.exact_counts[hit]}</strong><small>期</small></td>`).join('')}</tr>`).join('');
    $('download-comparison').addEventListener('click',()=>downloadCSV(api.toOptimizedComparisonCSV(optimized),'三組8碼_中5-4-3碼比較表'));
    const comparisonMatches = api.summarizeOptimizedMatches(optimized, result.records)
      .sort((a,b)=>b.target-a.target || b.hit_count-a.hit_count || b.draw_date.localeCompare(a.draw_date));
    $('optimized-comparison-hits-scope').textContent = `共${comparisonMatches.length}筆組別命中紀錄，分成三組8碼；每組依剛好中5碼、4碼、3碼分類，各類由近到遠排列。勾號標示本組命中的號碼。`;
    $('optimized-comparison-hit-groups').innerHTML = comparisonGroups.map(group=>`<article class="comparison-hit-group" id="comparison-hit-group-${group.target}" data-target="${group.target}" aria-labelledby="comparison-hit-group-title-${group.target}">
      <header class="comparison-group-heading"><h4 id="comparison-hit-group-title-${group.target}">${group.target}碼最多組</h4><p>本組8碼</p><div class="comparison-group-numbers" aria-label="本組8個號碼">${group.numbers.map(n=>ball(n,false)).join('')}</div></header>
      ${[5,4,3].map(hits=>{
        const rows = comparisonMatches.filter(row=>row.target===group.target && row.hit_count===hits);
        return `<section class="comparison-hit-category" data-hits="${hits}" aria-labelledby="comparison-hit-category-${group.target}-${hits}"><h5 id="comparison-hit-category-${group.target}-${hits}">剛好中${hits}碼 · ${rows.length}期</h5>
          ${rows.length ? `<div class="comparison-wrap"><table class="combination-table comparison-hit-table"><caption class="sr-only">${group.target}碼最多組剛好中${hits}碼的命中期別、日期及完整開獎5碼，各期由近到遠排列，勾號為命中</caption><thead><tr><th scope="col">命中期別／日期</th><th scope="col">當期開獎5碼 <small>✓＝本組命中</small></th></tr></thead><tbody id="optimized-comparison-hit-rows-${group.target}-${hits}">${rows.map(row=>`<tr data-target="${row.target}" data-hits="${row.hit_count}" data-issue="${row.draw_no}"><td data-label="命中期別／日期"><span class="comparison-hit-issue">${row.draw_no}</span><time class="draw-date" datetime="${row.draw_date}">${row.draw_date}</time></td><td data-label="當期開獎5碼（✓為命中）"><div class="balls" aria-label="當期開獎5碼，命中${row.hit_numbers.map(pad).join('、')}">${row.numbers.map(n=>ball(n,row.hit_numbers.includes(n))).join('')}</div></td></tr>`).join('')}</tbody></table></div>` : `<p class="comparison-category-empty">這308期沒有剛好中${hits}碼的紀錄（0期）。</p>`}</section>`;
      }).join('')}</article>`).join('');
    $('download-comparison-hits').addEventListener('click',()=>downloadCSV(api.toOptimizedMatchesCSV(comparisonMatches),'三組8碼_全部中5-4-3碼明細'));
    $('optimized-eight-scope').textContent = `統計 ${optimized.start_date} ～ ${optimized.end_date} 全部308期。從01～39重新選8碼，分別讓同一期剛好開出5碼、4碼、3碼的期數最多；三種目標各自搜尋。`;
    $('optimized-eight-results').innerHTML = [...optimized.sets].sort((a,b)=>b.target-a.target).map(group => {
      const members = new Set(group.numbers);
      return `<article class="optimized-board" id="optimized-eight-${group.target}" data-target="${group.target}">
        <div class="optimized-heading"><div><h3>${group.target}碼同開最多的8碼</h3><p>同一期剛好開出${group.target}碼</p></div><strong id="optimized-count-${group.target}">${group.match_count}<small>期</small></strong></div>
        <div class="optimized-numbers" id="optimized-numbers-${group.target}" aria-label="${group.target}碼同開最多的8個號碼">${group.numbers.map(n=>ball(n,false)).join('')}</div>
        <p class="optimized-ties">${group.optimal_tie_count===1 ? '此最高期數只有這一組8碼。' : `共有${group.optimal_tie_count}組8碼達到相同最高期數；此處依號碼順序列出一組。`}</p>
        <details class="optimized-records"><summary>查看${group.match_count}期命中期別與開獎號碼</summary><div class="combination-wrap"><table class="combination-table fixed-eight-table"><caption class="sr-only">${group.target}碼同開最多的8碼及全部命中紀錄</caption><thead><tr><th scope="col">命中期別／日期</th><th scope="col">這組8碼中開出的號碼</th><th scope="col">當期完整開獎5碼</th></tr></thead><tbody id="optimized-rows-${group.target}">${group.records.map(row=>`<tr data-issue="${row.draw_no}"><td data-label="命中期別／日期"><strong>${row.draw_no}</strong><span class="draw-date">${row.draw_date}</span></td><td data-label="這組8碼中開出的號碼"><div class="balls">${row.hit_numbers.map(n=>ball(n,true)).join('')}</div></td><td data-label="當期完整開獎5碼"><div class="balls">${row.numbers.map(n=>ball(n,members.has(n))).join('')}</div></td></tr>`).join('')}</tbody></table></div></details>
      </article>`;
    }).join('');
    $('optimized-eight-proof').textContent = `已完整比對 ${optimized.search.checked_candidates.toLocaleString()} 組8碼，每組均核對308期。各榜以實際同時開出的碼數計期；同最高期數時，以整組號碼由小到大的順序選一組。`;
    $('download-optimized-eight').addEventListener('click',()=>downloadCSV(api.toOptimizedEightCSV(optimized),'5-4-3碼同開最多三組8碼'));
  }

  function renderNumberFrequency() {
    const top = result.number_frequency.slice(0, 8);
    $('frequency-scope').textContent = `統計 ${result.start_date} ～ ${result.end_date} 全部${result.trial_count}期，每期5碼，共${result.total_number_occurrences.toLocaleString()}次號碼出現。將01～39各自累計次數，取最多的8個號碼；同次數按號碼由小到大排列。`;
    $('frequency-picks').innerHTML = top.map(row => `<div class="frequency-pick" data-number="${row.number}"><span>第${row.rank}名</span><b>${pad(row.number)}</b><strong>${row.count}次</strong></div>`).join('');
    $('frequency-rows').innerHTML = top.map(row => `<tr data-number="${row.number}" data-rank="${row.rank}" data-count="${row.count}">
      <td data-label="名次">第${row.rank}名</td><td data-label="號碼">${ball(row.number, false)}</td><td data-label="出現次數"><strong class="occurrence-count">${row.count}</strong> 次</td>
      <td data-label="命中期別／日期"><details><summary>查看全部${row.count}期命中紀錄</summary><ul class="occurrence-list">${row.draws.map(draw => `<li><span>${draw.draw_no}</span><time datetime="${draw.draw_date}">${draw.draw_date}</time></li>`).join('')}</ul></details></td>
    </tr>`).join('');
    $('frequency-total').textContent = `核對：39個號碼累計 ${result.number_frequency.reduce((sum, row) => sum + row.count, 0).toLocaleString()} 次，等於 ${result.trial_count}期 × 5碼。`;
    $('download-frequency').addEventListener('click', () => downloadCSV(api.toNumberFrequencyCSV(top), '號碼出現次數前8名'));
  }

  function combinationRow(group) {
    return `<tr class="${group.is_top8 ? 'top-combination' : ''}" data-rank="${group.rank}" data-combination="${group.numbers.join('-')}" data-count="${group.count}">
      <td data-label="統計名次／組合號碼"><div class="combination-rank">第${group.rank}名${group.is_top8 ? '<span class="rank-badge">組合榜前8名</span>' : ''}</div><div class="window-label">${group.size}碼組合</div><div class="balls combination-balls">${group.numbers.map(n => ball(n, false)).join('')}</div></td>
      <td data-label="出現次數"><strong class="occurrence-count">${group.count}</strong> 次</td>
      <td data-label="命中期別／日期"><ul class="occurrence-list">${group.draws.map(row => `<li><span>${row.draw_no}</span><time datetime="${row.draw_date}">${row.draw_date}</time></li>`).join('')}</ul></td>
    </tr>`;
  }

  function renderFixedTop8() {
    const stats = result.fixed_top8_cooccurrence, fixed = new Set(stats.fixed_numbers);
    $('fixed-eight-scope').textContent = `固定使用 ${stats.fixed_numbers.map(pad).join('、')}，核對 ${result.start_date} ～ ${result.end_date} 同一批${stats.trial_count}期。每期按這8碼中實際同時開出的個數歸類，分別計算剛好5碼、4碼、3碼的期數。`;
    $('fixed-eight-summary').innerHTML = [5,4,3].map(count => `<div class="fixed-hit-card"><span>同一期剛好${count}碼</span><strong>${stats.exact_counts[count]}<small>期</small></strong></div>`).join('');
    $('fixed-eight-boards').innerHTML = [5,4,3].map(count => {
      const rows = stats.records.filter(row => row.hit_count === count);
      return `<article class="top8-board fixed-hit-board" id="fixed-eight-board-${count}" aria-labelledby="fixed-eight-title-${count}"><div class="top8-board-heading"><h3 id="fixed-eight-title-${count}">剛好${count}碼一起開出 · ${rows.length}期</h3></div>
      ${rows.length ? `<div class="combination-wrap"><table class="combination-table fixed-eight-table"><caption class="sr-only">固定8碼同一期剛好開出${count}碼的全部紀錄，由近到遠</caption><thead><tr><th scope="col">開獎期別／日期</th><th scope="col">這8碼中開出的號碼</th><th scope="col">當期完整開獎5碼 <small>綠底為這8碼中的號碼</small></th></tr></thead><tbody id="fixed-eight-rows-${count}">${rows.map(row => `<tr data-issue="${row.draw_no}" data-hits="${count}"><td data-label="開獎期別／日期"><strong>${row.draw_no}</strong><span class="draw-date">${row.draw_date}</span></td><td data-label="這8碼中開出的號碼"><div class="balls fixed-matched">${row.hit_numbers.map(n=>ball(n,true)).join('')}</div></td><td data-label="當期完整開獎5碼"><div class="balls">${row.numbers.map(n=>ball(n,fixed.has(n))).join('')}</div></td></tr>`).join('')}</tbody></table></div>` : `<p class="empty">這308期沒有剛好${count}碼一起開出的紀錄。</p>`}</article>`;
    }).join('');
    const selected = [5,4,3].flatMap(count => stats.records.filter(row=>row.hit_count===count));
    $('download-fixed-eight').addEventListener('click', () => downloadCSV(api.toFixedTop8CSV(stats,selected), '固定8碼_同時開出5-4-3碼紀錄'));
  }

  function renderSeparateTop8(repeated) {
    separateTop8 = [];
    $('top8-scope').textContent = `${result.start_date} ～ ${result.end_date}，各碼數依出現次數獨立排名；${repeated ? '3碼、4碼只列出出現2次以上的組合' : '3碼、4碼列出全部出現過的組合'}。5碼榜直接統計全部5碼組合，包含只出現1次的組合。次數多者在前，同次數依最近命中日、號碼排序。`;
    $('separate-top8-boards').innerHTML = [3, 4, 5].map(size => {
      const ranked = api.rankCombinations(result.combinations[size].groups.filter(group => size === 5 || !repeated || group.count >= 2));
      const top = ranked.slice(0, 8);
      separateTop8.push(...top);
      return `<article class="top8-board" id="top8-board-${size}" aria-labelledby="top8-title-${size}">
        <div class="top8-board-heading"><h3 id="top8-title-${size}">${size}碼組合前8名</h3><p>${size === 5 ? '統計全部' + result.trial_count + '期的5碼組合（包含出現1次），' : '符合條件'}共 ${ranked.length.toLocaleString()} 組，列出 ${top.length} 組。</p></div>
        ${top.length ? `<div class="combination-wrap"><table class="combination-table"><caption class="sr-only">${size}碼組合獨立前8名、出現次數及全部命中期別</caption><thead><tr><th scope="col">名次／組合號碼</th><th scope="col">出現次數</th><th scope="col">命中期別／日期</th></tr></thead><tbody id="top8-rows-${size}">${top.map(combinationRow).join('')}</tbody></table></div>` : `<p class="empty top8-empty">這308期沒有${size}碼${repeated ? '重複出現2次以上' : '符合條件'}的組合。</p>`}
      </article>`;
    }).join('');
    $('download-top8').disabled = !separateTop8.length;
  }

  function downloadCSV(content, label) {
    const blob = new Blob([content], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob), anchor = document.createElement('a');
    anchor.href = url; anchor.download = `539_308期_${label}_${result.end_date}.csv`;
    document.body.append(anchor); anchor.click(); anchor.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function renderCombinations() {
    const repeated = $('repeated-only').checked;
    const groups = groupSize === 'all' ? [3, 4, 5].flatMap(size => result.combinations[size].groups) : result.combinations[groupSize].groups;
    visibleGroups = api.rankCombinations(groups.filter(group => !repeated || group.count >= 2));
    const byRecent = (a, b) => b.draws[0].draw_date.localeCompare(a.draws[0].draw_date) || a.size - b.size;
    if ($('group-sort').value === 'recent') visibleGroups.sort(byRecent);
    document.querySelectorAll('[data-group-size]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.groupSize === groupSize)));
    for (const n of [5, 4, 3]) {
      const shown = result.combinations[n].groups.filter(group => !repeated || group.count >= 2);
      $('count-' + n).textContent = shown.length.toLocaleString();
      $('total-' + n).textContent = `${repeated ? '重複組合' : '全部組合'}共出現 ${shown.reduce((sum, group) => sum + group.count, 0).toLocaleString()} 次`;
    }
    const sizeLabel = groupSize === 'all' ? '3／4／5碼' : `${groupSize}碼`;
    const orderLabel = $('group-sort').value === 'count' ? '出現次數多到少，同次數由近到遠' : '由近到遠';
    $('combination-summary').textContent = `${sizeLabel}${repeated ? '重複2次以上' : '全部'}組合共 ${visibleGroups.length.toLocaleString()} 組，累計 ${visibleGroups.reduce((sum, group) => sum + group.count, 0).toLocaleString()} 次；依${orderLabel}排列。`;
    $('combination-rows').innerHTML = visibleGroups.map(combinationRow).join('');
    $('no-combinations').hidden = visibleGroups.length > 0;
    $('no-combinations').textContent = `這308期沒有${sizeLabel}${repeated ? '重複出現2次以上' : '符合條件'}的組合。`;
    $('download-combinations').disabled = !visibleGroups.length;
    renderSeparateTop8(repeated);
  }

  function renderHistory() {
    $('rows').innerHTML = result.records.map(row => {
      const drawn = new Set(row.numbers);
      return `<tr data-issue="${row.draw_no}">
        <td class="record-info"><span class="issue"><span class="near">${row.latest_index}</span>${row.draw_no}</span><span class="draw-date">${row.draw_date}</span><span class="cutoff">統計截至 ${row.cutoff_date}<br>第${row.cutoff_no}期</span><p class="field-label">當期開獎5碼</p><div class="balls actual">${row.numbers.map(n => ball(n, true)).join('')}</div></td>
        <td class="ranking-cell"><div class="window-label">第一格完整39碼 · ${row.window_start}～${row.cutoff_date}</div><div class="ranking-grid">${row.ranking.map((x, i) => `<div class="rank-cell" data-rank="${i + 1}" data-number="${x.number}" aria-label="第${i + 1}名，${pad(x.number)}號，頻${x.frequency}，漏${x.gap}${drawn.has(x.number) ? '，當期開出' : ''}"><span class="rank-position">${i + 1}</span>${ball(x.number, drawn.has(x.number))}<small>頻${x.frequency}<br>漏${x.gap}</small></div>`).join('')}</div></td>
      </tr>`;
    }).join('');
  }

  async function load() {
    try {
      const stamp = Date.now();
      const read = async path => {
        const response = await fetch(`${path}?top8=${stamp}`, { cache: 'no-store' });
        if (!response.ok) throw new Error('歷史資料載入失敗，請稍後重試。');
        return response.json();
      };
      if (window.frequencyTop8Snapshot) result = window.frequencyTop8Snapshot;
      else {
        const [history, official, optimized] = await Promise.all([read('data/539-workbench.json'), read('data/daily539.json'), read('data/539-best-eight.json')]);
        api.assertSourcesAgree(history.draws, official);
        result = api.analyze(history.draws);
        result.optimized_eight = optimized;
      }
      api.assertOptimizedSources(result.optimized_eight,result.records);
      $('date-range').textContent = `${result.start_date} ～ ${result.end_date} · 完整308期`;
      $('cutoff').textContent = `最新第${result.latest_draw_no}期`;
      document.querySelectorAll('[data-group-size]').forEach(button => button.addEventListener('click', () => { groupSize = button.dataset.groupSize; renderCombinations(); }));
      $('repeated-only').addEventListener('change', renderCombinations);
      $('group-sort').addEventListener('change', renderCombinations);
      $('download-top8').addEventListener('click', () => downloadCSV(api.toCombinationsCSV(separateTop8), '3-4-5碼各自前8名'));
      $('download-combinations').addEventListener('click', () => downloadCSV(api.toCombinationsCSV(visibleGroups), `${groupSize === 'all' ? '3-4-5' : groupSize}碼${$('repeated-only').checked ? '重複' : ''}組合`));
      $('download').addEventListener('click', () => downloadCSV(api.toCSV(result.records), '完整39碼頻漏'));
      renderOptimizedEight(); renderNumberFrequency(); renderFixedTop8(); renderCombinations(); renderHistory(); $('report').hidden = false; $('load-status').hidden = true;
    } catch (error) {
      $('load-status').textContent = error.message || '資料驗證失敗，請稍後重試。';
      $('load-status').setAttribute('role', 'alert');
    }
  }
  load();
})();
