"""Finish alignment and publication after the two independent indexes are ready."""
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
CACHE=ROOT/'mapping/data/full_mapping'


def ready(filename):
    path=CACHE/filename
    if not path.exists():return False
    try:
        db=sqlite3.connect(f'file:{path}?mode=ro',uri=True,timeout=2)
        if filename=='retrieval.sqlite':row=db.execute('SELECT complete FROM progress WHERE id=1').fetchone()
        else:row=db.execute('SELECT complete FROM progress WHERE id=1').fetchone()
        db.close();return bool(row and row[0])
    except sqlite3.OperationalError:return False


def main():
    last=None
    while True:
        state=(ready('retrieval.sqlite'),ready('compact.sqlite'))
        if state!=last:print(f'Indexes ready: retrieval={state[0]}, compact/ID={state[1]}',flush=True);last=state
        if all(state):break
        time.sleep(20)
    subprocess.run([sys.executable,'-u',str(ROOT/'mapping/full_mapping.py'),'align'],check=True,cwd=ROOT)
    subprocess.run([sys.executable,'-u',str(ROOT/'mapping/publish_full_mapping.py')],check=True,cwd=ROOT)


if __name__=='__main__':main()
