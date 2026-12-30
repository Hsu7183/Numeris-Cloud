"""Check the ten-page printout against both draws and optionally the published copies."""
import argparse
import json
import subprocess
import time
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen

from pypdf import PdfReader

from scripts.build_five_groups_bundle import DAILY_TITLES, HORIZONTAL, SHEETS

ROOT = Path(__file__).resolve().parents[1]
SITE = 'https://hsu7183.github.io/Numeris-Cloud/'
FILES = ('latest.pdf', 'trends/frequency.pdf', 'trends/counts.pdf',
         'trends/five-groups.pdf', 'trends/five-groups-horizontal.pdf')
TITLES = (*DAILY_TITLES, HORIZONTAL[1])


def check_light_text(page, label):
    # ReportLab also declares unused default fonts. Check only text actually drawn.
    fonts = page['/Resources']['/Font']
    used = set()
    current = None
    for args, op in page.get_contents().operations:
        if op == b'Tf':
            current = args[0]
        elif op in (b'Tj', b'TJ', b"'", b'"'):
            used.add(current)
    if not used or None in used:
        raise ValueError(f'{label} 無法辨識文字')
    for key in used:
        font = fonts[key]
        if (str(font['/BaseFont']).split('+')[-1] != 'NotoSansTC-Light'
                or '/FontFile2' not in font['/FontDescriptor']):
            raise ValueError(f'{label} 未嵌入細字字型')


def verify_local(root=ROOT):
    docs = root / 'docs'
    reports = docs / 'reports'
    raw = (reports / 'all-reports.pdf').read_bytes()
    info = json.loads((reports / 'all-reports.json').read_bytes())
    digest = sha256(raw).hexdigest()
    if info['version'] != digest[:16]:
        raise ValueError('合併 PDF 與版本檔不符')
    book = PdfReader(BytesIO(raw))
    outline = book.outline
    if len(book.pages) != 10 or len(outline) != 10:
        raise ValueError('合併 PDF 應有 10 頁及 10 個書籤')

    for index, (folder, name) in enumerate(SHEETS):
        directory = reports / folder
        data = json.loads((docs / 'data' / f'{folder}.json').read_bytes())
        draw = data['draws'][0]
        main = json.loads((directory / 'latest.json').read_bytes())['cutoff']
        trend = json.loads((directory / 'trends/latest.json').read_bytes())
        day = draw['draw_date']
        if (data['latest_draw_no'] != draw['draw_no'] or data['latest_draw_date'] != day
                or any(main[k] != draw[k] for k in ('draw_no', 'draw_date', 'numbers'))
                or trend['cutoff'] != day or trend['five_groups']['end'] != day
                or info['cutoffs'][folder] != day):
            raise ValueError(f'{name} 最新期別、開獎日期或球號不符')

        for j, (filename, title) in enumerate(zip(FILES, TITLES, strict=True)):
            i = index * 5 + j
            page = book.pages[i]
            label = f'第 {i+1} 頁 {name}｜{title}'
            bookmark = outline[i]
            if (bookmark.title != f'{name}｜{title}｜開獎至 {day}'
                    or book.get_destination_page_number(bookmark) != i):
                raise ValueError(f'{label} 書籤或頁序不符')
            size = round(page.mediabox.width), round(page.mediabox.height)
            if size != (842, 595) or page.rotation:
                raise ValueError(f'{label} 應為橫式 A4')
            original = PdfReader(directory / filename)
            heading = (original.metadata and original.metadata.title) or ''
            content = page.get_contents().get_data()
            if (len(original.pages) != 1 or not heading.startswith(name)
                    or title not in heading or not heading.endswith(day)
                    or original.pages[0].get_contents().get_data() != content):
                raise ValueError(f'{label} 與 {folder}/{filename} 不符')
            check_light_text(page, label)
        print(f'{name} 第 {draw["draw_no"]} 期 {day}，5 頁核對完成')
    return info, digest


def verify_published(info, digest, read, source):
    manifest = json.loads(read('reports/all-reports.json'))
    if manifest != info:
        raise ValueError(f'{source} 合併 PDF 日期或版本檔與本機不符')
    if sha256(read('reports/all-reports.pdf')).hexdigest() != digest:
        raise ValueError(f'{source} 合併 PDF 的 SHA-256 與本機不符')
    print(f'{source} 合併 PDF 與版本檔均符合本機')


def read_site(path):
    request = Request(f'{SITE}{path}?check={time.time_ns()}', headers={'Cache-Control': 'no-cache'})
    with urlopen(request, timeout=30) as response:
        return response.read()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--published', action='store_true',
                        help='After git fetch origin main, check origin/main and GitHub Pages too')
    args = parser.parse_args()
    info, digest = verify_local()
    from scripts.first_panel_308 import verify as verify_first_panel_308
    verify_first_panel_308(ROOT)
    if args.published:
        import truststore
        truststore.inject_into_ssl()
        commit = subprocess.check_output(['git', 'rev-parse', 'origin/main'], cwd=ROOT,
                                         text=True).strip()

        def read_git(path):
            return subprocess.check_output(['git', 'show', f'{commit}:docs/{path}'], cwd=ROOT)

        verify_published(info, digest, read_git, f'GitHub main {commit[:8]}')
        verify_published(info, digest, read_site, 'GitHub Pages')
    print(f'10 頁核對完成，SHA-256 {digest}')


if __name__ == '__main__':
    main()
