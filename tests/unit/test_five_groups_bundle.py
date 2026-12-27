"""Verify the two-game printout and independent updates of either game."""
from hashlib import sha256
import json
from pathlib import Path

import pytest
from pypdf import PdfReader
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen.canvas import Canvas

from scripts.build_five_groups_bundle import build_five_groups_bundle, build_four_page_bundle


REPORTS = Path(__file__).resolve().parents[2] / 'docs' / 'reports'


def test_four_page_print_order_and_independent_dates():
    path = REPORTS / 'five-groups-all.pdf'
    manifest = json.loads(path.with_suffix('.json').read_bytes())
    assert manifest['version'] == sha256(path.read_bytes()).hexdigest()[:16]
    pdf = PdfReader(path)
    assert len(pdf.pages) == len(pdf.outline) == 4
    for game, folder in enumerate(('daily539', 'lotto649')):
        directory = REPORTS / folder / 'trends'
        cutoff = json.loads((directory / 'latest.json').read_bytes())['cutoff']
        assert manifest['cutoffs'][folder] == cutoff
        for kind, file in enumerate(('five-groups.pdf', 'five-groups-horizontal.pdf')):
            index = game * 2 + kind
            original = PdfReader(directory / file)
            page = pdf.pages[index]
            assert (round(page.mediabox.width), round(page.mediabox.height)) == (842, 595)
            assert page.get_contents().get_data() == original.pages[0].get_contents().get_data()
            assert pdf.get_destination_page_number(pdf.outline[index]) == index
            assert pdf.outline[index].title == original.metadata.title.replace(cutoff, '開獎至 ' + cutoff)
            text = ''.join(page.extract_text().split())
            labels = ('1.隨機模擬', '2.官網真實資料', '3.星號對應',
                      '4.最後遺漏14名' if game else '4.最後遺漏11名', '5.每日圖形')
            positions = [text.index(label) for label in labels]
            assert positions == sorted(positions)


def test_four_page_print_rejects_a_stale_horizontal_sheet(tmp_path):
    import shutil
    reports = tmp_path / 'docs/reports'
    for game in ('daily539', 'lotto649'):
        folder = reports / game / 'trends'
        folder.mkdir(parents=True)
        for file in ('latest.json', 'five-groups.pdf', 'five-groups-horizontal.pdf'):
            shutil.copyfile(REPORTS / game / 'trends' / file, folder / file)
    path = build_four_page_bundle(tmp_path)
    manifest = path.with_suffix('.json')
    good = path.read_bytes(), manifest.read_bytes()
    stale = Canvas(str(folder / 'five-groups-horizontal.pdf'), pagesize=landscape(A4))
    stale.setTitle('大樂透｜五區橫向核對紀錄｜2000-01-01')
    stale.drawString(20, 20, 'old')
    stale.save()
    with pytest.raises(ValueError, match='Invalid five-group sheet'):
        build_four_page_bundle(tmp_path)
    assert (path.read_bytes(), manifest.read_bytes()) == good


def test_published_pair_matches_both_fourth_pages():
    pdf = REPORTS / 'five-groups.pdf'
    manifest = json.loads(pdf.with_suffix('.json').read_bytes())
    assert manifest['version'] == sha256(pdf.read_bytes()).hexdigest()[:16]
    pair = PdfReader(pdf)
    assert len(pair.pages) == 2
    for i, folder in enumerate(('daily539', 'lotto649')):
        trends = REPORTS / folder / 'trends'
        cutoff = json.loads((trends / 'latest.json').read_bytes())['cutoff']
        assert manifest['cutoffs'][folder] == cutoff
        assert cutoff in pair.outline[i].title
        original = PdfReader(trends / 'latest-with-trends.pdf').pages[3]
        assert pair.pages[i].mediabox == original.mediabox
        assert pair.pages[i].get_contents().get_data() == original.get_contents().get_data()


def test_each_draw_refreshes_one_page_and_bad_input_keeps_last_good_pair(tmp_path):
    reports = tmp_path / 'docs' / 'reports'

    def sheet(folder, name, cutoff):
        folder = reports / folder / 'trends'
        folder.mkdir(parents=True, exist_ok=True)
        pdf = Canvas(str(folder / 'five-groups.pdf'), pagesize=landscape(A4))
        pdf.setTitle(f'{name}｜五區球號對照表｜{cutoff}')
        pdf.drawString(40, 200, cutoff)
        pdf.save()
        (folder / 'latest.json').write_text(json.dumps({
            'cutoff': cutoff, 'five_groups': {'end': cutoff},
        }), encoding='utf-8')

    def rebuild():
        doc = PdfReader(build_five_groups_bundle(tmp_path))
        return [page.extract_text().strip() for page in doc.pages]

    sheet('daily539', '今彩539', '2026-12-26')
    sheet('lotto649', '大樂透', '2026-12-25')
    assert rebuild() == ['2026-12-26', '2026-12-25']
    sheet('daily539', '今彩539', '2026-12-28')
    assert rebuild() == ['2026-12-28', '2026-12-25']
    sheet('lotto649', '大樂透', '2026-12-29')
    assert rebuild() == ['2026-12-28', '2026-12-29']

    files = [reports / 'five-groups.pdf', reports / 'five-groups.json']
    good = [path.read_bytes() for path in files]
    sheet('lotto649', '今彩539', '2026-12-30')
    with pytest.raises(ValueError, match='Invalid five-group sheet'):
        rebuild()
    assert [path.read_bytes() for path in files] == good
