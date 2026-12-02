from __future__ import annotations

from dataclasses import dataclass, field
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from typing import Optional, Tuple


ROOT = Path(__file__).resolve().parent
OUTPUT_LIMIT = 2048
TIMEOUT = 5.0


def digest(data):
    return hashlib.sha256(data).hexdigest()


def tree_digest(root):
    entries = []
    for directory, dirs, files in os.walk(root):
        dirs[:] = sorted(name for name in dirs if name != '.git')
        for name in sorted(dirs + files):
            if name == '.git':
                continue
            path = Path(directory) / name
            mode = path.lstat().st_mode
            content = os.readlink(path) if path.is_symlink() else digest(path.read_bytes()) if path.is_file() else ''
            entries.append((path.relative_to(root).as_posix(), mode, content))
    return digest(json.dumps([root.stat().st_mode, entries]).encode())


SOURCE_SUFFIXES = {'.py', '.pyi', '.pyx', '.c', '.h', '.cpp', '.rs', '.go', '.rb',
                   '.js', '.mjs', '.cjs', '.ts', '.tsx', '.jsx', '.sh', '.java', '.kt'}


def source_digest(root):
    listing = subprocess.check_output(['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard'], cwd=root)
    entries = []
    for name in sorted(set(os.fsdecode(listing).split('\0')) - {''}):
        file = root / name
        if file.suffix not in SOURCE_SUFFIXES:
            continue
        if file.is_symlink():
            content = os.readlink(file)
        else:
            content = digest(file.read_bytes()) if file.is_file() else None
        entries.append((name, content))
    return digest(json.dumps(entries).encode())


@dataclass(frozen=True)
class Claim:
    id: str
    text: str
    scope: str
    authority: str
    anchors: Tuple[Tuple[str, Optional[str]], ...]
    witness: str

    def __post_init__(self):
        if not self.anchors or any(Path(path).is_absolute() or '..' in Path(path).parts for path, _ in self.anchors):
            raise ValueError('Expected repo-relative anchors')


def symbol_bytes(source, name):
    try:
        nodes = ast.parse(source).body
        for part in name.split('.'):
            matches = [n for n in nodes if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == part]
            if len(matches) != 1:
                return None
            node = matches[0]
            nodes = node.body
        return ast.dump(node, include_attributes=False).encode()
    except (ValueError, SyntaxError):
        return None


def changed(before, after, anchors):
    for relative, name in anchors:
        old, new = before / relative, after / relative
        if not old.is_file() or not new.is_file():
            if old.is_file() != new.is_file():
                return True
            continue
        if old.read_bytes() == new.read_bytes():
            continue
        diff = subprocess.run(['git', '-c', 'core.autocrlf=false', 'diff', '--no-index', '--no-ext-diff',
                               '--no-textconv', '--no-color', '-U0', '--', str(old), str(new)],
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=2)
        if diff.returncode not in (0, 1):
            raise RuntimeError(f'Git could not compare {relative}')
        if diff.returncode == 0:
            continue
        if name and old.suffix == '.py':
            prior, current = symbol_bytes(old.read_bytes(), name), symbol_bytes(new.read_bytes(), name)
            if prior is not None and current is not None and prior == current:
                continue
        return True
    return False


def short(text):
    return text.encode()[:OUTPUT_LIMIT].decode(errors='ignore')


def copy_readonly(source, target):
    shutil.copytree(source, target, symlinks=True, ignore=shutil.ignore_patterns('.git', '__pycache__'))
    entries = list(target.rglob('*'))
    if any(path.is_symlink() or not (path.is_dir() or path.is_file()) for path in entries):
        raise ValueError('Only regular files and directories are supported in witness snapshots')
    for path in entries:
        # The coordinator owns all copied directories. Its write bit allows
        # cleanup on early Python releases and is unavailable to the worker UID.
        path.chmod(0o755 if path.is_dir() else 0o555 if path.stat().st_mode & 0o111 else 0o444)
    target.chmod(0o755)


def live_group(group):
    for process in Path('/proc').iterdir():
        if not process.name.isdecimal():
            continue
        try:
            fields = (process / 'stat').read_text().rsplit(')', 1)[1].split()
        except (FileNotFoundError, ProcessLookupError):
            continue
        if int(fields[2]) == group and fields[0] not in ('Z', 'X'):
            return True
    return False


@dataclass(frozen=True)
class Execution:
    verdict: str
    detail: str = ''
    seconds: float = 0.0
    ran: bool = False
    unchanged: bool = True


