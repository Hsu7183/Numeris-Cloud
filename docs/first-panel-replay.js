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
      const balls=game==='daily539'?39:49;
      if(metadata.a4_308){
        api.validateCurrent(payload,metadata,balls);
        section.querySelector('[data-replay-body]').innerHTML=api.renderCurrent(metadata.a4_308);
        status.textContent=metadata.a4_308.statistics.mode==='pre_draw_watermark_statistics'
          ? `${metadata.a4_308.start_date}～${metadata.a4_308.end_date}，完整308期。逐期固定開獎前18期快照的原浮水印編號，累計當期獎號所在編號的次數；保留原編號，由多到少排列。`
          : `${metadata.a4_308.start_date}～${metadata.a4_308.end_date}，完整308期。直接計算開獎主號的頻次、漏期與順位；下列次數保留6上編號，由多到少排列。`;
      }else{
        api.validate(payload,metadata,balls);
        section.querySelector('[data-replay-body]').innerHTML=api.render(payload);
        status.textContent=`${payload.start_date}～${payload.end_date}，完整${payload.draw_count}期。浮水印編號固定，每期球號與頻漏會變動；依每期獎號所在的原編號累計次數，統計後由多到少排成一列。`;
      }
    }catch(error){status.textContent=error.message||'逐期第一格核對失敗。';status.setAttribute('role','alert');}})();
  }
})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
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
  function validateCurrent(data,metadata,balls){
    validate(data,metadata,balls);
    const p=metadata.a4_308,fail=()=>{throw Error('第6、7區308期統計或第8區原相鄰排名不一致。');};
    if(!p||p.mode!=='latest_308_actual_draws'||p.window!==308||p.ranking_mode!=='original_adjacent_score'||p.draw_count!==308||p.ball_count!==balls||p.main_number_count!==data.main_number_count||p.special_number_included!==false||p.latest_draw_no!==data.latest_draw_no||p.start_date!==data.start_date||p.end_date!==data.end_date||p.total_number_occurrences!==308*data.main_number_count)fail();
    const counts=Array(balls+1).fill(0),gaps=Array(balls+1).fill(308);
    data.records.forEach((row,i)=>row.numbers.forEach(n=>{counts[n]++;if(gaps[n]===308)gaps[n]=i;}));
    const numbers=Array.from({length:balls},(_,i)=>i+1);
    const frequency=numbers.slice().sort((a,b)=>counts[b]-counts[a]||gaps[b]-gaps[a]||a-b).map((n,i)=>({rank:i+1,number:n,frequency:counts[n],gap:gaps[n]}));
    const ordered=numbers.slice().sort((a,b)=>counts[b]-counts[a]||a-b).map((n,i)=>({rank:i+1,number:n,count:counts[n],gap:gaps[n]}));
    const original=metadata.ranking.map((r,i)=>({rank:i+1,number:r.number,score:r.score}));
    const lower=p.statistics?.mode==='pre_draw_watermark_statistics'
      ? data.statistics.items.map(item=>({...item,number:frequency[item.rank-1].number})) : frequency;
    if(JSON.stringify(p.frequency)!==JSON.stringify(frequency)||JSON.stringify(p.ranking)!==JSON.stringify(original)||JSON.stringify(p.counts)!==JSON.stringify(ordered)||JSON.stringify(p.statistics?.items)!==JSON.stringify(lower)||JSON.stringify(metadata.whole_report_number_counts)!==JSON.stringify(ordered))fail();
    return p;
  }
  function render(data,current=false){
    const items=data.statistics.items;
    return `<div class="first-panel-count-scroll"><div class="first-panel-count-row" style="--replay-columns:${items.length}" role="list" aria-label="${current?'6下最新308期主號開出次數，保留6上編號':'308期各固定原編號的次數'}，由多到少排列">${items.map(item=>`<div class="first-panel-count-cell" data-stat-original-rank="${escape(item.rank)}" role="listitem" aria-label="${current?'6上編號':'原編號'}${escape(item.rank)}，${escape(item.frequency)}次"><span class="first-panel-count-watermark" aria-hidden="true">${escape(item.rank)}</span><span class="first-panel-count-value">${escape(item.frequency)}</span></div>`).join('')}</div></div>`;
  }
  const renderCurrent=data=>render({statistics:data.statistics},data.statistics.mode!=='pre_draw_watermark_statistics');
  return {validate,render,validateCurrent,renderCurrent};
});
