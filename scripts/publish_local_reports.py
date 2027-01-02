"""Publish validated public reports using a separate Git repository and index."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import shutil
import time
from urllib.request import Request, urlopen

SITE = 'https://hsu7183.github.io/Numeris-Cloud/'
REMOTE = 'https://github.com/Hsu7183/Numeris-Cloud.git'
FRONTEND = ('index.html', 'daily539-report.html', '539-blank-grids-print.html', '539-fold-grid-print.html', 'daily649-report.html',
            'daily539-report.css', 'daily539-report.js', 'daily649-report.js',
            'first-panel-replay.js', '539-frequency-top8.html', '539-frequency-top8.css',
            '539-frequency-top8-core.js', '539-frequency-top8.js',
            'lotto649/649-best-eight.html', 'lotto649/649-best-eight-core.js',
            'lotto649/649-best-eight.js', '539-five-group-hits.html', '649-five-group-hits.html',
            '539-five-group-hits.css', '539-five-group-hits.js')
DATA = ('daily539.json', '539-workbench.json', '539-aibrief.json', '539-aibrief-status.json',
        '539-best-eight.json', '539-combined.json', 'lotto649.json', '649-history.json',
        '649-aibrief.json', '649-aibrief-status.json', '649-best-eight.json',
        '649-combined.json', 'california-daily.json', '539-five-group-hits.json',
        '539-five-group-hits.csv', '649-five-group-hits.json', '649-five-group-hits.csv',
        '539-panel-hits.json', '539-panel-hits.csv', '649-panel-hits.json', '649-panel-hits.csv')
REPORTS = ('latest.pdf', 'latest.png', 'latest.json', 'first-panel-replay.json', 'archive.json',
           'trends/latest-with-trends.pdf', 'trends/latest.json', 'trends/rank-snapshots.json',
           'trends/selection-history.json', 'trends/frequency.pdf', 'trends/frequency.png',
           'trends/counts.pdf', 'trends/counts.png', 'trends/five-groups.pdf',
           'trends/five-groups.png', 'trends/five-groups-horizontal.pdf')


def normalize(path, raw):
    if path.endswith('.json'):
        return json.loads(raw)
    if path.endswith(('.html', '.js', '.css', '.csv')):
        return raw.decode('utf-8-sig').replace('\r\n', '\n')
    return raw


def publication_ready(root, read_site):
    # PDF bytes can stay identical while source timestamps change. Do not use
    # only the PDF version as proof that the whole release is already live.
    markers = ('docs/reports/all-reports.json', 'docs/reports/daily539/latest.json',
               'docs/reports/lotto649/latest.json', 'docs/data/daily539.json',
               'docs/data/539-aibrief-status.json', 'docs/data/649-aibrief-status.json')
    return all(normalize(path, (root / path).read_bytes()) == normalize(path, read_site(path))
               for path in markers if (root / path).is_file())


def check_remote_draws(local, remote):
    """A retry must never replace a newer or conflicting official result."""
    newest = lambda rows: max((r['draw_date'], r['draw_no']) for r in rows)
    if newest(local) < newest(remote):
        raise ValueError('GitHub has newer official draws; refresh sources before publishing')
    known = {r['draw_no']: r for r in local}
    for row in remote:
        if row['draw_no'] in known and any(known[row['draw_no']].get(k) != row.get(k)
                                         for k in ('draw_date', 'numbers', 'special_numbers')):
            raise ValueError('Local and GitHub official draws conflict')


def public_paths(root):
    paths = {'docs/' + p for p in FRONTEND}
    paths.update('docs/data/' + p for p in DATA)
    paths.update('docs/' + p for p in ('539-adjacent-backtest.html', '539-adjacent-backtest.json',
                 '539-adjacent-counts-backtest.html', '539-adjacent-counts-backtest.json',
                 '539-top5-hit-ranking.html', '539-combined-reference.html'))
    for name in ('all-reports', 'five-groups', 'five-groups-all', 'five-groups-horizontal'):
        paths.update('docs/reports/' + name + ext for ext in ('.pdf', '.json'))
    for game in ('daily539', 'lotto649'):
        meta = json.loads((root / 'docs/reports' / game / 'latest.json').read_bytes())
        prefix = 'docs/reports/' + game + '/'
        paths.update(prefix + name for name in REPORTS)
        paths.update(prefix + name for name in (
            'archive/' + meta['report_date'] + '.pdf',
            'archive/preceding/' + meta['cutoff']['draw_date'] + '.pdf',
            'trends/archive/' + meta['report_date'] + '.pdf'))
    paths.update('docs/reports/539-6-months/latest' + ext for ext in ('.pdf', '.png', '.json'))
    paths.update('docs/reports/daily539/worksheets/blank-16x9-8up' + ext for ext in ('.pdf', '.png'))
    paths.update('docs/reports/daily539/worksheets/fold-20x66' + ext for ext in ('.pdf', '.png'))
    return sorted(p for p in paths if (root / p).is_file())


def adopt_verified_build(root, output, paths, git, head):
    """Reconcile a concurrent cloud rebuild only after validating its sources."""
    from scripts.verify_all_reports import verify_local
    from scripts.first_panel_308 import verify
    stage = output / ('cloud-build-' + head[:12])
    for path in paths:
        target = stage / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(git('show', head + ':' + path))
        if path in {'docs/' + p for p in FRONTEND}:
            if normalize(path, target.read_bytes()) != normalize(path, (root / path).read_bytes()):
                raise ValueError('Cloud frontend changed while publishing: ' + path)
    for game, history in (('daily539', '539-workbench.json'), ('lotto649', '649-history.json')):
        local = json.loads((root / 'docs/data' / history).read_bytes())['draws']
        remote = json.loads((stage / 'docs/data' / history).read_bytes())['draws']
        check_remote_draws(local, remote)
        current = json.loads((root / 'docs/reports' / game / 'latest.json').read_bytes())
        built = json.loads((stage / 'docs/reports' / game / 'latest.json').read_bytes())
        for key in ('cutoff', 'report_date', 'target_date', 'lastWindowSnapshot'):
            if built[key] != current[key]:
                raise ValueError('Cloud rebuild has a different report source: ' + game + '/' + key)
        if built.get('a4_308') != current.get('a4_308'):
            raise ValueError('Cloud rebuild changed numbered A4 308-draw panels: ' + game)
        if built['first_panel_308']['items'] != current['first_panel_308']['items']:
            raise ValueError('Cloud rebuild changed original-watermark statistics')
    verify_local(stage)
    verify(stage)
    from scripts.build_539_best_eight import validate_result as validate_539
    from scripts.build_649_best_eight import validate_result as validate_649
    for source, result, keys, validate in (
        ('539-workbench.json', '539-best-eight.json', ('draw_no', 'draw_date', 'numbers'), validate_539),
        ('649-history.json', '649-best-eight.json', ('draw_no', 'draw_date', 'numbers', 'special_numbers'), validate_649),
    ):
        rows = json.loads((stage / 'docs/data' / source).read_bytes())['draws']
        rows = sorted(rows, key=lambda row: (row['draw_date'], row['draw_no']), reverse=True)[:308]
        validate(json.loads((stage / 'docs/data' / result).read_bytes()),
                 [{key: row[key] for key in keys} for row in rows])
    for path in paths:
        if path not in {'docs/' + p for p in FRONTEND}:
            shutil.copyfile(stage / path, root / path)


def publish(root, output, *, wait_seconds=240):
    from scripts.verify_all_reports import verify_local
    from scripts.first_panel_308 import verify
    verify_local(root)
    verify(root)
    original_index = (root / '.git/index').read_bytes()
    bare = root / 'outputs/local-update/publish.git'
    bare.parent.mkdir(parents=True, exist_ok=True)
    if not bare.exists():
        subprocess.run(['git', 'init', '--bare', '--quiet', str(bare)], check=True)
    env = dict(os.environ, GIT_INDEX_FILE=str(output / 'publish.index'),
               GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='Never')
    command = ['git', '--git-dir=' + str(bare), '--work-tree=' + str(root)]

    def git(*args, content=None):
        return subprocess.check_output(command + list(args), cwd=root, env=env,
                                       input=content, timeout=120)

    paths = public_paths(root)
    try:
        for attempt in range(3):
            git('fetch', '--quiet', '--depth=1', '--no-tags', REMOTE, 'refs/heads/main')
            base = git('rev-parse', 'FETCH_HEAD').decode().strip()
            for name in ('539-workbench.json', '649-history.json'):
                check_remote_draws(json.loads((root / 'docs/data' / name).read_bytes())['draws'],
                                   json.loads(git('show', base + ':docs/data/' + name))['draws'])
            # Union archive indexes; never stage removal of remote history.
            for game in ('daily539', 'lotto649'):
                path = f'docs/reports/{game}/archive.json'
                merged = sorted(set(json.loads((root / path).read_bytes())) |
                                set(json.loads(git('show', base + ':' + path))), reverse=True)
                (root / path).write_text(json.dumps(merged) + '\n', encoding='utf-8')
            git('read-tree', base)
            git('-c', 'core.autocrlf=true', '-c', 'core.safecrlf=false', 'add', '--', *paths)
            git('diff', '--cached', base, '--check')
            changed = git('diff', '--cached', base, '--name-only').decode().splitlines()
            commit = base
            if changed:
                identity = ['git', '-c', 'safe.directory=' + str(root), '-C', str(root), 'config', '--get']
                for field in ('name', 'email'):
                    value = subprocess.check_output(identity + ['user.' + field], text=True).strip()
                    env['GIT_AUTHOR_' + field.upper()] = value
                    env['GIT_COMMITTER_' + field.upper()] = value
                tree = git('write-tree').decode().strip()
                commit = git('commit-tree', tree, '-p', base, '-m',
                             'chore(data): refresh local lottery reports and 308-draw totals').decode().strip()
                try:
                    git('push', '--quiet', REMOTE, commit + ':refs/heads/main')
                except subprocess.CalledProcessError:
                    if attempt == 2:
                        raise
                    continue
            break

        expected = json.loads((root / 'docs/reports/all-reports.json').read_bytes())

        def read_site(path):
            request = Request(SITE + path[5:] + '?sync=' + str(time.time_ns()),
                              headers={'Cache-Control': 'no-cache'})
            with urlopen(request, timeout=25) as response:
                return response.read()

        def check(path):
            local = (root / path).read_bytes()
            remote = git('show', commit + ':' + path)
            online = read_site(path)
            if normalize(path, local) != normalize(path, remote) or normalize(path, local) != normalize(path, online):
                raise ValueError('Published file mismatch: ' + path)
            return {'path': path, 'local_sha256': sha256(local).hexdigest(),
                    'github_sha256': sha256(remote).hexdigest(), 'online_sha256': sha256(online).hexdigest()}

        deadline = time.monotonic() + wait_seconds
        next_fetch = time.monotonic() + 30
        while True:
            matches = False
            try:
                matches = (json.loads(read_site('docs/reports/all-reports.json')) == expected
                           and publication_ready(root, read_site))
            except (OSError, ValueError):
                pass
            if matches or time.monotonic() >= next_fetch:
                try:
                    git('fetch', '--quiet', '--depth=1', '--no-tags', REMOTE, 'refs/heads/main')
                except subprocess.CalledProcessError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(5)
                    continue
                newest = git('rev-parse', 'FETCH_HEAD').decode().strip()
                next_fetch = time.monotonic() + 30
                if newest != commit:
                    adopt_verified_build(root, output, paths, git, newest)
                    commit = newest
                    expected = json.loads((root / 'docs/reports/all-reports.json').read_bytes())
                    matches = False
                elif matches:
                    try:
                        with ThreadPoolExecutor(max_workers=5) as pool:
                            files = list(pool.map(check, paths))
                        break
                    except (OSError, ValueError):
                        # Individual CDN assets can settle just after metadata.
                        if time.monotonic() >= deadline:
                            raise
            if time.monotonic() >= deadline:
                raise TimeoutError('GitHub Pages has not published the verified report version; sync remains pending')
            time.sleep(5)

        result = {'commit': commit, 'changed_paths': changed, 'files': files,
                  'verified_at': datetime.now().astimezone().isoformat(), 'pages_verified': True}
        (output / 'published-verification.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
        return result
    finally:
        if (root / '.git/index').read_bytes() != original_index:
            raise ValueError('The original Git index changed during publication')
