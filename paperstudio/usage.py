"""Local, non-content usage ledger. No prompts, credentials, paper IDs or response IDs."""
from __future__ import annotations

from collections import Counter
from contextlib import nullcontext
from datetime import date, timedelta
import hashlib
import hmac
import os
import re
import sqlite3

from . import core, workspace as w


_TAGS = {
    'catalog': '快速收录', 'study': '论文精读', 'ask': '问读', 'research': '科研助手',
    'cover': '封面绘图', 'expand': '释读扩写', 'test': '服务测试', 'other': '其他',
}
_ALIASES = {'study_deck':'study', 'deep':'study', 'codex':'study', 'summary':'study',
            'lab':'research', 'chat':'ask', 'explain':'expand', 'probe':'test', 'image':'cover'}
_METER = '''CREATE TABLE IF NOT EXISTS token_events (
    fingerprint BLOB PRIMARY KEY, day TEXT NOT NULL, purpose TEXT NOT NULL, model TEXT NOT NULL,
    input_count INTEGER NOT NULL, output_count INTEGER NOT NULL, cached_count INTEGER NOT NULL,
    reasoning_count INTEGER NOT NULL, total INTEGER NOT NULL, scope BLOB
) WITHOUT ROWID'''


def _number(*values, default=0):
    for v in values:
        if isinstance(v, str) and re.fullmatch('[0-9]{1,13}', v):
            v = int(v)
        if type(v) is int and 0 <= v <= 10**12:
            return v
    return default


def _counts(raw, *, cache_detail=False):
    """Use a single final usage block per request, never a running conversation total."""
    if type(raw) is int:
        return 0, 0, 0, 0, _number(raw)
    if not isinstance(raw, dict):
        return (0,)*5
    for key in ('response', 'usage', 'tokenUsage', 'last'):
        if isinstance(raw.get(key), dict):
            raw = raw[key]
    def detail(name, field):
        nested = raw.get(name)
        return nested.get(field) if isinstance(nested, dict) else None
    inp = _number(raw.get('input_tokens'), raw.get('inputTokens'), raw.get('prompt_tokens'))
    out = _number(raw.get('output_tokens'), raw.get('outputTokens'), raw.get('completion_tokens'))
    cached = _number(raw.get('cached_input_tokens'), raw.get('cachedInputTokens'),
                     detail('input_tokens_details','cached_tokens'), detail('prompt_tokens_details','cached_tokens'),
                     raw.get('cached_tokens'), default=None)
    reasoning = _number(raw.get('reasoning_output_tokens'), raw.get('reasoningOutputTokens'),
                        detail('output_tokens_details','reasoning_tokens'), detail('completion_tokens_details','reasoning_tokens'))
    amount = _number(raw.get('total_tokens'), raw.get('totalTokens')) or (inp + out)
    # A few gateways supply only a total or an inconsistent breakdown. Preserve
    # their total, never infer cache hits or add reasoning a second time.
    if inp + out > amount:
        inp = out = 0
    if cached is None or cached > inp:
        cached = None if cache_detail else 0
    return inp, out, cached, min(out, reasoning), amount


def total(usage_dict):
    return _counts(usage_dict)[-1]


def _hash(salt, value):
    return hmac.digest(salt, value.encode('utf8'), hashlib.sha256)[:20]


def _allowed(pid):
    return not w.private(pid) and not (core.LIB / pid / '.standalone').exists()


def _model(value):
    if not isinstance(value, str):return '未标明模型'
    value = value.strip()
    if (not re.fullmatch(r'[\w.+/:@() -]{1,120}', value) or '://' in value or '\\' in value
            or re.search(r'(?i)\b(?:sk-|bearer\b|api[_-]?key\b)|[a-zA-Z0-9_-]{48,}', value)):
        return '未标明模型'
    return value


def initialize(c=None):
    """Call before changing existing study_jobs counts. A legacy baseline has NO date."""
    with nullcontext(c) if c is not None else w.db() as db:
        db.execute('CREATE TABLE IF NOT EXISTS token_meta (id INTEGER PRIMARY KEY, salt BLOB NOT NULL, since TEXT NOT NULL)')
        # Older ledgers used 0 for both missing and explicit zero. Keep the
        # ten-column event format compatible with older installations.
        db.execute('CREATE TABLE IF NOT EXISTS token_cache_zeros (fingerprint BLOB PRIMARY KEY) WITHOUT ROWID')
        row = db.execute('SELECT salt FROM token_meta WHERE id=1').fetchone()
        if row:return row[0]
        db.execute(_METER)
        db.execute('CREATE INDEX IF NOT EXISTS token_day ON token_events(day)')
        db.execute('CREATE INDEX IF NOT EXISTS token_scope ON token_events(scope) WHERE scope IS NOT NULL')
        # The marker and baseline live in the same transaction. No executescript:
        # initialize() may be called in an existing study checkpoint transaction.
        db.execute('INSERT OR IGNORE INTO token_meta VALUES (1,?,?)', (os.urandom(32), date.today().isoformat()))
        salt = db.execute('SELECT salt FROM token_meta WHERE id=1').fetchone()[0]
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='study_jobs' AND type='table'").fetchone():
            for pid, tokens in db.execute('SELECT pid,tokens FROM study_jobs WHERE tokens>0'):
                try:
                    if not _allowed(pid) or not _number(tokens):continue
                except ValueError:continue
                db.execute("INSERT OR IGNORE INTO token_events VALUES (?,'','legacy','',0,0,0,0,?,?)",
                           (_hash(salt, 'old:'+pid), tokens, _hash(salt, 'paper:'+pid)))
        return salt


