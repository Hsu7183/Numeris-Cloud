import json
from pathlib import Path
import subprocess

import pytest

from scripts import run_local_report_update as runner
from scripts.california_daily import refresh
from scripts.publish_local_reports import check_remote_draws, publication_ready


def saved_reports(root):
    for game in ('daily539', 'lotto649'):
        folder = root / 'docs/reports' / game
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'latest.json').write_text(json.dumps({
            'cutoff': {'draw_no': '115000001', 'draw_date': '2026-01-01'},
            'first_panel_308': {'draw_count': 308}}), encoding='utf-8')


def state(root):
    return json.loads((root / 'outputs/local-update/status.json').read_bytes())


def test_forced_offline_never_checks_network_or_publishes(tmp_path, monkeypatch):
    saved_reports(tmp_path)
    calls = []
    monkeypatch.setattr(runner, 'connected', lambda: pytest.fail('offline contacted a server'))
    monkeypatch.setattr(runner, 'rebuild', lambda offline, root: calls.append(offline))
    monkeypatch.setattr('scripts.publish_local_reports.publish', lambda *a: pytest.fail('offline published'))
    assert runner.execute(force_offline=True, root=tmp_path) == 0
    result = state(tmp_path)
    assert calls == [True]
    assert result['local_verified'] and result['needs_sync'] and not result['pages_verified']
    assert result['games']['daily539']['cutoff']['draw_date'] == '2026-01-01'


def test_connection_failure_rebuilds_saved_draws_and_queues_sync(tmp_path, monkeypatch):
    saved_reports(tmp_path)
    calls = []
    monkeypatch.setattr(runner, 'connected', lambda: False)
    monkeypatch.setattr(runner, 'rebuild', lambda offline, root: calls.append(offline))
    assert runner.execute(root=tmp_path) == 0
    assert calls == [True] and state(tmp_path)['result'] == 'offline_rebuilt_sync_pending'


def test_online_refresh_failure_keeps_offline_output_and_requests_retry(tmp_path, monkeypatch):
    saved_reports(tmp_path)
    calls = []
    monkeypatch.setattr(runner, 'connected', lambda: True)
    def build(offline, root):
        calls.append(offline)
        if not offline:
            raise subprocess.CalledProcessError(1, 'official-source')
    monkeypatch.setattr(runner, 'rebuild', build)
    assert runner.execute(root=tmp_path) == 1
    assert calls == [False, True]
    assert state(tmp_path)['local_verified'] and state(tmp_path)['needs_sync']


def test_reconnection_clears_pending_only_after_verified_publication(tmp_path, monkeypatch):
    saved_reports(tmp_path)
    monkeypatch.setattr(runner, 'connected', lambda: True)
    monkeypatch.setattr(runner, 'rebuild', lambda offline, root: None)
    monkeypatch.setattr('scripts.publish_local_reports.publish',
                        lambda *args: {'commit': 'abc123', 'files': ['one']})
    assert runner.execute(root=tmp_path) == 0
    result = state(tmp_path)
    assert result['pages_verified'] and not result['needs_sync'] and result['published_commit'] == 'abc123'


def test_deploy_failure_is_pending_not_success(tmp_path, monkeypatch):
    saved_reports(tmp_path)
    monkeypatch.setattr(runner, 'connected', lambda: True)
    monkeypatch.setattr(runner, 'rebuild', lambda offline, root: None)
    def fail(*args):
        raise TimeoutError('Pages not deployed')
    monkeypatch.setattr('scripts.publish_local_reports.publish', fail)
    assert runner.execute(root=tmp_path) == 1
    assert state(tmp_path)['local_verified'] and state(tmp_path)['needs_sync']
    assert not state(tmp_path)['pages_verified']


def test_offline_california_preserves_source_and_successful_check_time(tmp_path, monkeypatch):
    path = tmp_path / 'docs/data/california-daily.json'
    path.parent.mkdir(parents=True)
    original = {'checked_at': '2026-01-01T11:00:00+08:00', 'draws': {
        '2026-01-01': {'draw_date': '2026-01-01', 'draw_no': '1', 'numbers': [1, 2, 3, 4, 5]}}}
    path.write_text(json.dumps(original), encoding='utf-8')
    before = path.read_bytes()
    monkeypatch.setenv('NUMERIS_OFFLINE', '1')
    monkeypatch.setattr('scripts.california_daily.urlopen', lambda *a, **k: pytest.fail('offline download'))
    result = refresh(tmp_path, '2026-01-02')
    assert result['draw'] is None and result['status'] == 'pending'
    assert result['checked_at'] == original['checked_at'] and path.read_bytes() == before


def test_publish_refuses_newer_or_conflicting_remote_draws():
    old = {'draw_no': '115000001', 'draw_date': '2026-01-01', 'numbers': [1, 2, 3, 4, 5]}
    newer = {**old, 'draw_no': '115000002', 'draw_date': '2026-01-02'}
    with pytest.raises(ValueError, match='newer'):
        check_remote_draws([old], [newer])
    with pytest.raises(ValueError, match='conflict'):
        check_remote_draws([old], [{**old, 'numbers': [1, 2, 3, 4, 6]}])
    check_remote_draws([newer, old], [old])


def test_same_pdf_version_cannot_hide_a_pending_metadata_deployment(tmp_path):
    paths = {'docs/reports/all-reports.json': {'version': 'same-pdf'},
             'docs/data/539-aibrief-status.json': {'checked_at': 'new'}}
    for name, payload in paths.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload), encoding='utf-8')
    served = {name: json.dumps(payload).encode() for name, payload in paths.items()}
    served['docs/data/539-aibrief-status.json'] = b'{"checked_at":"old"}'
    assert not publication_ready(tmp_path, served.__getitem__)
    served['docs/data/539-aibrief-status.json'] = b'{"checked_at":"new"}'
    assert publication_ready(tmp_path, served.__getitem__)
