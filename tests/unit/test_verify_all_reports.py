import json
from hashlib import sha256
from pathlib import Path
from shutil import copyfile

import pytest
from pypdf import PdfReader, PdfWriter

from scripts.verify_all_reports import FILES, ROOT, verify_local, verify_published


@pytest.fixture
def snapshot(tmp_path):
    files = ['reports/all-reports.pdf', 'reports/all-reports.json']
    for game in ('daily539', 'lotto649'):
        files.append(f'data/{game}.json')
        for item in ('latest.json', 'trends/latest.json', *FILES):
            files.append(f'reports/{game}/{item}')
    for item in files:
        path = tmp_path / 'docs' / item
        path.parent.mkdir(parents=True, exist_ok=True)
        copyfile(ROOT / 'docs' / item, path)
    return tmp_path


def test_ten_page_check_includes_unchanged_publication():
    info, digest = verify_local()
    verify_published(info, digest, lambda path: (ROOT / 'docs' / path).read_bytes(), 'main')


def test_missing_page_is_caught_even_with_new_version(snapshot):
    path = snapshot / 'docs/reports/all-reports.pdf'
    writer = PdfWriter(clone_from=PdfReader(path))
    del writer.pages[-1]
    writer.write(path)
    manifest = path.with_suffix('.json')
    info = json.loads(manifest.read_bytes())
    info['version'] = sha256(path.read_bytes()).hexdigest()[:16]
    manifest.write_text(json.dumps(info), encoding='utf-8')
    with pytest.raises(ValueError, match='10 頁'):
        verify_local(snapshot)


def test_one_stale_game_is_caught(snapshot):
    path = snapshot / 'docs/reports/all-reports.json'
    info = json.loads(path.read_bytes())
    info['cutoffs']['lotto649'] = '2000-01-01'
    path.write_text(json.dumps(info), encoding='utf-8')
    with pytest.raises(ValueError, match='大樂透'):
        verify_local(snapshot)


def test_wrong_original_is_caught(snapshot):
    directory = snapshot / 'docs/reports/daily539/trends'
    copyfile(directory / 'frequency.pdf', directory / 'counts.pdf')
    with pytest.raises(ValueError, match='第 3 頁'):
        verify_local(snapshot)


@pytest.mark.parametrize(('file', 'message'), [
    ('all-reports.json', '版本檔'),
    ('all-reports.pdf', 'SHA-256'),
])
def test_different_online_copy_is_caught(file, message):
    pdf = ROOT / 'docs/reports/all-reports.pdf'
    info = json.loads(pdf.with_suffix('.json').read_bytes())

    def changed(path):
        if Path(path).name == file:
            return b'{}'
        return (ROOT / 'docs' / path).read_bytes()

    with pytest.raises(ValueError, match=message):
        verify_published(info, sha256(pdf.read_bytes()).hexdigest(), changed, 'Pages')
