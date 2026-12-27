"""Build only the 今彩539 five-panel sheet: python -m scripts.build_539_five_groups."""
import json

from scripts.report_five_groups import ROOT, draw_sheet, five_group_stats, load_periods


def main():
    trend = json.loads((ROOT / 'docs/reports/daily539/trends/latest.json').read_bytes())
    periods, writing = load_periods(ROOT, trend)
    metadata = json.loads((ROOT / 'docs/reports/daily539/latest.json').read_bytes())
    directory = ROOT / 'outputs' / 'daily539'
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"今彩539_五區球號對照表_{periods[-1]['day']}.pdf"
    draw_sheet(path, periods, writing, stats=five_group_stats(periods, metadata),
               scores=trend['scores_by_draw_date'],
               bands=trend['score_colors'])
    print(path)


if __name__ == '__main__':
    main()
