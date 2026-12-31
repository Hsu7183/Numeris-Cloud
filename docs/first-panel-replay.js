(function(root,factory){
  const api=factory();
  if(typeof module==='object'&&module.exports){module.exports=api;return;}
  root.firstPanelReplay=api;
  for(const section of document.querySelectorAll('[data-first-panel-replay]')){
    (async()=>{const status=section.querySelector('[data-replay-status]');try{
      const game=section.dataset.firstPanelReplay,stamp=Date.now();
      if(!['daily539','lotto649'].includes(game))throw Error('無法辨識彩種。');
      const read=async name=>{const response=await fetch(`reports/${game}/${name}?replay=${stamp}`,{cache:'no-store'});if(!response.ok)throw Error('逐期第一格暫時無法載入。');return response.json();};
      const [payload,metadata]=await Promise.all([read('first-panel-replay.json'),read('latest.json')]);
      api.validate(payload,metadata,game==='daily539'?39:49);
      section.querySelector('[data-replay-body]').innerHTML=api.render(payload);
      status.textContent=`${payload.start_date}～${payload.end_date}，完整${payload.draw_count}期。上方是統計完成後依頻次多到少排列的結果，欄內保留原浮水印編號；下方保留每一期開獎前18期的編號與頻漏。`;
    }catch(error){status.textContent=error.message||'逐期第一格核對失敗。';status.setAttribute('role','alert');}})();
  }
})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  const pad=n=>String(n).padStart(2,'0');
  const escape=value=>String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  function validate(data,metadata,balls){
    const fail=()=>{throw Error('逐期第一格的編號、頻漏或期別不一致，請稍後重新整理。');};
    if(!data||data.mode!=='pre_draw_first_panel'||data.draw_count!==308||data.window!==18||data.ball_count!==balls||data.future_data_used!==false||data.main_number_count!==(balls===39?5:6)||!Array.isArray(data.records)||data.records.length!==308||data.latest_draw_no!==metadata.cutoff.draw_no||data.end_date!==metadata.cutoff.draw_date||data.source_sha256!==metadata.first_panel_replay?.source_sha256)fail();
    if(data.records[0].draw_no!==data.latest_draw_no||data.records[0].draw_date!==data.end_date||data.records[data.records.length-1].draw_date!==data.start_date)fail();
    const observed=Array(balls+1).fill(0),gaps=Array(balls+1).fill(308);
    for(let i=0;i<data.records.length;i++){
      const row=data.records[i];
      if(!/^\d{8,9}$/.test(row.draw_no)||!/^\d{4}-\d{2}-\d{2}$/.test(row.draw_date)||!/^\d{4}-\d{2}-\d{2}$/.test(row.cutoff_date)||row.cutoff_date>=row.draw_date||(i&&data.records[i-1].draw_date<=row.draw_date)||!Array.isArray(row.numbers)||row.numbers.length!==data.main_number_count||new Set(row.numbers).size!==data.main_number_count||row.numbers.some(n=>!Number.isInteger(n)||n<1||n>balls)||!Array.isArray(row.cells)||row.cells.length!==balls||new Set(row.cells.map(x=>x.number)).size!==balls)fail();
      let total=0;
      for(let j=0;j<balls;j++){
        const cell=row.cells[j],previous=row.cells[j-1];
        if(cell.rank!==j+1||!Number.isInteger(cell.number)||cell.number<1||cell.number>balls||!Number.isInteger(cell.frequency)||cell.frequency<0||cell.frequency>18||!Number.isInteger(cell.gap)||cell.gap<0||cell.gap>19)fail();
        if(previous&&(previous.frequency<cell.frequency||(previous.frequency===cell.frequency&&(previous.gap<cell.gap||(previous.gap===cell.gap&&previous.number>cell.number)))))fail();
        total+=cell.frequency;
        if(row.numbers.includes(cell.number)){observed[cell.rank]++;if(gaps[cell.rank]===308)gaps[cell.rank]=i;}
      }
      if(total!==18*data.main_number_count)fail();
      if(i<data.records.length-1&&(row.cutoff_no!==data.records[i+1].draw_no||row.cutoff_date!==data.records[i+1].draw_date))fail();
    }
    const stats=data.statistics;
    if(!stats||stats.mode!=='pre_draw_watermark_statistics'||stats.items.length!==balls||new Set(stats.items.map(x=>x.rank)).size!==balls||stats.total_number_occurrences!==308*data.main_number_count||JSON.stringify(stats.items)!==JSON.stringify(metadata.first_panel_308?.items))fail();
    for(let i=0;i<balls;i++){
      const item=stats.items[i],previous=stats.items[i-1];
      if(!Number.isInteger(item.rank)||item.rank<1||item.rank>balls||item.frequency!==observed[item.rank]||item.gap!==gaps[item.rank]||item.gap_at_least!==(item.gap===308)||(previous&&(previous.frequency<item.frequency||(previous.frequency===item.frequency&&previous.rank>item.rank))))fail();
    }
    return data;
  }
  function render(data){
    const statistics=`<section class="first-panel-replay-results"><h4>統計後排名｜頻次由多到少</h4><p>欄內灰色浮水印是原編號。頻：308期獎號對應此原編號的累計次數；漏：此原編號目前連續未出現期數。同頻依原編號排列。</p><div class="first-panel-replay-result-scroll"><div class="first-panel-replay-grid" style="--replay-columns:${data.ball_count}">${data.statistics.items.map(item=>`<div class="first-panel-replay-cell" data-stat-original-rank="${item.rank}"><span class="first-panel-replay-watermark">${item.rank}</span><span class="first-panel-replay-number">頻${item.frequency}</span><span>漏${item.gap_at_least?'≥':''}${item.gap}</span></div>`).join('')}</div></div></section>`;
    const rows=data.records.map(row=>`<tr data-replay-issue="${escape(row.draw_no)}"><th scope="row" class="first-panel-replay-info"><span>第${escape(row.draw_no)}期</span><time datetime="${escape(row.draw_date)}">${escape(row.draw_date)}</time><small>開獎前資料<br>${escape(row.window_start)}～${escape(row.cutoff_date)}<br>截至第${escape(row.cutoff_no)}期</small><span>當期獎號：${row.numbers.map(pad).join(' ')}</span>${row.special_numbers.length?`<small>特別號：${row.special_numbers.map(pad).join(' ')}（另列）</small>`:''}</th><td><div class="first-panel-replay-grid" style="--replay-columns:${data.ball_count}">${row.cells.map(cell=>`<div class="first-panel-replay-cell" data-original-rank="${cell.rank}" data-number="${cell.number}" aria-label="原編號${cell.rank}，${pad(cell.number)}號，頻${cell.frequency}，漏${cell.gap}"><span class="first-panel-replay-watermark">${cell.rank}</span><span class="first-panel-replay-number">${pad(cell.number)}</span><span>頻${cell.frequency}</span><span>漏${cell.gap}</span></div>`).join('')}</div></td></tr>`).join('');
    return statistics+`<div class="first-panel-replay-scroll"><table class="first-panel-replay-table" style="min-width:${190+data.ball_count*34}px"><caption>每一期自己的第一格原編號與開獎前18期頻漏；編號於對照當期獎號前固定。</caption><thead><tr><th scope="col">期別／日期</th><th scope="col">原浮水印編號1～${data.ball_count}・球號／頻／漏</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }
  return {validate,render};
});
