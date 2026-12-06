import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.request import urlopen


parser = argparse.ArgumentParser()
parser.add_argument('repo', type=Path)
parser.add_argument('renpy', type=Path)
args = parser.parse_args()
out = Path(__file__).resolve().parent
repo = args.repo.resolve()
with tempfile.TemporaryDirectory(prefix='atb-client-') as temp:
    env = dict(os.environ, ATB_LLM_MODE='mock', ATB_ALLOW_MOCK='1', ATB_DATA_DIR=temp,
               ATB_DB_PATH=str(Path(temp) / 'selfcheck.db'), ATB_SELFCHECK='1',
               ATB_API_URL='http://127.0.0.1:18757')
    with (out / 'renpy-backend.log').open('w', encoding='utf-8') as backend_log:
        backend = subprocess.Popen(
            [sys.executable, '-m', 'uvicorn', 'app.main:app', '--app-dir', 'backend',
             '--host', '127.0.0.1', '--port', '18757'],
            cwd=repo, env=env, stdout=backend_log, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            for _ in range(40):
                if backend.poll() is not None:
                    raise RuntimeError('Test backend exited before startup')
                try:
                    with urlopen(env['ATB_API_URL'] + '/health', timeout=1) as response:
                        assert response.status == 200
                    break
                except URLError:
                    time.sleep(.25)
            else:
                raise RuntimeError('Test backend did not become ready')
            lint = subprocess.run([str(args.renpy), str(repo), 'lint', str(out / 'renpy-lint.txt')],
                                  cwd=repo, env=env, timeout=90)
            print(f'lint_exit={lint.returncode}', flush=True)
            log = repo / 'game' / 'selfcheck.txt'
            previous = log.stat().st_mtime_ns if log.exists() else None
            client = subprocess.run([str(args.renpy), str(repo)], cwd=repo, env=env, timeout=120)
            print(f'client_exit={client.returncode}', flush=True)
            assert log.stat().st_mtime_ns != previous, 'No fresh selfcheck log'
            shutil.copyfile(log, out / 'renpy-selfcheck.txt')
            assert log.read_text(encoding='utf-8').splitlines()[-1] == 'done'
            assert lint.returncode == client.returncode == 0
        finally:
            backend.terminate()
            backend.wait(timeout=15)
