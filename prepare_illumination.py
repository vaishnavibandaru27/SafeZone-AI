"""Prepare offline VIIRS 2024 regional lookup. Run from SafeZone project root.
Requires Rasterio and NumPy in the geographic processing environment only.
Keeps source gzip files unchanged and writes illumination.db atomically.
"""
import argparse
from contextlib import closing
import gzip
import json
import math
from pathlib import Path
import shutil
import sqlite3
import tempfile

import numpy as np
import rasterio
from rasterio.windows import Window, from_bounds

PREFIX = 'VNL_npp_2024_global_vcmslcfg_v2_c202502261200'
RAD = PREFIX + '.average_masked.dat.tif.gz'
COV = PREFIX + '.cf_cvg.dat.tif.gz'
MAX_CELLS = 1_000_000


def unpack(src, folder):
    target = folder / src.stem
    print('Extracting:', src.name, flush=True)
    with gzip.open(src, 'rb') as a, target.open('wb') as b:
        shutil.copyfileobj(a, b, 8 * 1024 * 1024)
    return target


def validate(d):
    t = d.transform
    if d.count != 1 or not d.crs or d.crs.to_epsg() != 4326 or t.b != 0 or t.d != 0 or t.a <= 0 or t.e >= 0:
        raise ValueError('Expected single-band north-up EPSG:4326 raster.')
    if not all(math.isclose(abs(v), 1/240, rel_tol=.01) for v in d.res):
        raise ValueError(f'Unexpected raster resolution: {d.res}')


def build(root):
    raw = root / 'datasets/environment/raw/viirs'
    context = root / 'datasets/infrastructure/processed/route_context.db'
    out = root / 'datasets/environment/processed/illumination.db'
    for p in (raw / RAD, raw / COV, context):
        if not p.is_file():
            raise FileNotFoundError(f'Required file missing: {p}')
    with closing(sqlite3.connect(context.resolve().as_uri()+'?mode=ro', uri=True)) as c:
        meta = dict(c.execute('SELECT key,value FROM metadata'))
    regions = json.loads(meta.get('coverage_regions', '[]'))
    if not isinstance(regions, list) or not regions:
        raise ValueError('No route-context coverage regions found.')
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='viirs_', dir=out.parent) as td:
        temp = Path(td)
        rad_path, cov_path = unpack(raw/RAD, temp), unpack(raw/COV, temp)
        with rasterio.open(rad_path) as rad, rasterio.open(cov_path) as cov:
            validate(rad); validate(cov)
            if rad.crs != cov.crs or rad.shape != cov.shape or not rad.transform.almost_equals(cov.transform, precision=1e-9):
                raise ValueError('Radiance and coverage raster grids do not align.')
            print('CRS:', rad.crs, 'Resolution:', rad.res, 'Dimensions:', rad.shape, flush=True)
            print('Radiance NoData:', rad.nodata, 'Coverage NoData:', cov.nodata, flush=True)
            windows = []
            for region in regions:
                s,n,w,e = map(float,region)
                if not all(map(math.isfinite,(s,n,w,e))) or not (-90<=s<n<=90 and -180<=w<e<=180):
                    raise ValueError(f'Invalid region: {region}')
                if not (rad.bounds.left <= w < e <= rad.bounds.right and rad.bounds.bottom <= s < n <= rad.bounds.top):
                    raise ValueError(f'Region outside raster: {region}')
                win = from_bounds(w,s,e,n,rad.transform)
                r0,c0 = max(0,math.floor(win.row_off)),max(0,math.floor(win.col_off))
                r1,c1 = min(rad.height,math.ceil(win.row_off+win.height)),min(rad.width,math.ceil(win.col_off+win.width))
                windows.append((r0,c0,r1,c1))
            total = sum((r1-r0)*(c1-c0) for r0,c0,r1,c1 in windows)
            if not 0 < total <= MAX_CELLS:
                raise ValueError(f'Unexpected regional cell count: {total}')
            print('Requested cells:',total,'Coverage regions:',regions,flush=True)
            tmp = temp / 'illumination.db'
            with closing(sqlite3.connect(tmp)) as c:
                c.executescript('''CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
                CREATE TABLE illumination(row INTEGER NOT NULL,col INTEGER NOT NULL,radiance REAL,cloud_free_count INTEGER CHECK(cloud_free_count>=0),PRIMARY KEY(row,col)) WITHOUT ROWID;''')
                metadata = {'schema':'1','reference_year':'2024','radiance_source':RAD,'coverage_source':COV,'crs':'EPSG:4326','transform':json.dumps(list(rad.transform)[:6]),'width':str(rad.width),'height':str(rad.height),'coverage_regions':json.dumps(regions),'radiance_units':'nW/cm^2/sr','coverage_units':'cloud-free observations','source_url':'https://eogdata.mines.edu/products/vnl/','method':'native raster cell; no interpolation; null denotes missing; positive cloud-free count required for usable observation'}
                c.executemany('INSERT INTO metadata VALUES (?,?)', metadata.items())
                for i,(r0,c0,r1,c1) in enumerate(windows,1):
                    for r in range(r0,r1,128):
                        h,w = min(128,r1-r),c1-c0
                        window=Window(c0,r,w,h)
                        a,b = rad.read(1,window=window,masked=True),cov.read(1,window=window,masked=True)
                        av,bv = np.asarray(a.data,dtype=np.float64),np.asarray(b.data,dtype=np.float64)
                        am = ~np.ma.getmaskarray(a) & np.isfinite(av)
                        bm = ~np.ma.getmaskarray(b) & np.isfinite(bv) & (bv>=0) & (bv<=2**31-1) & (bv==np.floor(bv))
                        c.executemany('INSERT OR IGNORE INTO illumination VALUES (?,?,?,?)', ((r+j,c0+k,float(av[j,k]) if am[j,k] else None,int(bv[j,k]) if bm[j,k] else None) for j in range(h) for k in range(w)))
                    print(f'Region {i}/{len(windows)} processed.',flush=True)
                c.commit()
                if c.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                    raise RuntimeError('SQLite integrity check failed.')
                print('Stored cells:',c.execute('SELECT COUNT(*) FROM illumination').fetchone()[0])
                print('Cells with radiance and positive coverage:',c.execute('SELECT COUNT(*) FROM illumination WHERE radiance IS NOT NULL AND cloud_free_count>0').fetchone()[0])
                for name,lat,lon in [('Chennai',13.06184,80.25449),('Rajahmundry',16.956516,81.816017)]:
                    r,col=rad.index(lon,lat)
                    cell=c.execute('SELECT radiance,cloud_free_count FROM illumination WHERE row=? AND col=?',(r,col)).fetchone()
                    print(name,':',cell if cell is not None else 'Outside extracted regions',flush=True)
            # Close raster readers and SQLite before moving/deleting files on Windows.
        tmp.replace(out)
    print('Database:',out)
    print('Size (MiB):',round(out.stat().st_size/1024**2,2))
    print('Raw archives preserved. Temporary expanded rasters removed. No scoring changes.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project',type=Path,default=Path.cwd())
    args=parser.parse_args()
    build(args.project.resolve())
