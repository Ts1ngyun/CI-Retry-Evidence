"""Fetch or repair frozen files; continue partial transfers only after retaining the known digest."""
import hashlib
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT=Path(__file__).resolve().parent

def valid(path,digest):
    return path.exists() and hashlib.sha512(path.read_bytes()).hexdigest()==digest

def fetch(entry):
    digest,name=entry.split()
    p=ROOT/name
    if not valid(p,digest):
        p.parent.mkdir(parents=True,exist_ok=True)
        tmp=p.with_suffix('.part')
        target='https://dataserv.ub.tum.de/public.php/dav/files/m1836976/'+name.removeprefix('./')
        for attempt in range(5):
            if valid(tmp,digest):
                os.replace(tmp,p)
                break
            code=subprocess.run(['curl','-C','-','--max-time','220','--max-filesize','10000000',
                                 '-fsSL',target,'-o',str(tmp)]).returncode
            if valid(tmp,digest):
                os.replace(tmp,p)
                break
            # A completed but inconsistent file, or an invalid resume offset, needs fresh bytes.
            if code in (0,22,33,36):
                tmp.unlink(missing_ok=True)
        if not valid(p,digest):
            raise RuntimeError(f'{name}: official SHA-512 could not be restored after five attempts')
    print(name,p.stat().st_size,flush=True)

if __name__=='__main__':
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(fetch,(ROOT/'sources.sha512').read_text().splitlines()))
