"""Calendar-based selection rules for the daily report."""
from datetime import date, timedelta
from collections import Counter
from math import comb, sqrt


def previous_day_draw(draws, report_date):
    """Use the prior calendar day, including explicit missing/no-draw states."""
    day = date.fromisoformat(report_date) - timedelta(days=1)
    matches = [row for row in draws if row['draw_date'] == day.isoformat()]
    if len(matches) > 1:
        raise ValueError('Conflicting draws for the previous calendar day')
    draw = None
    if matches:
        row = matches[0]
        numbers = row['numbers']
        if (not row.get('draw_no') or len(numbers) != 5 or len(set(numbers)) != 5
                or any(type(n) is not int or not 1 <= n <= 39 for n in numbers)):
            raise ValueError('Invalid previous-day Daily 539 result')
        draw = {key: row[key] for key in ('draw_date', 'draw_no', 'numbers')}
    return {'mode': 'previous_calendar_day', 'report_date': report_date,
            'source_date': day.isoformat(),
            'status': 'available' if draw else 'no_draw' if day.weekday() == 6 else 'pending',
            'draw': draw}


def draw_frequencies(draws, ball_count=39):
    """Build frequency counts and appearance positions from the exported draws."""
    frequencies = {n: {'number': n, 'count': 0, 'appearances': []}
                   for n in range(1, ball_count + 1)}
    for index, draw in enumerate(draws, 1):
        for number in draw['numbers']:
            item = frequencies[number]
            item['count'] += 1
            item['appearances'].append({'draw_index': index, 'draw_no': draw['draw_no']})
    return sorted(frequencies.values(), key=lambda item: (-item['count'], item['number']))


def number_gaps(draws, cutoff_date, ball_count=39):
    """Latest draw has gap zero; count draws, rather than calendar days."""
    history = sorted((r for r in draws if r['draw_date'] <= cutoff_date),
                     key=lambda r: r['draw_date'], reverse=True)
    if not history or history[0]['draw_date'] != cutoff_date:
        raise ValueError('Omission history must reach the report cutoff')
    gaps = {}
    for gap, row in enumerate(history):
        for number in row['numbers']:
            gaps.setdefault(number, gap)
    if len(history) < 10:
        raise ValueError('At least ten draws are required for omission groups')
    for number in range(1, ball_count + 1):
        gaps.setdefault(number, len(history))
    return gaps


def omission_groups(draws, cutoff_date, ball_count=39):
    gaps = number_gaps(draws, cutoff_date, ball_count)
    return [{'gap': gap, 'numbers': sorted(n for n, value in gaps.items() if value == gap)}
            for gap in (3, 1, 8, 9)]


def longest_omission(draws, cutoff_date, count=11, ball_count=39):
    """Tail of the omission ranking: the numbers missing for the most draws."""
    gaps = number_gaps(draws, cutoff_date, ball_count)
    ranked = sorted(gaps.items(), key=lambda item: (-item[1], item[0]))[:count]
    return [{'number': number, 'gap': gap} for number, gap in ranked]


def cooccurrence_extremes(draws, ball_count=39, top=3):
    """Pair co-occurrence extremes over the full history.

    Mirrors the sliding-window workbench matrix: expected rate is the
    hypergeometric chance that two specific balls share one draw, and pairs
    are ranked by the z-score of the observed count.  Ties keep ascending
    ball order, matching the browser's stable sort.
    """
    history = [sorted(row['numbers']) for row in draws if row.get('numbers')]
    if len(history) < 5:
        raise ValueError('At least five draws are required for co-occurrence')
    size = len(history[0])
    probability = comb(ball_count - 2, size - 2) / comb(ball_count, size)
    counts = Counter()
    for numbers in history:
        for i in range(len(numbers)):
            for j in range(i + 1, len(numbers)):
                counts[(numbers[i], numbers[j])] += 1
    expected = len(history) * probability
    deviation = sqrt(expected * (1 - probability))
    ranked = sorted(
        (((counts.get((a, b), 0) - expected) / deviation, a, b, counts.get((a, b), 0))
         for a in range(1, ball_count + 1) for b in range(a + 1, ball_count + 1)),
        key=lambda item: (-item[0], item[1], item[2]))
    high = [item for item in ranked[:top] if item[0] > 0]
    low = [item for item in ranked[-top:] if item[0] < 0][::-1]

    def shape(items):
        return [{'numbers': [a, b], 'count': count, 'z': z} for z, a, b, count in items]

    return {'draw_count': len(history), 'probability': probability, 'expected': expected,
            'high': shape(high), 'low': shape(low)}