class Executor:
    def __init__(self):
        self.registry = json.loads(Path('/tmp/fullchain-witnesses/registry.json').read_text())

    def run(self, witness, source, *, protected_path=None):
        if witness not in self.registry:
            return Execution('WITNESS_ERROR', 'Witness missing from read-only whitelist')
        before = tree_digest(source)
        try:
            result = self._run(witness, source, protected_path)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            result = Execution('WITNESS_ERROR', short(str(error)))
        if tree_digest(source) != before:
            return Execution('WITNESS_ERROR', 'Main working tree integrity check failed', result.seconds, result.ran, False)
        return result

    def _run(self, witness, source, protected_path):
        parent = source.parent.stat()
        direct = source.stat()
        private = (parent.st_uid == 0 and not parent.st_mode & 0o077) or (
            parent.st_uid == 0 and not parent.st_mode & 0o022 and direct.st_uid == 0 and not direct.st_mode & 0o077)
        if os.geteuid() != 0 or not private:
            raise ValueError('Coordinator requires a private, root-controlled main worktree parent')
        with tempfile.TemporaryDirectory(prefix='witness-', dir='/tmp') as name:
            root = Path(name)
            root.chmod(0o755)
            work, scratch = root / 'source', root / 'scratch'
            copy_readonly(source, work)
            scratch.mkdir(mode=0o777)
            scratch.chmod(0o777)
            env = {'PATH': '/usr/local/bin:/usr/bin:/bin', 'HOME': str(scratch), 'TMPDIR': str(scratch),
                   'LANG': 'C.UTF-8', 'PYTHONDONTWRITEBYTECODE': '1'}
            args = [sys.executable, '-I', '-B', str(ROOT / 'worker.py'), witness, str(work)]
            if protected_path:
                args.append(str(protected_path))
            with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr, tempfile.TemporaryFile() as result:
                args.insert(6, str(result.fileno()))
                start = time.monotonic()
                proc = subprocess.Popen(['/usr/bin/setpriv', '--reuid=65534', '--regid=65534', '--clear-groups', *args], cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
                                        start_new_session=True, pass_fds=(result.fileno(),))
                timed_out = False
                try:
                    proc.wait(timeout=max(0, TIMEOUT - (time.monotonic() - start)))
                except subprocess.TimeoutExpired:
                    timed_out = True
                finally:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    proc.wait()
                duration = time.monotonic() - start
                logdir = os.environ.get("FULLCHAIN_ISSUE_DIR")
                stdout.seek(0)
                stderr.seek(0)
                if logdir:
                    with (Path(logdir) / "witness-worker.jsonl").open("a", encoding="utf-8") as log:
                        print(json.dumps({"witness": witness, "stdout": stdout.read(8192).decode(errors="replace"),
                                          "stderr": stderr.read(8192).decode(errors="replace"), "exit": proc.returncode}),
                              file=log)
                if timed_out:
                    cleanup_deadline = time.monotonic() + 0.1
                    while live_group(proc.pid) and time.monotonic() < cleanup_deadline:
                        time.sleep(0.005)
                    if live_group(proc.pid):
                        return Execution('WITNESS_ERROR', 'Process group cleanup failed', duration, True)
                    return Execution('WITNESS_ERROR', 'Process group reached the 5 s hard deadline; no live descendants', duration, True)
                result.seek(0)
                stderr.seek(0)
                try:
                    record = json.loads(result.read(8192))
                    kind, detail = record['verdict'], record['detail']
                    if proc.returncode or kind not in ('PASS', 'FAIL', 'WITNESS_ERROR') or not isinstance(detail, str):
                        raise ValueError('Invalid witness result')
                except (UnicodeError, ValueError, KeyError, TypeError):
                    kind = 'WITNESS_ERROR'
                    detail = f'Invalid witness result, exit {proc.returncode}: {stderr.read(OUTPUT_LIMIT).decode(errors="replace")}'
                return Execution(kind, short(detail), duration, True)


@dataclass
class Review:
    executor: Executor
    states: dict = field(default_factory=dict)
    cache: dict = field(default_factory=dict)

    def supersede(self, claim, authority, reason):
        if not authority.strip() or not reason.strip():
            raise ValueError('Replacement requires authority and reason')
        self.states[claim.id] = {'status': 'SUPERSEDED', 'authority': authority, 'reason': reason}

    def check(self, claim, before, current, *, phase='batch', prime=False, protected_path=None):
        prior = self.states.get(claim.id, {'status': 'UNVERIFIED'})
        result = {'id': claim.id, 'phase': phase, 'executions': 0, 'alerts': [], 'continuations': 0,
                  'state': prior, 'seconds': 0.0, 'model_calls': 0, 'unchanged': True}
        if prior['status'] == 'SUPERSEDED':
            return result
        try:
            hit = prime or changed(before, current, claim.anchors)
            forced = (not hit and phase == 'settle' and prior.get('verdict') in ('FAIL', 'WITNESS_ERROR')
                      and source_digest(current) != prior.get('source_snapshot'))
            if not hit and not forced:
                return result
            version = self.executor.registry.get(claim.witness, {}).get('version')
            signature = tree_digest(current)
            source_snapshot = source_digest(current)
            key = (claim.id, claim.witness, version, signature)
            if not forced and key in self.cache:
                self.states[claim.id] = self.cache[key]
                return {**result, 'state': self.cache[key]}
            execution = self.executor.run(claim.witness, current, protected_path=protected_path)
        except (OSError, RuntimeError, subprocess.SubprocessError) as error:
            execution = Execution('WITNESS_ERROR', short(str(error)))
            key = None
            signature = version = source_snapshot = None
            forced = False
        kind = execution.verdict
        state = {'status': 'VALID' if kind == 'PASS' else 'UNVERIFIED', 'verdict': kind,
                 'reason': None if kind == 'PASS' else 'WITNESS_FAILED' if kind == 'FAIL' else 'WITNESS_ERROR',
                 'snapshot': signature, 'source_snapshot': source_snapshot, 'witness_version': version}
        self.states[claim.id] = state
        if key and kind == 'PASS':
            self.cache[key] = state
        alert = [{'claim': claim.text, 'scope': claim.scope, 'authority': claim.authority, 'detail': execution.detail}] if kind == 'FAIL' else []
        return {**result, 'executions': int(execution.ran), 'alerts': alert, 'forced': forced,
                         'state': state, 'seconds': execution.seconds, 'detail': execution.detail, 'unchanged': execution.unchanged}
