"""Explicit, project-local backup/reset/restore. Never imported by app startup.

Stop the app and simulator before --reset or --restore so photos and CSVs remain
consistent with the SQLite snapshot. --dry-run (the default) changes nothing.
"""
import argparse
import csv
import json
import shutil
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from services.database import ROOT, DB_PATH, UPLOAD_DIR, init_db, seed_bins, ClosingConnection
from python_simulation.config import CSV_FILE

CSV_COLUMNS=['Timestamp','Distance','FillPercent','Status','Alert']
CONFIRMATION='RESET-PROJECT-LOCAL-DATA'


def local_paths(db=DB_PATH, uploads=UPLOAD_DIR, telemetry=CSV_FILE, root=ROOT):
    root=Path(root).resolve()
    paths={name:Path(value).resolve() for name,value in [('database',db),('uploads',uploads),('telemetry',telemetry)]}
    for name,value in paths.items():
        if not value.is_relative_to(root) or value==root:
            raise ValueError(f'{name} must be inside this project: {root}')
    if paths['uploads'] != root/'data'/'uploads' or paths['telemetry'] != root/'data'/'bin_telemetry_log.csv':
        raise ValueError('Only the project data/uploads folder and configured telemetry CSV may be reset.')
    for path in paths['uploads'].rglob('*') if paths['uploads'].exists() else []:
        if path.is_symlink() or not path.resolve().is_relative_to(paths['uploads']):
            raise ValueError('Linked uploads must be reviewed before a reset.')
    return paths


def preview(**kwargs):
    paths=local_paths(**kwargs); counts={}
    if paths['database'].exists():
        with sqlite3.connect(paths['database'].as_uri()+'?mode=ro',uri=True,factory=ClosingConnection) as con:
            for (table,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
                counts[table]=con.execute('SELECT COUNT(*) FROM "'+table.replace('"','""')+'"').fetchone()[0]
    return {'paths':{k:str(v) for k,v in paths.items()},'records':counts,
            'upload_files':sum(p.is_file() for p in paths['uploads'].rglob('*')) if paths['uploads'].exists() else 0,
            'telemetry_bytes':paths['telemetry'].stat().st_size if paths['telemetry'].exists() else 0}


def backup(*, backup_root=None, **kwargs):
    paths=local_paths(**kwargs); root=Path(kwargs.get('root',ROOT)).resolve()
    base=Path(backup_root or root/'backups').resolve()
    if not base.is_relative_to(root) or base.is_relative_to(paths['uploads']):
        raise ValueError('Backups must stay in the project and outside uploads.')
    target=base/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8])
    target.mkdir(parents=True,exist_ok=False)
    manifest=preview(**kwargs)
    if paths['database'].exists():
        source=sqlite3.connect(paths['database'],factory=ClosingConnection); destination=sqlite3.connect(target/'campus_wastewise.db',factory=ClosingConnection)
        try: source.backup(destination)
        finally: source.close();destination.close()
        with sqlite3.connect(target/'campus_wastewise.db',factory=ClosingConnection) as con:
            if con.execute('PRAGMA integrity_check').fetchone()[0]!='ok': raise RuntimeError('Backup integrity check failed.')
    if paths['uploads'].exists(): shutil.copytree(paths['uploads'],target/'uploads')
    if paths['telemetry'].exists(): shutil.copy2(paths['telemetry'],target/'bin_telemetry_log.csv')
    manifest['created_at']=datetime.now(timezone.utc).isoformat();manifest['complete']=True
    (target/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    return target


def reset_data(**kwargs):
    paths=local_paths(**kwargs)
    target=backup(**kwargs)  # A failed backup prevents any deletion.
    init_db(paths['database'])
    con=sqlite3.connect(paths['database'],factory=ClosingConnection)
    try:
        con.execute('PRAGMA foreign_keys=OFF')
        with con:
            tables=[r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
            for table in tables: con.execute('DELETE FROM "'+table.replace('"','""')+'"')
            con.execute("INSERT INTO app_meta(key,value) VALUES('session_epoch',?)",(uuid.uuid4().hex,))
            seed_bins(con)
            con.execute("UPDATE bins SET fill_percentage=0,data_source='Illustrative presentation configuration'")
            if con.execute('PRAGMA foreign_key_check').fetchall(): raise RuntimeError('Reset has invalid references.')
    finally: con.close()
    # Verified literal project-local targets; never delete the project root.
    if paths['uploads'].exists(): shutil.rmtree(paths['uploads'])
    for kind in ('complaints','resolutions'): (paths['uploads']/kind).mkdir(parents=True,exist_ok=True)
    with paths['telemetry'].open('w',newline='',encoding='utf-8') as file: csv.writer(file).writerow(CSV_COLUMNS)
    return target


def restore_data(source, **kwargs):
    paths=local_paths(**kwargs);root=Path(kwargs.get('root',ROOT)).resolve();source=Path(source).resolve()
    if not source.is_relative_to(root/'backups'): raise ValueError('Choose a backup from this project backups folder.')
    manifest=json.loads((source/'manifest.json').read_text(encoding='utf-8'))
    if not manifest.get('complete') or not (source/'campus_wastewise.db').is_file(): raise ValueError('Incomplete backup.')
    with sqlite3.connect((source/'campus_wastewise.db').as_uri()+'?mode=ro',uri=True,factory=ClosingConnection) as con:
        if con.execute('PRAGMA integrity_check').fetchone()[0]!='ok': raise ValueError('Backup failed its integrity check.')
    safety=backup(**kwargs)
    with sqlite3.connect(source/'campus_wastewise.db',factory=ClosingConnection) as src, sqlite3.connect(paths['database'],factory=ClosingConnection) as dst: src.backup(dst)
    init_db(paths['database'])
    with sqlite3.connect(paths['database'],factory=ClosingConnection) as con:
        con.execute("INSERT OR REPLACE INTO app_meta(key,value) VALUES('session_epoch',?)",(uuid.uuid4().hex,))
    if paths['uploads'].exists(): shutil.rmtree(paths['uploads'])
    if (source/'uploads').exists(): shutil.copytree(source/'uploads',paths['uploads'])
    else: paths['uploads'].mkdir(parents=True)
    if (source/'bin_telemetry_log.csv').exists(): shutil.copy2(source/'bin_telemetry_log.csv',paths['telemetry'])
    else:
        with paths['telemetry'].open('w',newline='',encoding='utf-8') as file: csv.writer(file).writerow(CSV_COLUMNS)
    return safety


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--dry-run',action='store_true');group.add_argument('--reset',action='store_true')
    group.add_argument('--backup',action='store_true');group.add_argument('--restore',type=Path)
    parser.add_argument('--confirm',default='')
    args=parser.parse_args()
    print(json.dumps(preview(),indent=2))
    if args.reset or args.restore:
        if args.confirm!=CONFIRMATION: parser.error(f'Explicit confirmation required: --confirm {CONFIRMATION}')
        result=restore_data(args.restore) if args.restore else reset_data()
        print('Pre-operation backup:',result)
    elif args.backup: print('Backup:',backup())
    else: print('Preview only. Nothing changed. Stop app and simulator before a reset or restore.')


if __name__=='__main__': main()
