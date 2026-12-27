"""Verify the two-game printout and independent updates of either game."""
from hashlib import sha256
import json
from pathlib import Path

import pytest
from pypdf import PdfReader
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen.canvas import Canvas

from scripts.build_five_groups_bundle import (
    build_five_groups_bundle, build_four_page_bundle, build_ten_page_bundle,
)


REPORTS = Path(__file__).resolve().parents[2] / 'docs' / 'reports'


def test_ten_page_bundle_matches_individual_draw_reports():
    path = REPORTS / 'all-reports.pdf'
    manifest = json.loads(path.with_suffix('.json').read_bytes())
    assert manifest['version'] == sha256(path.read_bytes()).hexdigest()[:16]
    book = PdfReader(path)
    assert len(book.pages) == len(book.outline) == 10
    files = ('latest.pdf', 'trends/frequency.pdf', 'trends/counts.pdf',
             'trends/five-groups.pdf', 'trends/five-groups-horizontal.pdf')
    for game, folder in enumerate(('daily539', 'lotto649')):
        directory = REPORTS / folder
        cutoff = json.loads((directory / 'latest.json').read_bytes())['cutoff']['draw_date']
        assert manifest['cutoffs'][folder] == cutoff
        for j, filename in enumerate(files):
            i = game * 5 + j
            single = PdfReader(directory / filename)
            assert len(single.pages) == 1
            assert book.pages[i].get_contents().get_data() == single.pages[0].get_contents().get_data()
            assert book.get_destination_page_number(book.outline[i]) == i
            assert cutoff in book.outline[i].title
            assert (round(book.pages[i].mediabox.width), round(book.pages[i].mediabox.height)) == (842, 595)


def test_ten_page_refresh_is_independent_and_keeps_last_good_file(tmp_path):
    def sheets(folder, name, day, count=4):
        directory = tmp_path / 'docs/reports' / folder / 'trends'
        directory.mkdir(parents=True, exist_ok=True)
        (directory / 'latest.json').write_text(json.dumps({
            'cutoff': day, 'five_groups': {'end': day},
        }), encoding='utf-8')
        for filename, title, pages in (
            ('latest-with-trends.pdf', f'{name} 總表、頻漏、次數、五區球號對照表｜最新開獎日 {day}', count),
            ('five-groups-horizontal.pdf', f'{name}｜五區橫向核對紀錄｜{day}', 1),
        ):
            pdf = Canvas(str(directory / filename), pagesize=landscape(A4))
            pdf.setTitle(title)
            for n in range(pages):
                pdf.drawString(20, 200, f'{day} {n if pages > 1 else 4}')
                pdf.showPage()
            pdf.save()

    def refresh(first, second):
        path = build_ten_page_bundle(tmp_path)
        book = PdfReader(path)
        assert [p.extract_text().strip() for p in book.pages] == [
            f'{day} {i}' for day in (first, second) for i in range(5)]
        return path

    sheets('daily539', '今彩539', '2026-12-26')
    sheets('lotto649', '大樂透', '2026-12-25')
    refresh('2026-12-26', '2026-12-25')
    sheets('daily539', '今彩539', '2026-12-28')
    refresh('2026-12-28', '2026-12-25')
    sheets('lotto649', '大樂透', '2026-12-29')
    path = refresh('2026-12-28', '2026-12-29')
    manifest = path.with_suffix('.json')
    good = path.read_bytes(), manifest.read_bytes()
    sheets('daily539', '今彩539', '2026-12-30', count=3)
    with pytest.raises(ValueError, match='latest-with-trends.pdf'):
        build_ten_page_bundle(tmp_path)
    assert (path.read_bytes(), manifest.read_bytes()) == good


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