def forget(pid, c=None):
    """Purge existing scoped contributions when the owner restricts a document."""
    with nullcontext(c) if c is not None else w.db() as db:
        salt = initialize(db)
        scope=_hash(salt,'paper:'+w.ident(pid))
        db.execute('DELETE FROM token_cache_zeros WHERE fingerprint IN (SELECT fingerprint FROM token_events WHERE scope=?)',(scope,))
        db.execute('DELETE FROM token_events WHERE scope=?', (scope,))


def record(purpose, model, usage_dict, *, event_id=None, pid=None, connection=None):
    """Append once; accept native usage or an integer. No token estimates from text length."""
    inp,out,cached,reasoning,amount = _counts(usage_dict,cache_detail=True)
    if not amount:return 0
    try:
        with nullcontext(connection) if connection is not None else w.db() as db:
            if pid is not None and not _allowed(pid):return 0
            salt = initialize(db)
            scope = _hash(salt,'paper:'+pid) if pid is not None else None
            if not event_id and isinstance(usage_dict, dict):
                event_id = usage_dict.get('response_id') or usage_dict.get('id')
            fingerprint = _hash(salt, 'event:'+str(event_id)) if event_id else os.urandom(20)
            tag = _ALIASES.get(purpose, purpose)
            if tag not in _TAGS:tag = 'other'
            saved = db.execute('INSERT OR IGNORE INTO token_events VALUES (?,?,?,?,?,?,?,?,?,?)',
                        (fingerprint,date.today().isoformat(),tag,_model(model),inp,out,cached or 0,reasoning,amount,scope))
            if not saved.rowcount:return 0
            if inp and cached==0:
                db.execute('INSERT OR IGNORE INTO token_cache_zeros VALUES (?)',(fingerprint,))
            return amount
    except (ValueError, TypeError, OSError, sqlite3.Error):
        # A failed statistics write must not turn a successful paid response into a retry.
        return 0


def summary():
    """Return dated counts + anonymous rollups. Keep the undated legacy total separate."""
    today = date.today()
    day = today.isoformat()
    first = (today - timedelta(days=364)).isoformat()
    with w.db() as c:
        initialize(c)
        since = c.execute('SELECT since FROM token_meta WHERE id=1').fetchone()[0]
        lifetime,legacy = c.execute("SELECT coalesce(sum(total),0),coalesce(sum(total) FILTER(WHERE day=''),0) FROM token_events").fetchone()
        days = [dict(r) for r in c.execute('''SELECT day, count(*) AS calls, sum(total) AS total,
            sum(input_count) AS input, sum(output_count) AS output, sum(cached_count) AS cached,
            sum(reasoning_count) AS reasoning,
            sum(CASE WHEN cached_count>0 OR fingerprint IN token_cache_zeros THEN input_count ELSE 0 END) AS cache_input
            FROM token_events WHERE day BETWEEN ? AND ? GROUP BY day ORDER BY day''', (first,day))]
        periods = {}
        for n in (7,30,365):
            start = today-timedelta(days=n-1)
            prev = (start-timedelta(days=n)).isoformat()
            end = start.isoformat()
            rows = c.execute('''SELECT purpose, model, sum(total) FROM token_events
                WHERE day BETWEEN ? AND ? GROUP BY purpose,model''',(end,day))
            by_task,by_model = Counter(),Counter()
            for task,model,value in rows:
                by_task[_TAGS.get(task,'其他')] += value
                by_model[model] += value
            previous = c.execute('SELECT coalesce(sum(total),0) FROM token_events WHERE day>=? AND day<?',(prev,end)).fetchone()[0]
            prior_days = min(n, max(0, (start - date.fromisoformat(since)).days))
            def breakdown(counter):
                return [{'name':name,'total':value} for name,value in counter.most_common(10)]
            periods[str(n)] = dict(purposes=breakdown(by_task), models=breakdown(by_model),
                                   previous=previous, previousDays=prior_days)
    return dict(today=day, since=since, days=days, lifetime=lifetime, legacy=legacy, periods=periods)
