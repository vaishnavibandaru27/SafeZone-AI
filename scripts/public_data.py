"""Package/restore only the two generated public OSM snapshots for deployment."""
import argparse
from contextlib import closing
from pathlib import Path
import shutil
import sqlite3
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / 'datasets/infrastructure/processed'
ARCHIVE = ROOT / 'datasets/public/osm-demo.zip'
SCHEMAS = {
    'infrastructure.db': ('infrastructure', {'id','osm_id','osm_type','category','name','latitude','longitude','opening_hours','emergency','source'}),
    'route_context.db': ('context', {'category','osm_type','osm_id','latitude','longitude','hours'}),
}

def verify(path):
    table, fields = SCHEMAS[path.name]
    if not path.is_file(): raise FileNotFoundError(path)
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as c:
        if c.execute('PRAGMA integrity_check').fetchone()[0] != 'ok': raise ValueError('Database integrity check failed')
        objects = c.execute("SELECT name,type FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall()
        if {n for n,t in objects if t=='table'} != {table,'metadata'} or any(t not in ('table','index') for n,t in objects):
            raise ValueError('Unexpected database objects; do not publish private data')
        if {r[1] for r in c.execute(f'PRAGMA table_info({table})')} != fields: raise ValueError('Unexpected schema')
        if {r[1] for r in c.execute('PRAGMA table_info(metadata)')} != {'key','value'}: raise ValueError('Unexpected metadata schema')
        meta=dict(c.execute('SELECT key,value FROM metadata'))
        source=meta.get('source_file','')
        if not source.startswith('southern-zone-') or not source.endswith('.osm.pbf'): raise ValueError('Unexpected source snapshot')
        count=c.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
        if not count: raise ValueError('Empty dataset')
        print(f'{path.name}: {count:,} records, integrity ok')
        return source

def pack():
    files=[PROCESSED/n for n in SCHEMAS]
    if len({verify(p) for p in files}) != 1: raise ValueError('Snapshot dates differ')
    ARCHIVE.parent.mkdir(parents=True,exist_ok=True)
    tmp=ARCHIVE.with_suffix('.tmp')
    try:
        with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for path in files: z.write(path,path.name)
        if tmp.stat().st_size >= 95*1024**2: raise ValueError('Archive too large for direct GitHub upload; use external approved asset hosting')
        tmp.replace(ARCHIVE)
    finally:
        tmp.unlink(missing_ok=True)
    print('Public OSM archive:', ARCHIVE, ARCHIVE.stat().st_size, 'bytes')

def unpack():
    import tempfile
    PROCESSED.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=PROCESSED) as d:
        with zipfile.ZipFile(ARCHIVE) as z:
            if sorted(z.namelist()) != sorted(SCHEMAS): raise ValueError('Unexpected archive members')
            if sum(x.file_size for x in z.infolist()) > 512*1024**2: raise ValueError('Archive exceeds demo size limit')
            for name in SCHEMAS:
                with z.open(name) as src, (Path(d)/name).open('wb') as dst: shutil.copyfileobj(src,dst)
        if len({verify(Path(d)/name) for name in SCHEMAS}) != 1: raise ValueError('Snapshot dates differ')
        for name in SCHEMAS: (Path(d)/name).replace(PROCESSED/name)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('action',choices=['pack','unpack']); a=p.parse_args(); {'pack':pack,'unpack':unpack}[a.action]()
