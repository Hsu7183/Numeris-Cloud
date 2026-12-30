/* A4 first-panel replay: frequency descending, gap descending, then ball ascending. */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.frequencyTop8 = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';
  const WINDOW = 18;
  const TRIALS = 308;

  function orderedDraws(draws) {
    if (!Array.isArray(draws)) throw new Error('缺少開獎歷史資料。');
    const seenIssues = new Set(), seenDates = new Set();
    const rows = draws.map(row => {
      const numbers = row.numbers;
      const validDate = /^\d{4}-\d{2}-\d{2}$/.test(row.draw_date) &&
        new Date(row.draw_date + 'T00:00:00Z').toISOString().slice(0, 10) === row.draw_date;
      if (!validDate || !/^\d{9}$/.test(row.draw_no) || !Array.isArray(numbers) ||
          numbers.length !== 5 || new Set(numbers).size !== 5 ||
          numbers.some(n => !Number.isInteger(n) || n < 1 || n > 39) ||
          seenIssues.has(row.draw_no) || seenDates.has(row.draw_date)) {
        throw new Error('期別、日期或獎號驗證失敗，停止試算。');
      }
      seenIssues.add(row.draw_no); seenDates.add(row.draw_date);
      return { draw_no: row.draw_no, draw_date: row.draw_date, numbers: [...numbers].sort((a, b) => a - b) };
    }).sort((a, b) => a.draw_date.localeCompare(b.draw_date));
    for (let i = 1; i < rows.length; i++) {
      const a = rows[i - 1], b = rows[i];
      const sameYear = a.draw_date.slice(0, 4) === b.draw_date.slice(0, 4);
      if ((sameYear && Number(b.draw_no) !== Number(a.draw_no) + 1) ||
          (!sameYear && (Number(b.draw_date.slice(0, 4)) !== Number(a.draw_date.slice(0, 4)) + 1 || !b.draw_no.endsWith('000001')))) {
        throw new Error('歷史期別不連續，請先完成官方資料同步。');
      }
    }
    return rows;
  }

  function snapshot(rows, end) {
    if (end < WINDOW || end > rows.length) throw new Error('每期需要完整的前18期資料。');
    const frequency = Array(40).fill(0), gap = Array(40).fill(WINDOW + 1);
    for (let i = end - 1; i >= end - WINDOW; i--) {
      for (const n of rows[i].numbers) {
        frequency[n]++;
        if (gap[n] === WINDOW + 1) gap[n] = end - 1 - i;
      }
    }
    return Array.from({ length: 39 }, (_, i) => i + 1)
      .sort((a, b) => frequency[b] - frequency[a] || gap[b] - gap[a] || a - b)
      .map(number => ({ number, frequency: frequency[number], gap: gap[number] }));
  }

  function summarizeCombinations(records) {
    const summaries = {};
    const recent = [...records].sort((a, b) => b.draw_date.localeCompare(a.draw_date));
    for (const size of [5, 4, 3]) {
      const groups = new Map();
      for (const row of recent) {
        const numbers = [...row.numbers].sort((a, b) => a - b);
        function collect(start, chosen) {
          if (chosen.length === size) {
            const key = chosen.join('-');
            if (!groups.has(key)) groups.set(key, { size, numbers: chosen, count: 0, draws: [] });
            const group = groups.get(key);
            group.count++;
            group.draws.push({ draw_no: row.draw_no, draw_date: row.draw_date });
            return;
          }
          for (let i = start; i <= numbers.length - (size - chosen.length); i++) {
            collect(i + 1, [...chosen, numbers[i]]);
          }
        }
        collect(0, []);
      }
      summaries[size] = {
        size, distinct_count: groups.size,
        total_occurrences: [...groups.values()].reduce((sum, group) => sum + group.count, 0),
        groups: [...groups.values()],
      };
    }
    return summaries;
  }

  function summarizeNumberFrequency(records) {
    const counts = Array(40).fill(0), hits = Array.from({ length: 40 }, () => []);
    for (const row of [...records].sort((a, b) => b.draw_date.localeCompare(a.draw_date))) {
      for (const number of row.numbers) {
        counts[number]++;
        hits[number].push({ draw_no: row.draw_no, draw_date: row.draw_date });
      }
    }
    return Array.from({ length: 39 }, (_, i) => i + 1)
      .sort((a, b) => counts[b] - counts[a] || a - b)
      .map((number, i) => ({ rank: i + 1, number, count: counts[number], draws: hits[number] }));
  }

  function summarizeFixedTop8(records, numbers) {
    if (!Array.isArray(numbers) || numbers.length !== 8 || new Set(numbers).size !== 8 ||
        numbers.some(n => !Number.isInteger(n) || n < 1 || n > 39)) throw new Error('固定8碼需為01～39內的8個不同號碼。');
    const fixed = new Set(numbers), counts = [0, 0, 0, 0, 0, 0];
    const rows = [...records].sort((a, b) => b.draw_date.localeCompare(a.draw_date)).map(row => {
      const drawn = [...row.numbers].sort((a, b) => a - b), hits = drawn.filter(n => fixed.has(n));
      counts[hits.length]++;
      return { draw_no: row.draw_no, draw_date: row.draw_date, numbers: drawn, hit_numbers: hits, hit_count: hits.length };
    });
    return { fixed_numbers: [...numbers], trial_count: rows.length, exact_counts: counts, records: rows };
  }

  function analyze(draws) {
    const rows = orderedDraws(draws);
    if (rows.length < TRIALS + WINDOW) throw new Error('資料不足：308個核對期另需18期暖身資料，共326期。');
    const histogram = [0, 0, 0, 0, 0, 0], records = [];
    for (let i = rows.length - TRIALS; i < rows.length; i++) {
      const target = rows[i], cutoff = rows[i - 1], ranking = snapshot(rows, i), top = ranking.slice(0, 8);
      const picks = new Set(top.map(x => x.number));
      const hits = target.numbers.filter(n => picks.has(n));
      histogram[hits.length]++;
      records.push({
        ...target, cutoff_no: cutoff.draw_no, cutoff_date: cutoff.draw_date,
        window_start: rows[i - WINDOW].draw_date, ranking, top8: top, hit_numbers: hits,
        miss_numbers: target.numbers.filter(n => !picks.has(n)), hit_count: hits.length,
        future_data_used: false,
      });
    }
    records.reverse();
    records.forEach((row, i) => { row.latest_index = i + 1; });
    const numberFrequency = summarizeNumberFrequency(records);
    return {
      window: WINDOW, trial_count: TRIALS, histogram, records,
      start_date: records[records.length - 1].draw_date, end_date: records[0].draw_date,
      latest_draw_no: records[0].draw_no, source_count: rows.length,
      next_top8: snapshot(rows, rows.length).slice(0, 8),
      combinations: summarizeCombinations(records),
      number_frequency: numberFrequency,
      total_number_occurrences: records.reduce((sum, row) => sum + row.numbers.length, 0),
      fixed_top8_cooccurrence: summarizeFixedTop8(records, numberFrequency.slice(0, 8).map(row => row.number)),
    };
  }

  function assertSourcesAgree(history, official) {
    const known = new Map(history.map(row => [row.draw_no, row]));
    const newest = orderedDraws(history).at(-1);
    if (official.latest_draw_no !== newest.draw_no || official.latest_draw_date !== newest.draw_date) {
      throw new Error('工作台與官方200期資料截止日不同，請稍後重新整理。');
    }
    for (const row of official.draws) {
      const other = known.get(row.draw_no);
      if (!other || other.draw_date !== row.draw_date ||
          [...other.numbers].sort((a, b) => a - b).join(',') !== [...row.numbers].sort((a, b) => a - b).join(',')) {
        throw new Error('兩份官方歷史來源不一致，停止試算。');
      }
    }
  }

  function toCSV(records) {
    const quote = v => '"' + String(v).replaceAll('"', '""') + '"';
    const header = ['由近到遠', '開獎期別', '開獎日期', '資料截止期別', '資料截止日期', '18期起日', '前8碼（順位）', '開獎5碼', '前8名命中個數', '前8名命中組合', '前8名未中獎號', '完整39碼（順位）', '39碼頻次（同順位）', '39碼漏期（同順位）'];
    const balls = ns => ns.map(n => String(n).padStart(2, '0')).join(' ');
    return '\uFEFF' + [header, ...records.map(row => [
      row.latest_index, row.draw_no, row.draw_date, row.cutoff_no, row.cutoff_date,
      row.window_start, balls(row.top8.map(x => x.number)), balls(row.numbers),
      row.hit_count, balls(row.hit_numbers), balls(row.miss_numbers),
      balls(row.ranking.map(x => x.number)), row.ranking.map(x => x.frequency).join(' '), row.ranking.map(x => x.gap).join(' '),
    ])].map(row => row.map(quote).join(',')).join('\r\n');
  }

  function rankCombinations(groups) {
    const key = group => group.numbers.map(n => String(n).padStart(2, '0')).join('-');
    return [...groups].sort((a, b) => b.count - a.count ||
      b.draws[0].draw_date.localeCompare(a.draws[0].draw_date) || a.size - b.size || key(a).localeCompare(key(b)))
      .map((group, i) => ({ ...group, rank: i + 1, is_top8: i < 8 }));
  }

  function toCombinationsCSV(groups) {
    const ranked = groups.every(group => Number.isInteger(group.rank)) ? groups : rankCombinations(groups);
    const balls = ns => ns.map(n => String(n).padStart(2, '0')).join(' ');
    const quote = v => '"' + String(v).replaceAll('"', '""') + '"';
    const header = ['組合統計順位', '組合碼數', '組合號碼', '出現次數', '命中期別（由近到遠）', '開獎日期（由近到遠）', '組合榜前8名'];
    return '\uFEFF' + [header, ...ranked.map(group => [
      group.rank, group.size, balls(group.numbers), group.count,
      group.draws.map(row => row.draw_no).join(' / '),
      group.draws.map(row => row.draw_date).join(' / '),
      group.rank <= 8 ? '是' : '',
    ])].map(row => row.map(quote).join(',')).join('\r\n');
  }
  function toNumberFrequencyCSV(ranking) {
    const quote = v => '"' + String(v).replaceAll('"', '""') + '"';
    const header = ['名次', '號碼', '出現次數', '命中期別（由近到遠）', '開獎日期（由近到遠）'];
    return '\uFEFF' + [header, ...ranking.map(row => [row.rank, String(row.number).padStart(2, '0'), row.count,
      row.draws.map(draw => draw.draw_no).join(' / '), row.draws.map(draw => draw.draw_date).join(' / '),
    ])].map(row => row.map(quote).join(',')).join('\r\n');
  }
  function assertOptimizedSources(optimized, records) {
    const fail = () => { throw new Error('三組8碼的完整搜尋資料與目前308期不一致，請完成資料同步後重整。'); };
    if (!optimized || optimized.source_draw_count !== 308 || !optimized.search?.complete ||
        optimized.search.checked_candidates !== 61523748 || optimized.source_draws?.length !== records.length) fail();
    const sameDraw = (a,b) => a.draw_no === b.draw_no && a.draw_date === b.draw_date && a.numbers.join(',') === b.numbers.join(',');
    if (!records.every((row,i) => sameDraw(row,optimized.source_draws[i]))) fail();
    if (optimized.sets?.length !== 3 || new Set(optimized.sets.map(group=>group.target)).size !== 3) fail();
    for (const group of optimized.sets) {
      if (![3,4,5].includes(group.target) || group.numbers.length !== 8 || new Set(group.numbers).size !== 8 ||
          group.numbers.some(n=>!Number.isInteger(n)||n<1||n>39) || group.optimal_tie_count < 1) fail();
      const expected = summarizeFixedTop8(records,group.numbers), selected = expected.records.filter(row=>row.hit_count===group.target);
      if (group.match_count !== selected.length || group.records.length !== selected.length ||
          group.exact_counts.join(',') !== expected.exact_counts.join(',') ||
          !selected.every((row,i)=>sameDraw(row,group.records[i]) && row.hit_numbers.join(',')===group.records[i].hit_numbers.join(','))) fail();
    }
  }

  function summarizeOptimizedMatches(optimized, records) {
    return optimized.sets.flatMap(group => summarizeFixedTop8(records, group.numbers).records
      .filter(row => row.hit_count >= 3)
      .map(row => ({ ...row, target: group.target, group_numbers: [...group.numbers] })))
      .sort((a,b) => b.draw_date.localeCompare(a.draw_date) || b.draw_no.localeCompare(a.draw_no) || b.target-a.target);
  }

  function toOptimizedMatchesCSV(records) {
    const quote = value => '"' + String(value).replaceAll('"','""') + '"';
    const balls = numbers => numbers.map(n=>String(n).padStart(2,'0')).join(' ');
    return '\uFEFF' + [['組別','本組8碼','剛好命中碼數','命中期別','開獎日期','當期完整開獎5碼','本組命中號碼'],
      ...records.map(row => [`${row.target}碼最多組`,balls(row.group_numbers),row.hit_count,row.draw_no,
        row.draw_date,balls(row.numbers),balls(row.hit_numbers)])]
      .map(row=>row.map(quote).join(',')).join('\r\n');
  }

  function toOptimizedComparisonCSV(optimized) {
    const quote = value => '"' + String(value).replaceAll('"','""') + '"';
    const rows = [...optimized.sets].sort((a,b)=>b.target-a.target).map(group=>[
      `${group.target}碼最多組`, group.numbers.map(n=>String(n).padStart(2,'0')).join(' '),
      group.exact_counts[5], group.exact_counts[4], group.exact_counts[3], optimized.source_draw_count,
      optimized.start_date, optimized.end_date,
    ]);
    return '\uFEFF' + [['組別','8個號碼','剛好中5碼期數','剛好中4碼期數','剛好中3碼期數','統計期數','起日','迄日'],...rows]
      .map(row=>row.map(quote).join(',')).join('\r\n');
  }

  function toOptimizedEightCSV(optimized) {
    const quote = v => '"' + String(v).replaceAll('"','""') + '"';
    const balls = ns => ns.map(n=>String(n).padStart(2,'0')).join(' ');
    const rows = [...optimized.sets].sort((a,b)=>b.target-a.target).flatMap(group=>group.records.map(row=>[
      group.target, balls(group.numbers), group.match_count, row.draw_no, row.draw_date, balls(row.hit_numbers), balls(row.numbers),
    ]));
    return '\uFEFF' + [['同一期剛好開出碼數','最多同開的8碼','最高期數','命中期別','開獎日期','本組命中號碼','當期完整5碼'],...rows]
      .map(row=>row.map(quote).join(',')).join('\r\n');
  }

  function toFixedTop8CSV(summary, records = summary.records) {
    const quote = v => '"' + String(v).replaceAll('"', '""') + '"';
    const balls = ns => ns.map(n => String(n).padStart(2, '0')).join(' ');
    const header = ['固定8碼（次數排名順序）', '同一期剛好開出碼數', '開獎期別', '開獎日期', '這8碼中開出的號碼', '當期完整開獎5碼'];
    return '\uFEFF' + [header, ...records.map(row => [balls(summary.fixed_numbers), row.hit_count, row.draw_no,
      row.draw_date, balls(row.hit_numbers), balls(row.numbers),
    ])].map(row => row.map(quote).join(',')).join('\r\n');
  }
  return { WINDOW, TRIALS, orderedDraws, snapshot, summarizeCombinations, summarizeNumberFrequency, summarizeFixedTop8, summarizeOptimizedMatches, analyze, assertSourcesAgree, assertOptimizedSources, toCSV, rankCombinations, toCombinationsCSV, toNumberFrequencyCSV, toFixedTop8CSV, toOptimizedEightCSV, toOptimizedComparisonCSV, toOptimizedMatchesCSV };
});
