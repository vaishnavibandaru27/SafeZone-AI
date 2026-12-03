"""Build offline WorldPop neighbourhood lookup from SafeZone context coverage.
Run with .venv_geo Python from the women_safety_v2 project root.
Only reads the source GeoTIFF and context DB; atomically writes population.db.
"""
import argparse
import json
import math
from pathlib import Path
import sqlite3
from contextlib import closing
import tempfile

import numpy as np
import rasterio
from rasterio.windows import Window, from_bounds

SOURCE = 'ind_pop_2025_CN_100m_R2025A_v1.tif'
MAX_CELLS = 5_000_000


def grid_stats(d, r0, c0, height, width):
    """Read two-pixel halo; preserve nodata as missing (not zero)."""
    a = d.read(1, window=Window(c0-2, r0-2, width+4, height+4),
               boundless=True, masked=True)
    data = np.asarray(a.data, dtype=np.float64)
    valid = ~np.ma.getmaskarray(a) & np.isfinite(data) & (data >= 0)
    def total5(values):
        integ = np.pad(values, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
        return integ[5:, 5:] - integ[:-5, 5:] - integ[5:, :-5] + integ[:-5, :-5]
    counts = total5(valid.astype(np.int32))
    totals = np.maximum(0, total5(np.where(valid, data, 0.0)))
    return totals, counts


def build(root):
    raw = root / 'datasets/environment/raw' / SOURCE
    context = root / 'datasets/infrastructure/processed/route_context.db'
    out = root / 'datasets/environment/processed/population.db'
    if not raw.is_file():
        raise FileNotFoundError(raw)
    if not context.is_file():
        raise FileNotFoundError(context)
    with closing(sqlite3.connect(context.resolve().as_uri()+'?mode=ro', uri=True)) as conn:
        meta = dict(conn.execute('SELECT key,value FROM metadata'))
    regions = json.loads(meta.get('coverage_regions', '[]'))
    if not isinstance(regions, list) or not regions:
        raise ValueError('No coverage_regions found in route_context.db; no region assumed.')
    out.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(raw) as d:
        t = d.transform
        if d.crs is None or d.crs.to_epsg() != 4326 or d.count != 1 or t.b != 0 or t.d != 0 or t.a <= 0 or t.e >= 0:
            raise ValueError('Expected a single-band north-up EPSG:4326 population raster.')
        if not all(math.isclose(abs(v), 1/1200, rel_tol=0.01) for v in d.res):
            raise ValueError(f'Unexpected resolution: {d.res}')
        if d.nodata is None and all(x.name == 'all_valid' for x in d.mask_flag_enums[0]):
            raise ValueError('Expected explicit missing-data metadata.')
        windows = []
        for region in regions:
            s,n,w,e = map(float, region)
            if not all(map(math.isfinite, (s,n,w,e))) or not (-90<=s<n<=90 and -180<=w<e<=180):
                raise ValueError(f'Invalid region {region}')
            win = from_bounds(w,s,e,n,t)
            r0,c0 = max(0,math.floor(win.row_off)),max(0,math.floor(win.col_off))
            r1,c1 = min(d.height,math.ceil(win.row_off+win.height)),min(d.width,math.ceil(win.col_off+win.width))
            if r0>=r1 or c0>=c1:
                raise ValueError(f'Region outside raster: {region}')
            windows.append((r0,c0,r1,c1))
        total = sum((r1-r0)*(c1-c0) for r0,c0,r1,c1 in windows)
        if total > MAX_CELLS:
            raise ValueError(f'{total:,} requested cells exceed {MAX_CELLS:,} limit. Review coverage regions.')
        print('Source:', raw.name, '\nCRS:', d.crs, '\nResolution:', d.res, '\nNoData:', d.nodata)
        print('Coverage regions (south, north, west, east):', regions)
        print('Requested centre cells:', total)
        with tempfile.TemporaryDirectory(dir=out.parent) as td:
            tmp = Path(td)/'population.db'
            with closing(sqlite3.connect(tmp)) as conn:
                conn.executescript('''CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE population(row INTEGER, col INTEGER, people REAL, valid_pixels INTEGER NOT NULL CHECK(valid_pixels BETWEEN 0 AND 25), PRIMARY KEY(row,col)) WITHOUT ROWID;''')
                metadata = {'schema':'1','source_file':raw.name,'reference_year':'2025','crs':'EPSG:4326','transform':json.dumps(list(t)[:6]),'width':str(d.width),'height':str(d.height),'coverage_regions':json.dumps(regions),'window_pixels':'5','units':'estimated people in valid pixels','source_url':'https://data.worldpop.org/GIS/Population/Global_2015_2030/R2025A/2025/IND/v1/100m/constrained/'+SOURCE}
                conn.executemany('INSERT INTO metadata VALUES (?,?)', metadata.items())
                for i,(r0,c0,r1,c1) in enumerate(windows,1):
                    for r in range(r0,r1,128):
                        h=min(128,r1-r); width=c1-c0
                        sums, counts = grid_stats(d,r,c0,h,width)
                        conn.executemany('INSERT OR IGNORE INTO population VALUES (?,?,?,?)', ((r+j,c0+k,float(sums[j,k]) if counts[j,k] else None,int(counts[j,k])) for j in range(h) for k in range(width)))
                    print(f'Region {i}/{len(windows)} processed.')
                conn.commit()
                if conn.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                    raise RuntimeError('SQLite integrity check failed')
                print('Stored cells:',conn.execute('SELECT COUNT(*) FROM population').fetchone()[0])
                for name,lat,lon in [('Chennai',13.06184,80.25449),('Rajahmundry',16.956516,81.816017)]:
                    r,c = d.index(lon,lat)
                    rec=conn.execute('SELECT people,valid_pixels FROM population WHERE row=? AND col=?',(r,c)).fetchone()
                    print(name,':',rec if rec is not None else 'Outside extracted coverage')
            tmp.replace(out)
    print('Database:',out)
    print('Size (MiB):',round(out.stat().st_size/1024**2,2))


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project',type=Path,default=Path.cwd())
    args=parser.parse_args()
    build(args.project.resolve())
