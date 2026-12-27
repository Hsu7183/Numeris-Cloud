"""Pair the latest five-group sheets or horizontal checks in game order."""
from hashlib import sha256
import json
from pathlib import Path
import tempfile

from pypdf import PdfReader, PdfWriter


SHEETS = (('daily539', '今彩539'), ('lotto649', '大樂透'))


def build_five_groups_bundle(root: Path, *, horizontal=False) -> Path:
    reports = root / 'docs' / 'reports'
    title = '五區橫向核對紀錄' if horizontal else '五區球號對照表'
    target = reports / ('five-groups-horizontal.pdf' if horizontal else 'five-groups.pdf')
    writer = PdfWriter()
    dates = {}
    contents = []
    for folder, name in SHEETS:
        directory = reports / folder / 'trends'
        data = json.loads((directory / 'latest.json').read_bytes())
        cutoff = data['cutoff']
        source = PdfReader(directory / target.name)
        if (len(source.pages) != 1 or data['five_groups']['end'] != cutoff
                or source.metadata.title != f'{name}｜{title}｜{cutoff}'):
            raise ValueError(f'Invalid five-group sheet for {name} on {cutoff}')
        page = source.pages[0]
        if (round(page.mediabox.width), round(page.mediabox.height)) != (842, 595):
            raise ValueError(f'Expected landscape A4 for {name}')
        dates[folder] = cutoff
        contents.append(page.get_contents().get_data())
        writer.add_page(page)
        writer.add_outline_item(f'{name}｜開獎至 {cutoff}', len(contents) - 1)

    writer.add_metadata({'/Title': f'今彩539、大樂透｜{title}'})
    # Check the finished file before replacing the last printable version.
    (root / 'outputs').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root / 'outputs') as tmp:
        pdf = Path(tmp) / target.name
        writer.write(pdf)
        merged = PdfReader(pdf)
        if [page.get_contents().get_data() for page in merged.pages] != contents:
            raise ValueError('Combined five-group pages differ from the original sheets')
        info = {'cutoffs': dates, 'version': sha256(pdf.read_bytes()).hexdigest()[:16]}
        manifest = pdf.with_suffix('.json')
        manifest.write_text(json.dumps(info, indent=2) + '\n', encoding='utf-8')
        pdf.replace(target)
        manifest.replace(target.with_suffix('.json'))
    return target


if __name__ == '__main__':
    print(build_five_groups_bundle(Path(__file__).resolve().parents[1]))
