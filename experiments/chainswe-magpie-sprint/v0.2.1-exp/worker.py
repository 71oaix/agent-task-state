import ctypes as c
import errno
from importlib import import_module
import json
import os
from pathlib import Path
import resource
import socket
import subprocess
import sys
import time


def restrict():
    if os.geteuid() != 65534 or not any(line.split() == ['CapEff:', '0000000000000000']
                                      for line in Path('/proc/self/status').read_text().splitlines()):
        raise RuntimeError('Worker privileges were not dropped')
    resource.setrlimit(resource.RLIMIT_FSIZE, (8192, 8192))
    lib = c.CDLL('libseccomp.so.2')
    lib.seccomp_init.restype = c.c_void_p
    lib.seccomp_init.argtypes = [c.c_uint32]
    lib.seccomp_syscall_resolve_name.argtypes = [c.c_char_p]
    lib.seccomp_rule_add.argtypes = [c.c_void_p, c.c_uint32, c.c_int, c.c_uint]
    lib.seccomp_load.argtypes = [c.c_void_p]
    lib.seccomp_release.argtypes = [c.c_void_p]
    ctx = lib.seccomp_init(0x7fff0000)
    if not ctx:
        raise RuntimeError('Cannot initialize seccomp')
    try:
        deny = 0x00050000 | errno.EPERM
        for name in (b'setsid', b'setpgid', b'socket', b'socketpair'):
            syscall = lib.seccomp_syscall_resolve_name(name)
            if syscall < 0 or lib.seccomp_rule_add(ctx, deny, syscall, 0):
                raise RuntimeError(f'Cannot restrict {name!r}')
        if lib.seccomp_load(ctx):
            raise RuntimeError('Cannot activate seccomp')
    finally:
        lib.seccomp_release(ctx)


class WitnessFailure(Exception):
    """The candidate raised or violated an observation inside the trusted probe."""


def describe(error):
    return f"{type(error).__name__}: {error}"


def load(package):
    try:
        module = import_module(package)
    except ModuleNotFoundError as error:
        if (error.name or '').split('.')[0] != package.split('.')[0]:
            raise
        raise WitnessFailure(describe(error)) from error
    except Exception as error:
        raise WitnessFailure(describe(error)) from error
    if str(Path(module.__file__).resolve()).startswith(str(Path(sys.path[0]).resolve()) + os.sep):
        return module
    raise WitnessFailure(f'{package} was absent from the worktree snapshot')


def subject(call, *args, **kwargs):
    try:
        return call(*args, **kwargs)
    except Exception as error:
        raise WitnessFailure(describe(error)) from error


def require(condition, expected):
    if not condition:
        raise WitnessFailure(expected)



def main():
    witness, work, result_fd, *_ = sys.argv[1:]
    try:
        restrict()
        root = Path(work)
        if len(witness) != 64 or any(c not in '0123456789abcdef' for c in witness):
            raise ValueError('Invalid frozen witness ID')
        probe = Path('/tmp/fullchain-witnesses') / (witness + '.py')
        import hashlib
        source = probe.read_bytes()
        if hashlib.sha256(source).hexdigest() != witness:
            raise ValueError('Frozen witness hash mismatch')
        code = compile(source, str(probe), 'exec')
        sys.path.insert(0, str(root))
        try:
            exec(code, {'__name__': '__main__', '__file__': str(probe)})
        except (Exception, SystemExit) as error:
            raise WitnessFailure(describe(error)) from error
        verdict, detail = 'PASS', 'Recorded witness passed'
    except WitnessFailure as error:
        verdict, detail = 'FAIL', str(error)
    except Exception as error:
        verdict, detail = 'WITNESS_ERROR', describe(error)
    with os.fdopen(int(result_fd), 'w', encoding='utf-8') as result:
        json.dump({'verdict': verdict, 'detail': detail.encode()[:2048].decode(errors='ignore')}, result)


if __name__ == '__main__':
    main()
