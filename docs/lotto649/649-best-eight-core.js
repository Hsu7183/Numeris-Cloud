(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.lotto649Eight=api;})(typeof globalThis!=='undefined'?globalThis:this,function(){
  'use strict';
  const CANDIDATES=450978066;
  const pad=n=>String(n).padStart(2,'0');
  function normalize(row){
    const numbers=[...(row.numbers||[])].sort((a,b)=>a-b),special=[...(row.special_numbers||[])];
    if(!/^\d{8,9}$/.test(row.draw_no)||!/^\d{4}-\d{2}-\d{2}$/.test(row.draw_date)||
      new Date(row.draw_date+'T00:00:00Z').toISOString().slice(0,10)!==row.draw_date||
      numbers.length!==6||special.length!==1||new Set([...numbers,...special]).size!==7||
      [...numbers,...special].some(n=>!Number.isInteger(n)||n<1||n>49))throw new Error('大樂透期別、日期或主號／特別號驗證失敗。');
    return {draw_no:row.draw_no,draw_date:row.draw_date,numbers,special_numbers:special};
  }
  const sameDraw=(a,b)=>a.draw_no===b.draw_no&&a.draw_date===b.draw_date&&a.numbers.join(',')===b.numbers.join(',')&&a.special_numbers.join(',')===b.special_numbers.join(',');
  function analyze(optimized,history,official){
    const fail=()=>{throw new Error('大樂透三組8碼與最新308期不一致，請完成同步後重整。');};
    if(!Array.isArray(history?.draws)||history.draws.length<308)fail();
    const source=history.draws.map(normalize).sort((a,b)=>b.draw_date.localeCompare(a.draw_date)).slice(0,308);
    if(new Set(source.map(r=>r.draw_no)).size!==308||new Set(source.map(r=>r.draw_date)).size!==308)fail();
    if(!official||official.latest_draw_no!==source[0].draw_no||official.latest_draw_date!==source[0].draw_date||official.draws?.length!==200)fail();
    const known=new Map(source.map(r=>[r.draw_no,r]));
    if(!official.draws.every(raw=>{const row=normalize(raw);return known.has(row.draw_no)&&sameDraw(row,known.get(row.draw_no));}))fail();
    if(!optimized||optimized.source_draw_count!==308||optimized.main_number_count!==6||optimized.special_included!==false||
      optimized.search?.complete!==true||optimized.search.checked_candidates!==CANDIDATES||optimized.search.number_count!==49||optimized.search.selection_size!==8||
      optimized.start_date!==source.at(-1).draw_date||optimized.end_date!==source[0].draw_date||optimized.latest_draw_no!==source[0].draw_no||
      optimized.source_draws?.length!==308||!optimized.source_draws.every((r,i)=>sameDraw(normalize(r),source[i])))fail();
    if(optimized.sets?.length!==3||new Set(optimized.sets.map(g=>g.target)).size!==3)fail();
    const matches=[];
    for(const group of optimized.sets){
      if(![4,5,6].includes(group.target)||group.numbers?.length!==8||new Set(group.numbers).size!==8||group.numbers.some((n,i)=>!Number.isInteger(n)||n<1||n>49||(i>0&&n<=group.numbers[i-1]))||group.optimal_tie_count<1)fail();
      const members=new Set(group.numbers),counts=Array(7).fill(0),records=[];
      for(const draw of source){
        const hits=draw.numbers.filter(n=>members.has(n)),row={...draw,hit_numbers:hits,hit_count:hits.length};
        counts[hits.length]++;
        if(hits.length===group.target)records.push(row);
        if([4,5,6].includes(hits.length))matches.push({...row,target:group.target,group_numbers:[...group.numbers]});
      }
      if(group.exact_counts?.join(',')!==counts.join(',')||group.match_count!==records.length||group.records?.length!==records.length||
        !records.every((r,i)=>sameDraw(r,group.records[i])&&r.hit_count===group.records[i].hit_count&&r.hit_numbers.join(',')===group.records[i].hit_numbers.join(',')))fail();
    }
    matches.sort((a,b)=>b.target-a.target||b.hit_count-a.hit_count||b.draw_date.localeCompare(a.draw_date));
    return {...optimized,comparison_matches:matches};
  }
  const csv=rows=>'\uFEFF'+rows.map(row=>row.map(v=>'"'+String(v).replaceAll('"','""')+'"').join(',')).join('\r\n');
  const balls=ns=>ns.map(pad).join(' ');
  function toComparisonCSV(result){return csv([['組別','8個號碼','中6碼期數','中5碼期數','中4碼期數','統計期數','起日','迄日'],...[...result.sets].sort((a,b)=>b.target-a.target).map(g=>[`${g.target}碼最多組`,balls(g.numbers),g.exact_counts[6],g.exact_counts[5],g.exact_counts[4],308,result.start_date,result.end_date])]);}
  function toMatchesCSV(result){return csv([['組別','本組8碼','剛好命中主號數','命中期別','開獎日期','完整6主號','特別號','命中主號'],...result.comparison_matches.map(r=>[`${r.target}碼最多組`,balls(r.group_numbers),r.hit_count,r.draw_no,r.draw_date,balls(r.numbers),balls(r.special_numbers),balls(r.hit_numbers)])]);}
  return {CANDIDATES,analyze,toComparisonCSV,toMatchesCSV};
});
