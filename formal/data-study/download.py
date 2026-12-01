"""Fetch frozen original shards and validate against the authors' SHA-512 manifest."""
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

ROOT=Path(__file__).resolve().parent
BASE='https://dataserv.ub.tum.de/public.php/dav/files/m1836976/'


def verified(path, expected):
    return path.is_file() and hashlib.sha512(path.read_bytes()).hexdigest()==expected


def fetch(entry):
    digest,remote=entry.split()
    remote=remote.removeprefix('./')
    target=ROOT/remote
    target.parent.mkdir(parents=True,exist_ok=True)
    with target.with_suffix('.download.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if not verified(target,digest):
            temp=target.with_suffix('.download.part')
            previous=ROOT/'../../candidate-topics/testing/external-check'/target.name
            if 'playwright' in remote and verified(previous,digest):
                shutil.copyfile(previous,temp)
            else:
                subprocess.run(['curl','--retry','2','--retry-all-errors','--max-time','180',
                                '--max-filesize','10000000','-fsSL',BASE+remote,'-o',str(temp)],check=True)
            if not verified(temp,digest):
                raise ValueError(f'author hash mismatch for {remote}')
            os.replace(temp,target)
    print(target.parent.name,target.name,target.stat().st_size,flush=True)

if __name__=='__main__':
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(fetch,(ROOT/'sources.sha512').read_text().splitlines()))
