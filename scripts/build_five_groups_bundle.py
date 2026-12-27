"""Publish the two sheet pairs, the four-page comparison and all ten reports."""
from hashlib import sha256
import json
from pathlib import Path
import tempfile

from pypdf import PdfReader, PdfWriter


SHEETS = (('daily539', '今彩539'), ('lotto649', '大樂透'))
COMPARISON = ('five-groups.pdf', '五區球號對照表')
HORIZONTAL = ('five-groups-horizontal.pdf', '五區橫向核對紀錄')
DAILY_TITLES = ('總表', '頻漏', '次數', COMPARISON[1])
DAILY = ('latest-with-trends.pdf', '、'.join(DAILY_TITLES))


def build_five_groups_bundle(root: Path, *, horizontal=False) -> Path:
    sheet = HORIZONTAL if horizontal else COMPARISON
    return _publish(root, sheet[0], (sheet,))


def build_four_page_bundle(root: Path) -> Path:
    return _publish(root, 'five-groups-all.pdf', (COMPARISON, HORIZONTAL))


def build_ten_page_bundle(root: Path) -> Path:
    # The validated four-page daily PDF already includes this draw's main
    # sheet, even while the Lotto 649 standalone PDF is still being staged.
    return _publish(root, 'all-reports.pdf', (DAILY, HORIZONTAL))


def _publish(root, filename, sheets):
    reports = root / 'docs' / 'reports'
    target = reports / filename
    writer = PdfWriter()
    dates = {}
    contents = []
    for folder, name in SHEETS:
        directory = reports / folder / 'trends'
        data = json.loads((directory / 'latest.json').read_bytes())
        cutoff = data['cutoff']
        dates[folder] = cutoff
        for source_file, title in sheets:
            source = PdfReader(directory / source_file)
            if source_file == DAILY[0]:
                page_titles = DAILY_TITLES
                expected = f'{name} {title}｜最新開獎日 {cutoff}'
            else:
                page_titles = (title,)
                expected = f'{name}｜{title}｜{cutoff}'
            if (len(source.pages) != len(page_titles) or data['five_groups']['end'] != cutoff
                    or not source.metadata or source.metadata.title != expected):
                raise ValueError(f'Invalid five-group sheet for {name} on {cutoff}: {source_file}')
            for page, page_title in zip(source.pages, page_titles, strict=True):
                if (round(page.mediabox.width), round(page.mediabox.height)) != (842, 595):
                    raise ValueError(f'Expected landscape A4 for {name}')
                contents.append(page.get_contents().get_data())
                writer.add_page(page)
                label = f'{name}｜{page_title}' if len(sheets) > 1 else name
                writer.add_outline_item(f'{label}｜開獎至 {cutoff}', len(contents) - 1)

    titles = '、'.join(title for _, title in sheets)
    writer.add_metadata({'/Title': f'今彩539、大樂透｜{titles}'})
    # Check the finished file before replacing the last printable version.
    (root / 'outputs').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root / 'outputs') as tmp:
        pdf = Path(tmp) / target.name
        writer.write(pdf)
        merged = PdfReader(pdf)
        if [page.get_contents().get_data() for page in merged.pages] != contents:
            raise ValueError('Combined pages differ from the original sheets')
        info = {'cutoffs': dates, 'version': sha256(pdf.read_bytes()).hexdigest()[:16]}
        manifest = pdf.with_suffix('.json')
        manifest.write_text(json.dumps(info, indent=2) + '\n', encoding='utf-8')
        pdf.replace(target)
        manifest.replace(target.with_suffix('.json'))
    return target


def build_print_bundles(root: Path) -> Path:
    build_five_groups_bundle(root)
    build_five_groups_bundle(root, horizontal=True)
    build_four_page_bundle(root)
    return build_ten_page_bundle(root)


if __name__ == '__main__':
    print(build_print_bundles(Path(__file__).resolve().parents[1]))
