"""Check A4's five zone IDs against the selections consumed by the replay page."""
import json
from pathlib import Path

import pytest
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]


def zone_marks(page):
    active, marks = None, []
    size, gray = None, None
    for args, op in page.get_contents().operations:
        if op == b'BDC' and '/NumerisZone' in args[1]:
            active = args[1]
        elif op == b'EMC':
            active = None
        elif op == b'Tf':
            size = float(args[1])
        elif op == b'g':
            gray = float(args[0])
        elif active is not None and op == b'Tj':
            marks.append((int(active['/NumerisZone']), int(active['/NumerisIndex']),
                          int(active['/NumerisBall']), str(args[0]), size, gray))
    return marks


@pytest.mark.parametrize('folder,page_index', [('daily539', 0), ('lotto649', 5)])
def test_total_sheet_indexes_match_all_five_selections_and_bundled_copies(folder, page_index):
    directory = ROOT / 'docs/reports' / folder
    metadata = json.loads((directory / 'latest.json').read_bytes())
    groups = [metadata['top_summary_numbers']['sim'], metadata['top_summary_numbers']['real'],
              [r['number'] for r in metadata['stars']],
              [r['number'] for r in metadata['longest_omission']['items']],
              metadata['figure_nine']['sorted_numbers']]
    expected = [(zone, i, n, str(i), 6.24, .72)
                for zone, numbers in enumerate(groups, 1) for i, n in enumerate(numbers, 1)]
    for file, index in ((directory / 'latest.pdf', 0),
                        (directory / 'trends/latest-with-trends.pdf', 0),
                        (ROOT / 'docs/reports/all-reports.pdf', page_index)):
        actual = zone_marks(PdfReader(file).pages[index])
        assert actual == expected
