"""Build only the 今彩539 five-panel sheet: python -m scripts.build_539_five_groups."""
from scripts.report_five_groups import ROOT, draw_sheet, load_periods


def main():
    periods, writing = load_periods(ROOT)
    directory = ROOT / 'outputs' / 'daily539'
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"今彩539_五區球號對照表_{periods[-1]['day']}.pdf"
    draw_sheet(path, periods, writing)
    print(path)


if __name__ == '__main__':
    main()
