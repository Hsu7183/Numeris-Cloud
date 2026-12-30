const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const root=path.resolve(__dirname,'..'),read=p=>JSON.parse(fs.readFileSync(path.join(root,p),'utf8'));
const core=require('../docs/lotto649/649-best-eight-core.js');
const optimized=read('docs/data/649-best-eight.json'),history=read('docs/data/649-history.json'),official=read('docs/data/lotto649.json');
const result=core.analyze(optimized,history,official),source=[...history.draws].sort((a,b)=>b.draw_date.localeCompare(a.draw_date)).slice(0,308);
assert.equal(result.search.checked_candidates,450978066);
let expectedTotal=0,specialWitnesses=0;
for(const group of result.sets){
  const counts=Array(7).fill(0);
  for(const draw of source){
    const hits=draw.numbers.filter(n=>group.numbers.includes(n));counts[hits.length]++;
    const actual=result.comparison_matches.filter(r=>r.target===group.target&&r.draw_no===draw.draw_no);
    if([3,4,5].includes(hits.length)){
      expectedTotal++;assert.equal(actual.length,1);assert.deepEqual(actual[0].hit_numbers,hits);assert.equal(actual[0].hit_count,hits.length);
      assert.deepEqual(actual[0].numbers,draw.numbers);assert.deepEqual(actual[0].special_numbers,draw.special_numbers);
    }else assert.equal(actual.length,0);
    if(hits.length===2&&group.numbers.includes(draw.special_numbers[0])){specialWitnesses++;assert.equal(actual.length,0);}
  }
  assert.deepEqual(group.exact_counts,counts);
  for(const hit of [5,4,3]){
    const selected=result.comparison_matches.filter(r=>r.target===group.target&&r.hit_count===hit);
    assert.equal(selected.length,counts[hit]);assert(selected.every((r,i)=>!i||selected[i-1].draw_date>=r.draw_date));
  }
}
assert(specialWitnesses>0,'Production cases must exercise special-ball exclusion.');
assert.equal(result.comparison_matches.length,expectedTotal);
assert.equal(core.toComparisonCSV(result).split('\r\n').length,4);
assert.equal(core.toMatchesCSV(result).split('\r\n').length,expectedTotal+1);
const wrongCount=structuredClone(optimized);wrongCount.sets[0].exact_counts[3]++;assert.throws(()=>core.analyze(wrongCount,history,official),/不一致/);
const wrongSpecial=structuredClone(optimized);wrongSpecial.special_included=true;assert.throws(()=>core.analyze(wrongSpecial,history,official),/不一致/);
const stale=structuredClone(optimized);stale.latest_draw_no='000000000';assert.throws(()=>core.analyze(stale,history,official),/不一致/);
console.log(JSON.stringify({game:'649',source_draws:308,range:[result.start_date,result.end_date],checked:result.search.checked_candidates,groups:result.sets.map(g=>({target:g.target,numbers:g.numbers,counts:[5,4,3].map(h=>g.exact_counts[h])})),verified_matches:expectedTotal,special_exclusion_witnesses:specialWitnesses}));
