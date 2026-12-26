"""Send only validated public Lotto draws from the existing Windows scheduled task."""

import json
import os
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

from scripts.lotto649_sync import RELAY, TAIPEI, validate_sequence

ROOT = Path(__file__).resolve().parents[1]
DESTINATION = "https://github.com/Hsu7183/Numeris-Cloud.git"


def publish(rows, root=ROOT):
    today = datetime.now(TAIPEI).date()
    if len(rows) != 200:
        raise ValueError("Expected exactly 200 official results")
    validate_sequence(rows, today)
    data = (json.dumps({"draws": rows}, separators=(",", ":")) + "\n").encode()
    folder = root / "outputs"
    folder.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        env = dict(
            os.environ,
            GIT_INDEX_FILE=str(Path(temp) / "index"),
            GIT_TERMINAL_PROMPT="0",
            GCM_INTERACTIVE="Never",
        )

        def git(*args, content=None):
            cmd = ["git", "-c", "safe.directory=" + root.as_posix(), *args]
            return (
                subprocess.check_output(cmd, input=content, env=env, cwd=root, timeout=90)
                .decode()
                .strip()
            )

        if git("remote", "get-url", "origin") != DESTINATION or (
            git("remote", "get-url", "--push", "origin") != DESTINATION
        ):
            raise ValueError("Unexpected Numeris repository")
        for attempt in range(2):
            git(
                "fetch",
                "--quiet",
                "--no-tags",
                "--no-write-fetch-head",
                "origin",
                "refs/heads/main:refs/remotes/origin/main",
            )
            base = git("rev-parse", "refs/remotes/origin/main")
            targets = ["docs/data/lotto649.json"]
            if git("ls-tree", "--name-only", base, "--", RELAY):
                targets.append(RELAY)
            for path in targets:
                remote = json.loads(git("show", f"{base}:{path}"))["draws"]
                known = {row["draw_no"]: row for row in remote}
                if any(known.get(row["draw_no"], row) != row for row in rows):
                    raise ValueError(f"Official draws conflict with {path}")
                if remote[0]["draw_date"] > rows[0]["draw_date"] or (
                    path == RELAY and rows == remote
                ):
                    print(f"No new Lotto result to deliver beyond {remote[0]['draw_no']}")
                    return False

            # Keep the working tree, user's branch and real index completely untouched.
            git("read-tree", base)
            blob = git("hash-object", "-w", "--stdin", content=data)
            git("update-index", "--add", "--cacheinfo", f"100644,{blob},{RELAY}")
            tree = git("write-tree")
            if git("diff", "--name-only", base, tree) != RELAY:
                raise ValueError("Unexpected changes in Lotto delivery")
            commit = git(
                "commit-tree",
                tree,
                "-p",
                base,
                "-m",
                "chore(649): deliver official draws through " + rows[0]["draw_no"],
            )
            try:
                git("push", "origin", f"{commit}:refs/heads/main")
            except subprocess.CalledProcessError:
                if attempt:
                    raise
                continue  # Re-check newer commits before trying a normal push again.
            print(f"Delivered official Lotto {rows[0]['draw_no']} in {commit[:8]}")
            return True
