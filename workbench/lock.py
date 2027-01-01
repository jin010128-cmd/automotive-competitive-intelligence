"""OS-released launcher lock to prevent two supported server processes per workspace."""
from contextlib import contextmanager
from pathlib import Path
import os
@contextmanager
def workspace_lock(home:Path):
    home=Path(home).expanduser().resolve();home.mkdir(parents=True,exist_ok=True,mode=0o700)
    with (home/'server.lock').open('a+b') as f:
        f.seek(0,os.SEEK_END)
        if f.tell()==0:f.write(b'1');f.flush()
        f.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError('This workspace is already open in another server process') from exc
        try:yield
        finally:
            f.seek(0)
            if os.name=='nt':msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(f.fileno(),fcntl.LOCK_UN)
