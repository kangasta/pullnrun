"""Keep the example plans, but supply their scripts locally for tests."""
import json
import subprocess
from contextlib import contextmanager
from functools import partial
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from zipfile import ZipFile

EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'
SCRIPT = 'import sys\nassert sys.argv[1:] == ["30"]\n'


@contextmanager
def http_plan():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        plan = json.loads((EXAMPLES / 'fizzbuzz.json').read_text())
        tasks = plan['tasks']
        (root / 'fizzbuzz.py').write_text(SCRIPT)
        # Match the path the example runs after extracting the archive.
        archived_script = tasks[-1]['run_command']['command'][1]
        with ZipFile(root / 'source.zip', 'w') as archive:
            archive.writestr(archived_script, SCRIPT)

        handler = partial(SimpleHTTPRequestHandler, directory=directory)
        with HTTPServer(('127.0.0.1', 0), handler) as server:
            url = f'http://127.0.0.1:{server.server_port}'
            for task in tasks:
                if 'pull_http' in task:
                    pull = task['pull_http']
                    name = 'source.zip' if pull.get('extract') else 'fizzbuzz.py'
                    pull['url'] = f'{url}/{name}'
            path = root / 'plan.json'
            path.write_text(json.dumps(plan))
            thread = Thread(target=server.serve_forever, args=(0.05,))
            thread.start()
            try:
                yield str(path)
            finally:
                server.shutdown()
                thread.join()


@contextmanager
def git_plan():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        repo = root / 'repo'
        repo.mkdir()
        (repo / 'fizzbuzz.py').write_text(SCRIPT)
        subprocess.run(['git', 'init', '-q'], cwd=repo, check=True)
        subprocess.run(['git', 'add', 'fizzbuzz.py'], cwd=repo, check=True)
        subprocess.run([
            'git', '-c', 'user.name=Test', '-c', 'user.email=test@example.org',
            'commit', '--no-gpg-sign', '-qm', 'Test script',
        ], cwd=repo, check=True)

        plan = json.loads((EXAMPLES / 'fizzbuzz_git.json').read_text())
        for task in plan['tasks']:
            if 'pull_git' in task:
                task['pull_git']['url'] = repo.as_uri()
        path = root / 'plan.json'
        path.write_text(json.dumps(plan))
        yield str(path)
