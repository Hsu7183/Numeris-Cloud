"""Run online updates, or rebuild from saved draws and queue an offline sync."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.request import urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]


def save(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix('.tmp')
    pending.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    pending.replace(path)


def connected():
    try:
        with urlopen('https://hsu7183.github.io/Numeris-Cloud/reports/all-reports.json', timeout=6) as response:
            return response.status == 200
    except OSError:
        return False


def rebuild(offline, root):
    env = dict(os.environ)
    if offline:
        env['NUMERIS_OFFLINE'] = '1'
    else:
        env.pop('NUMERIS_OFFLINE', None)
    subprocess.run([sys.executable, '-m', 'scripts.update_539_local_report'],
                   cwd=root, env=env, check=True, timeout=600)
    for module in ('scripts.build_539_five_group_hits', 'scripts.build_649_five_group_hits'):
        subprocess.run([sys.executable, '-m', module], cwd=root, env=env, check=True, timeout=120)
    for script in ('scripts/build_539_frequency_top8.cjs', 'tests/verify_539_frequency_top8.cjs',
                   'tests/verify_649_best_eight.cjs', 'tests/verify_first_panel_replay.cjs'):
        subprocess.run(['node', script], cwd=root, env=env, check=True, timeout=180)


def execute(*, force_offline=False, root=ROOT):
    import truststore
    truststore.inject_into_ssl()
    now = datetime.now(ZoneInfo('Asia/Taipei'))
    folder = root / 'outputs/local-update'
    run = folder / 'runs' / now.strftime('%Y%m%d-%H%M%S-%f')
    run.mkdir(parents=True, exist_ok=True)
    state = {'started_at': now.isoformat(), 'run_id': run.name, 'needs_sync': True,
             'local_verified': False, 'pages_verified': False}
    failure = None
    try:
        offline = force_offline or not connected()
        state['offline'] = offline
        if not offline:
            try:
                rebuild(False, root)
            except (OSError, subprocess.SubprocessError) as exc:
                failure = str(exc)
                print('Online refresh incomplete; rebuilding from the last valid saved draws.', flush=True)
                offline = True
                state['offline'] = True
        if offline:
            rebuild(True, root)
        state['local_verified'] = True
        state['games'] = {}
        for game in ('daily539', 'lotto649'):
            meta = json.loads((root / 'docs/reports' / game / 'latest.json').read_bytes())
            state['games'][game] = {'cutoff': meta['cutoff'], 'statistics': meta['first_panel_308']}
        if offline:
            state['result'] = 'offline_rebuilt_sync_pending'
            if failure:
                state['error'] = failure
        else:
            from scripts.publish_local_reports import publish
            published = publish(root, run)
            state.update(result='published', needs_sync=False, pages_verified=True,
                         published_commit=published['commit'], verified_files=len(published['files']))
    except Exception as exc:
        state.update(result='failed_sync_pending', error=type(exc).__name__ + ': ' + str(exc))
        failure = str(exc)
    state['finished_at'] = datetime.now(ZoneInfo('Asia/Taipei')).isoformat()
    save(run / 'result.json', state)
    save(folder / 'status.json', state)
    save(folder / 'pending.json', {'needs_sync': state['needs_sync'], 'run_id': run.name,
                                 'result': state['result'], 'finished_at': state['finished_at']})
    note = ('Offline: rebuilt using saved official draws; new draws and publication await a connection.'
            if state.get('offline') else 'Local, GitHub and the published site verified.'
            if state.get('pages_verified') else 'Update incomplete; retry pending.')
    (folder / 'STATUS.md').write_text(state['finished_at'] + '\n\n' + note + '\n\n' +
                                    json.dumps(state.get('games', {}), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in state.items() if k != 'games'}, ensure_ascii=False), flush=True)
    return 1 if failure or state['result'] == 'failed_sync_pending' else 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--offline', action='store_true')
    options = parser.parse_args()
    raise SystemExit(execute(force_offline=options.offline))
