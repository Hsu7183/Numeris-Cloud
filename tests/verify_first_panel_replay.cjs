const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const root=path.resolve(__dirname,'..');
const read=file=>JSON.parse(fs.readFileSync(path.join(root,file),'utf8').replace(/^\uFEFF/,''));
const view=require(path.join(root,'docs/first-panel-replay.js'));
for(const [game,source,balls,picks] of [['daily539','539-workbench.json',39,5],['lotto649','649-history.json',49,6]]){
  const data=read(`docs/reports/${game}/first-panel-replay.json`),meta=read(`docs/reports/${game}/latest.json`);
  view.validate(data,meta,balls);
  const history=read(`docs/data/${source}`).draws.slice().sort((a,b)=>a.draw_date.localeCompare(b.draw_date));
  for(let i=0;i<308;i++){
    const end=history.length-1-i,before=history.slice(end-18,end),row=data.records[i];
    assert.equal(row.draw_no,history[end].draw_no);assert.equal(row.cutoff_no,before[17].draw_no);
    const expected=Array.from({length:balls},(_,i)=>i+1).map(number=>{
      const frequency=before.filter(r=>r.numbers.includes(number)).length;
      const index=before.slice().reverse().findIndex(r=>r.numbers.includes(number));
      return {number,frequency,gap:index<0?19:index};
    }).sort((a,b)=>b.frequency-a.frequency||b.gap-a.gap||a.number-b.number).map((cell,i)=>({rank:i+1,...cell}));
    assert.deepEqual(row.cells,expected);
  }
  if(game==='daily539'){
    const core=require(path.join(root,'docs/539-frequency-top8-core.js'));
    const original=core.analyze(history).records;
    for(let i=0;i<308;i++)assert.deepEqual(data.records[i].cells.map(({number,frequency,gap})=>({number,frequency,gap})),original[i].ranking);
  }
  const html=view.render(data);
  assert.equal((html.match(/class="first-panel-count-row"/g)||[]).length,1);
  assert.equal((html.match(/class="first-panel-count-value"/g)||[]).length,balls);
  assert(!html.includes('data-replay-issue='));
  assert(!html.includes('<table'));
  assert(!html.includes('漏'));
  const ranked=[...html.matchAll(/data-stat-original-rank="(\d+)"/g)].map(x=>Number(x[1]));
  assert.deepEqual(ranked,data.statistics.items.map(x=>x.rank));
  assert.deepEqual([...html.matchAll(/class="first-panel-count-value">(\d+)<\/span>/g)].map(x=>Number(x[1])),data.statistics.items.map(x=>x.frequency));
  assert.equal(data.statistics.items.reduce((sum,x)=>sum+x.frequency,0),308*picks);
  assert(!html.includes('✓'));assert(!/class="[^"]*\bhit\b/.test(html));assert(!html.includes('data-hits='));
  if(meta.a4_308){
    view.validateCurrent(data,meta,balls);
    const current=view.renderCurrent(meta.a4_308);
    assert.equal((current.match(/class="first-panel-count-row"/g)||[]).length,1);
    assert.deepEqual([...current.matchAll(/class="first-panel-count-value">(\d+)<\/span>/g)].map(x=>Number(x[1])),meta.a4_308.statistics.items.map(x=>x.frequency));
    assert.deepEqual([...current.matchAll(/data-stat-original-rank="(\d+)"/g)].map(x=>Number(x[1])),meta.a4_308.statistics.items.map(x=>x.rank));
    if(game==='daily539'){
      assert.equal(meta.a4_308.statistics.mode,'pre_draw_watermark_statistics');
      assert.deepEqual(meta.a4_308.statistics.items.map(({rank,frequency})=>({rank,frequency})),data.statistics.items.map(({rank,frequency})=>({rank,frequency})));
    }
    assert.equal(meta.a4_308.ranking_mode,'original_adjacent_score');
    const bad=structuredClone(meta);bad.a4_308.frequency[0].frequency++;
    assert.throws(()=>view.validateCurrent(data,bad,balls));
    const wrongWindow=structuredClone(meta);wrongWindow.a4_308.ranking_mode='frequency';
    assert.throws(()=>view.validateCurrent(data,wrongWindow,balls));
  }
  const damaged=structuredClone(data);damaged.records[0].cells[0].rank=balls;
  assert.throws(()=>view.validate(damaged,meta,balls));
  const wrongOrder=structuredClone(data);wrongOrder.statistics.items.reverse();
  assert.throws(()=>view.validate(wrongOrder,meta,balls));
  console.log(`PASS ${game}: verified ${308*balls} pre-draw cells; displayed one descending count row with ${balls} original watermarks, no extra table or gap row.`);
}
