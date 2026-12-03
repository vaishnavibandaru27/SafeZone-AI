"""Public, non-personal aggregate data from offline OSM and archived benchmark."""
from contextlib import closing
from functools import lru_cache
from pathlib import Path
import json
import math
import sqlite3

from backend.services.infrastructure_service import DB_PATH
from backend.services.route_context import CONTEXT_DB

@lru_cache(maxsize=8)
def _counts(path, table, mtime, size):
    # The table is chosen internally; never supplied by an HTTP caller.
    sql = {'infrastructure': 'SELECT category, COUNT(*) FROM infrastructure GROUP BY category',
           'context': 'SELECT category, COUNT(*) FROM context GROUP BY category'}[table]
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True, timeout=3)) as conn:
        rows = dict(conn.execute(sql))
    return {'status': 'available', 'total': sum(rows.values()), 'categories': rows}


def dataset_summary(path, table):
    try:
        path = Path(path)
        stat = path.stat()
        return _counts(str(path), table, stat.st_mtime_ns, stat.st_size)
    except (OSError, sqlite3.Error):
        return {'status': 'unavailable', 'total': None, 'categories': {}}


def historical_benchmark(path):
    result = {'status': 'unavailable', 'active_for_prediction': False, 'models': []}
    try:
        with Path(path).open(encoding='utf-8') as file:
            data = json.load(file)
        if not isinstance(data, dict): return result
        for item in data.get('models_evaluated', []):
            if item.get('algorithm') not in ('Logistic Regression', 'Decision Tree', 'Random Forest'):
                continue
            vals = {key: item.get(key) for key in ('accuracy', 'precision', 'recall', 'f1_score')}
            if not all(type(v) in (int, float) and math.isfinite(v) and 0 <= v <= 1 for v in vals.values()):
                continue
            result['models'].append({'algorithm': item['algorithm'], **vals})
        if result['models']:
            result['status'] = 'historical_synthetic'
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return result


def public_summary(metrics_path):
    return {'infrastructure': dataset_summary(DB_PATH, 'infrastructure'),
            'route_context': dataset_summary(CONTEXT_DB, 'context'),
            'benchmark': historical_benchmark(metrics_path),
            'method': 'Experimental geospatial MCDA; not a validated crime prediction.'}