def whole_report_counts(data, groups, figure, summaries, brief, california, omissions=(),
                        longest_omission=(), co_pairs=(), ball_count=39):
    """Count displayed ball entries, excluding grid labels and this ranking itself."""
    counts = Counter({n: 0 for n in range(1, ball_count + 1)})
    counts.update(ball['number'] for ball in data['lastWindowSnapshot'])
    for source in ('sim', 'real'):
        numbers = [n for group in data[source] for n in group['numbers']]
        counts.update(numbers)
        counts.update(set(numbers))
    counts.update(n for n, _ in star_pairs(data['ranking']))
    for _ in range(2):
        counts.update(row['number'] for row in data['ranking'])
    counts.update(n for group in groups for n in group['numbers'])
    counts.update({n for group in groups for n in group['numbers']})
    counts.update(figure['sorted_numbers'])
    counts.update(figure['numbers'])
    counts.update(n for summary in summaries for group in summary['groups'] for n in group['numbers'])
    counts.update(n for group in brief['groups'] for n in group['numbers'])
    counts.update(n for group in omissions for n in group['numbers'])
    counts.update(item['number'] for item in longest_omission)
    co_pairs = list(co_pairs)
    counts.update(n for pair in co_pairs for n in pair['numbers'])
    counts.update({n for pair in co_pairs for n in pair['numbers']})
    if california['draw']:
        counts.update(california['draw']['numbers'])
    return [{'number': n, 'count': count}
            for n, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))]


# Regular previews only. Historical reports use actual draws, including extra draws.
# https://www.taiwanlottery.com/customer_service/faq/
DRAW_WEEKDAYS = {'TW_DAILY539': range(6), 'TW_LOTTO649': (1, 4)}


def choose_target_date(report_date, cutoff_date, previous_target=None, *, game_code='TW_DAILY539'):
    """Keep a pending preview and advance to this game's next regular draw day."""
    weekdays = DRAW_WEEKDAYS[game_code]
    candidates = [date.fromisoformat(report_date),
                  date.fromisoformat(cutoff_date) + timedelta(days=1)]
    if previous_target:
        candidates.append(date.fromisoformat(previous_target))
    target = max(candidates)
    while target.weekday() not in weekdays:
        target += timedelta(days=1)
    return target


def remaining_groups(draws, target_date, cutoff_date, *, offsets=(5, 2, 11, 12), sunday_forward=False):
    """Select source dates; defaults retain the archived report convention."""
    target = date.fromisoformat(target_date)
    cutoff = date.fromisoformat(cutoff_date)
    if cutoff >= target:
        raise ValueError('Report cutoff must precede the target date')
    available = [r for r in draws if date.fromisoformat(r['draw_date']) <= cutoff]
    by_date = {r['draw_date']: r for r in available}
    groups = []
    for offset in offsets:
        source = target - timedelta(days=offset)
        # User-selected source for the 2026-11-26 report's third group.
        if target_date == '2026-11-26' and offset == 11:
            source = date(2026, 11, 16)
        if source.weekday() == 6:
            source += timedelta(days=1 if sunday_forward else -1)
        source_date = source.isoformat()
        # Only fall back within published history; pending dates remain pending.
        if source <= cutoff and source_date not in by_date:
            earlier = [day for day in by_date if day < source_date]
            if earlier:
                source_date = max(earlier)
        row = by_date.get(source_date)
        later = {n for r in available if r['draw_date'] > source_date for n in r['numbers']}
        groups.append({'source_date': source_date, 'offset': offset,
                       'numbers': [n for n in row['numbers'] if n not in later] if row else [],
                       'available': row is not None})
    return groups


def star_pairs(ranking):
    columns = (4, 5, 7, 11, 17, 19, 24, 26, 28, 35)
    return sorted((ranking[col - 1]['number'], star) for star, col in enumerate(columns, 1))


def figure_nine(ranking):
    """Read score-anchored four-row columns from the left, ignoring decimals."""
    groups = []
    for row in ranking:
        score = int(row['score'])
        if not groups or groups[-1]['score'] != score:
            groups.append({'score': score, 'numbers': []})
        groups[-1]['numbers'].append(row['number'])
    if not groups:
        raise ValueError('Ranking is empty')
    first_height = min(4, len(groups[0]['numbers']))
    following_height = max(2, 5 - first_height)
    columns = []
    selected = []
    for group_index, group in enumerate(groups):
        for start in range(0, len(group['numbers']), 4):
            height = first_height if group_index == 0 and start == 0 else following_height
            numbers = group['numbers'][start:start + min(height, 9 - len(selected))]
            if numbers:
                columns.append({'score': group['score'], 'numbers': numbers})
                selected.extend(numbers)
            if len(selected) == 9:
                return {'columns': columns, 'shape': [len(c['numbers']) for c in columns],
                        'numbers': selected, 'sorted_numbers': sorted(selected)}
    raise ValueError('Ranking does not provide nine figure numbers')
