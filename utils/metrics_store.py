import os
import json
import time
import sqlite3
from typing import Dict, Any, List

data_dir = os.getenv("DATA_DIR", r"D:\DATA")
METRICS_DIR = os.path.join(data_dir, 'metrics')
os.makedirs(METRICS_DIR, exist_ok=True)
DB_PATH = os.path.join(METRICS_DIR, 'metrics.db')


def _get_conn():
    conn = sqlite3.connect(DB_PATH, timeout=5)
    conn.row_factory = sqlite3.Row
    return conn


def _init_db():
    conn = _get_conn()
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id TEXT,
        ts INTEGER,
        stage TEXT,
        metrics TEXT,
        metadata TEXT
    )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_runs_runid ON runs(run_id)")
    cur.execute("""
    CREATE TABLE IF NOT EXISTS trades (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id TEXT,
        ts INTEGER,
        symbol TEXT,
        strategy TEXT,
        entry_date TEXT,
        exit_date TEXT,
        entry REAL,
        exit REAL,
        pnl REAL,
        qty INTEGER,
        result TEXT,
        metadata TEXT
    )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_trades_runid ON trades(run_id)")
    cur.execute("""
    CREATE TABLE IF NOT EXISTS windows (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id TEXT,
        ts INTEGER,
        strategy TEXT,
        window_start INTEGER,
        window_end INTEGER,
        metrics TEXT,
        metadata TEXT
    )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_windows_runid ON windows(run_id)")
    conn.commit()
    conn.close()


def _migrate_jsonl():
    """Migrate existing JSONL files (if any) into SQLite and keep originals."""
    files = [os.path.join(METRICS_DIR, f) for f in os.listdir(METRICS_DIR) if f.endswith('.jsonl')]
    if not files:
        return
    conn = _get_conn(); cur = conn.cursor()
    for p in files:
        try:
            with open(p, 'r', encoding='utf8') as f:
                for line in f:
                    try:
                        rec = json.loads(line)
                        cur.execute('INSERT INTO runs (run_id, ts, stage, metrics, metadata) VALUES (?,?,?,?,?)',
                                    (rec.get('run_id'), int(rec.get('ts', time.time())), rec.get('stage'), json.dumps(rec.get('metrics', {})), json.dumps(rec.get('metadata', {}))))
                    except Exception:
                        continue
        except Exception:
            continue
    conn.commit(); conn.close()


_init_db()
_migrate_jsonl()


def log_run(run_id: str, stage: str, metrics: Dict[str, Any], metadata: Dict[str, Any] = None):
    """Log a run into SQLite. Keeps same signature as previous JSONL API."""
    conn = _get_conn(); cur = conn.cursor()
    ts = int(time.time())
    cur.execute('INSERT INTO runs (run_id, ts, stage, metrics, metadata) VALUES (?,?,?,?,?)',
                (run_id, ts, stage, json.dumps(metrics or {}), json.dumps(metadata or {})))
    conn.commit(); conn.close()


def log_trade(run_id: str, trade: Dict[str, Any]):
    """Log a trade row to the trades table.

    trade: dict with keys: symbol,strategy,entry_date,exit_date,entry,exit,pnl,qty,result,metadata(optional)
    """
    conn = _get_conn(); cur = conn.cursor()
    ts = int(time.time())
    cur.execute('INSERT INTO trades (run_id, ts, symbol, strategy, entry_date, exit_date, entry, exit, pnl, qty, result, metadata) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                (run_id, ts, trade.get('symbol'), trade.get('strategy'), trade.get('entry_date'), trade.get('exit_date'), trade.get('entry'), trade.get('exit'), trade.get('pnl'), trade.get('qty'), trade.get('result'), json.dumps(trade.get('metadata', {}))))
    conn.commit(); conn.close()


def log_window(run_id: str, strategy: str, window_start: int, window_end: int, metrics: Dict[str, Any], metadata: Dict[str, Any] = None):
    conn = _get_conn(); cur = conn.cursor()
    ts = int(time.time())
    cur.execute('INSERT INTO windows (run_id, ts, strategy, window_start, window_end, metrics, metadata) VALUES (?,?,?,?,?,?,?)',
                (run_id, ts, strategy, int(window_start), int(window_end), json.dumps(metrics or {}), json.dumps(metadata or {})))
    conn.commit(); conn.close()


def list_runs(limit: int = 50) -> List[Dict[str, Any]]:
    """Return latest record per run_id, ordered by ts desc."""
    conn = _get_conn(); cur = conn.cursor()
    q = """
    SELECT r1.run_id, r1.ts, r1.stage, r1.metrics, r1.metadata
    FROM runs r1
    JOIN (
        SELECT run_id, MAX(ts) as maxts FROM runs GROUP BY run_id
    ) r2 ON r1.run_id = r2.run_id AND r1.ts = r2.maxts
    ORDER BY r1.ts DESC
    LIMIT ?
    """
    cur.execute(q, (limit,))
    rows = cur.fetchall(); conn.close()
    out = []
    for r in rows:
        try:
            last = {
                'run_id': r['run_id'], 'ts': r['ts'], 'stage': r['stage'],
                'metrics': json.loads(r['metrics'] or '{}'), 'metadata': json.loads(r['metadata'] or '{}')
            }
            out.append({'path': DB_PATH, 'last': last})
        except Exception:
            continue
    return out


def list_trades(limit: int = 100, symbol: str = None, strategy: str = None) -> List[Dict[str, Any]]:
    conn = _get_conn(); cur = conn.cursor()
    q = 'SELECT run_id, ts, symbol, strategy, entry_date, exit_date, entry, exit, pnl, qty, result, metadata FROM trades '
    params = []
    conds = []
    if symbol:
        conds.append('symbol = ?'); params.append(symbol)
    if strategy:
        conds.append('strategy = ?'); params.append(strategy)
    if conds:
        q += 'WHERE ' + ' AND '.join(conds) + ' '
    q += 'ORDER BY ts DESC LIMIT ?'
    params.append(limit)
    cur.execute(q, tuple(params))
    rows = cur.fetchall(); conn.close()
    out = []
    for r in rows:
        try:
            out.append({'run_id': r['run_id'], 'ts': r['ts'], 'symbol': r['symbol'], 'strategy': r['strategy'],
                        'entry_date': r['entry_date'], 'exit_date': r['exit_date'], 'entry': r['entry'],
                        'exit': r['exit'], 'pnl': r['pnl'], 'qty': r['qty'], 'result': r['result'],
                        'metadata': json.loads(r['metadata'] or '{}')})
        except Exception:
            continue
    return out


def count_trades(symbol: str = None, strategy: str = None) -> int:
    conn = _get_conn(); cur = conn.cursor()
    q = 'SELECT COUNT(*) FROM trades '
    params = []
    conds = []
    if symbol:
        conds.append('symbol = ?'); params.append(symbol)
    if strategy:
        conds.append('strategy = ?'); params.append(strategy)
    if conds:
        q += 'WHERE ' + ' AND '.join(conds)
    cur.execute(q, tuple(params))
    c = cur.fetchone()[0]
    conn.close()
    return int(c)


def list_windows(limit: int = 100, strategy: str = None) -> List[Dict[str, Any]]:
    conn = _get_conn(); cur = conn.cursor()
    q = 'SELECT run_id, ts, strategy, window_start, window_end, metrics, metadata FROM windows '
    params = []
    if strategy:
        q += 'WHERE strategy = ? '
        params.append(strategy)
    q += 'ORDER BY ts DESC LIMIT ?'
    params.append(limit)
    cur.execute(q, tuple(params))
    rows = cur.fetchall(); conn.close()
    out = []
    for r in rows:
        try:
            out.append({'run_id': r['run_id'], 'ts': r['ts'], 'strategy': r['strategy'],
                        'window_start': r['window_start'], 'window_end': r['window_end'],
                        'metrics': json.loads(r['metrics'] or '{}'), 'metadata': json.loads(r['metadata'] or '{}')})
        except Exception:
            continue
    return out


def count_windows(strategy: str = None) -> int:
    conn = _get_conn(); cur = conn.cursor()
    q = 'SELECT COUNT(*) FROM windows '
    params = []
    if strategy:
        q += 'WHERE strategy = ? '
        params.append(strategy)
    cur.execute(q, tuple(params))
    c = cur.fetchone()[0]
    conn.close()
    return int(c)


def cleanup(retention_days: int = 90, dry_run: bool = True) -> dict:
    """Delete rows older than retention_days (based on ts) from runs, trades, windows.
    If dry_run=True, only return counts that would be deleted.
    Returns dict with counts and deleted flags.
    """
    import time
    cutoff = int(time.time()) - int(retention_days) * 86400
    conn = _get_conn(); cur = conn.cursor()
    out = {}
    for tbl in ('runs','trades','windows'):
        q = f'SELECT COUNT(*) FROM {tbl} WHERE ts < ?'
        cur.execute(q, (cutoff,))
        cnt = cur.fetchone()[0]
        out[f'{tbl}_to_delete'] = int(cnt)
        if not dry_run and cnt > 0:
            cur.execute(f'DELETE FROM {tbl} WHERE ts < ?', (cutoff,))
    if not dry_run:
        conn.commit()
        try:
            cur.execute('VACUUM')
        except Exception:
            pass
    conn.close()
    out['dry_run'] = bool(dry_run)
    out['cutoff'] = cutoff
    return out


def aggregate(metric_key: str = 'sharpe', top_n: int = 10) -> List[Dict[str, Any]]:
    """Return top runs sorted by a metric (from latest record per run)."""
    runs = list_runs(limit=1000)
    candidates = []
    for r in runs:
        rec = r['last']
        val = rec.get('metrics', {}).get(metric_key)
        if val is None:
            continue
        candidates.append((val, rec))
    candidates.sort(key=lambda x: x[0], reverse=True)
    return [c[1] for c in candidates[:top_n]]
