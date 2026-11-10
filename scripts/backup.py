"""Consistent SQLite backup. Restore explicitly to a NEW path, never overwrite."""
import argparse
from contextlib import closing
from datetime import datetime
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parents[1]

def copy_database(source, target):
    source, target = Path(source).resolve(), Path(target).resolve()
    if not source.is_file():
        raise ValueError('Source database does not exist.')
    if target.exists() or source == target:
        raise ValueError('Destination must be a new file; existing data is never overwritten.')
    target.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as src:
        if src.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise ValueError('Source database integrity check failed.')
        with closing(sqlite3.connect(target)) as dst:
            src.backup(dst)
            if dst.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise ValueError('Destination database integrity check failed.')
    return target

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,default=ROOT/'instance'/'buybefore.sqlite')
    parser.add_argument('--output',type=Path,default=ROOT/'backups'/f'buybefore-{datetime.now():%Y%m%d-%H%M%S}.sqlite')
    args=parser.parse_args()
    print(copy_database(args.source,args.output))
