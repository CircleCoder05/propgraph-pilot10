"""Public-workspace adapter. Neither the path list nor shell exposes the grader."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


EXCLUDE = [':(exclude,glob)**/.pytest_cache/**', ':(exclude,glob)**/__pycache__/**', ':(exclude).reqbench']


class Workspace:
    def __init__(self, app, index, execute):
        self.app = app.resolve()
        self.execute = execute
        self.git = ['git', '--git-dir=' + str(index), '--work-tree=' + str(app), '-c', 'core.autocrlf=false']
        subprocess.run(['git', 'init', '--bare', '-q', str(index)], check=True)
        self.invoke('add', '-f', '-A', '--', '.', *EXCLUDE)
        self.base = self.tree()

    def invoke(self, *args):
        env = {**os.environ, 'GIT_LITERAL_PATHSPECS': '0'}
        env.pop('GIT_LITERAL_PATHSPECS', None)
        return subprocess.run([*self.git, *args], check=True, cwd=self.app,
                              capture_output=True, env=env).stdout

    def tree(self):
        return self.invoke('write-tree').decode().strip()

    def stage(self):
        self.invoke('add', '-A', '--', '.', *EXCLUDE)
        return self.tree()

    def paths(self):
        return self.invoke('ls-files', '-z').decode(errors='replace').strip('\0').split('\0')

    def read(self, path):
        target = self.app / path
        try:
            if (not target.resolve().is_relative_to(self.app) or not target.is_file()
                    or target.stat().st_size > 256 * 1024):
                return None
            raw = target.read_bytes()
            if b'\0' not in raw:
                return raw.decode('utf-8', errors='strict')
        except (OSError, UnicodeError, RuntimeError):
            return None

    def snapshot(self):
        tree = self.stage()
        names = self.invoke('diff', '--cached', '--name-only', '--no-renames', '-z', self.base, '--', '.', *EXCLUDE)
        return tree, [path.decode(errors='replace') for path in names.split(b'\0') if path]

    def check(self, cmd):
        return self.execute(cmd)

    def patch(self):
        self.stage()
        return self.invoke('diff', '--cached', '--binary', self.base, '--', '.', *EXCLUDE)


def replay_submissions(app, patches):
    """Apply model diffs against the same canonical Git blobs used to produce them."""
    nonempty = [path for path in patches if path.stat().st_size]
    if not nonempty:
        return
    with TemporaryDirectory(prefix='replay-index-', dir=app.parent) as directory:
        workspace = Workspace(app, Path(directory) / 'git', None)
        for patch in nonempty:
            workspace.invoke('apply', '--index', '--whitespace=nowarn', str(patch.resolve()))
