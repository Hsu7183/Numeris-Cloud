(function(){
  'use strict';
  const $=id=>document.getElementById(id),api=window.lotto649Eight,pad=n=>String(n).padStart(2,'0');
  const ball=(n,hit=false)=>`<span class="ball${hit?' hit':''}">${pad(n)}</span>`;
  function download(content,name,end){const url=URL.createObjectURL(new Blob([content],{type:'text/csv;charset=utf-8'})),a=document.createElement('a');a.href=url;a.download=`大樂透_308期_${name}_${end}.csv`;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);}
  async function load(){try{
    let inputs=window.lotto649EightSnapshot;
    if(!inputs){const stamp=Date.now(),read=async path=>{const r=await fetch(path+'?eight='+stamp,{cache:'no-store'});if(!r.ok)throw new Error('大樂透資料載入失敗。');return r.json();};const [optimized,history,official]=await Promise.all([read('../data/649-best-eight.json'),read('../data/649-history.json'),read('../data/lotto649.json')]);inputs={optimized,history,official};}
    const result=api.analyze(inputs.optimized,inputs.history,inputs.official),groups=[...result.sets].sort((a,b)=>b.target-a.target);
    $('date-range').textContent=`${result.start_date} ～ ${result.end_date} · 完整308期`;
    $('cutoff').textContent=`最新第${result.latest_draw_no}期`;
    $('optimized-comparison-scope').textContent=`同一批308期，逐組核對6個主號；每一期按實際命中碼數歸類。`;
    $('optimized-comparison-rows').innerHTML=groups.map(g=>`<tr data-target="${g.target}"><th scope="row">${g.target}碼最多組</th><td class="comparison-numbers">${g.numbers.map(pad).join(' ')}</td>${[5,4,3].map(h=>`<td data-hits="${h}" class="comparison-count${h===g.target?' comparison-goal':''}"><strong>${g.exact_counts[h]}</strong><small>期</small></td>`).join('')}</tr>`).join('');
    $('optimized-comparison-hits-scope').textContent=`共${result.comparison_matches.length}筆組別命中紀錄；每組依中5、4、3碼分類，各類由近到遠排列。✓標示本組命中的主號，特別號另列。`;
    $('optimized-comparison-hit-groups').innerHTML=groups.map(g=>`<article class="comparison-hit-group" id="comparison-hit-group-${g.target}" data-target="${g.target}" aria-labelledby="group-title-${g.target}"><header class="comparison-group-heading"><h3 id="group-title-${g.target}">${g.target}碼最多組</h3><p>本組8碼</p><div class="comparison-group-numbers" aria-label="本組8個號碼">${g.numbers.map(n=>ball(n)).join('')}</div></header>${[5,4,3].map(h=>{
      const rows=result.comparison_matches.filter(r=>r.target===g.target&&r.hit_count===h);
      return `<section class="comparison-hit-category" data-hits="${h}" aria-labelledby="category-${g.target}-${h}"><h4 id="category-${g.target}-${h}" style="font-size:17px;margin:0;padding:18px">剛好中${h}碼 · ${rows.length}期</h4>${rows.length?`<div class="comparison-wrap"><table class="combination-table comparison-hit-table"><caption class="sr-only">${g.target}碼最多組中${h}個主號的全部期別、日期、完整6主號及特別號，由近到遠排列</caption><thead><tr><th scope="col">命中期別／日期</th><th scope="col">當期開獎6主號 <small>✓＝本組命中；特別號另列</small></th></tr></thead><tbody>${rows.map(r=>`<tr data-target="${g.target}" data-hits="${h}" data-issue="${r.draw_no}"><td data-label="命中期別／日期"><span>${r.draw_no}</span><time class="draw-date" datetime="${r.draw_date}">${r.draw_date}</time></td><td data-label="當期6主號／特別號"><div class="balls main-balls" aria-label="命中主號${r.hit_numbers.map(pad).join('、')}">${r.numbers.map(n=>ball(n,r.hit_numbers.includes(n))).join('')}</div><div class="draw-special">特別號 ${r.special_numbers.map(n=>ball(n)).join('')}</div></td></tr>`).join('')}</tbody></table></div>`:`<p class="comparison-category-empty">這308期沒有剛好中${h}個主號的紀錄（0期）。</p>`}</section>`;
    }).join('')}</article>`).join('');
    $('search-proof').textContent=`已完整比對${result.search.checked_candidates.toLocaleString('zh-TW')}組8碼，每組核對308期。各目標同最高期數時，以整組號碼由小到大的順序取一組；同最高期數組數依序為${groups.map(g=>g.optimal_tie_count).join('、')}。`;
    $('download-comparison').addEventListener('click',()=>download(api.toComparisonCSV(result),'三組8碼比較表',result.end_date));
    $('download-hits').addEventListener('click',()=>download(api.toMatchesCSV(result),'三組8碼全部命中明細',result.end_date));
    $('report').hidden=false;$('load-status').hidden=true;
  }catch(error){$('load-status').textContent=error.message||'大樂透資料核對失敗。';$('load-status').setAttribute('role','alert');}}
  load();
})();
