"""Local-only active reading durations. Never record prompts, URLs, quotations or input events."""
from __future__ import annotations
import contextlib,datetime as dt,sqlite3,time,uuid,collections
from . import core,workspace as w,storage,fastpath

CATEGORIES={'read':'论文精读','pdf':'原文','doc':'资料','concept':'概念与图表','course':'课件','ask':'问读','notes':'笔记','lab':'实验','write':'写作','web':'文献浏览','private':'私人学习'}
SCHEMA='''CREATE TABLE IF NOT EXISTS activity36(day TEXT,begin INTEGER PRIMARY KEY,stop INTEGER NOT NULL,kind TEXT NOT NULL,pid TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS activity36_day ON activity36(day,pid,kind);
CREATE TABLE IF NOT EXISTS activity_policy36(id INTEGER PRIMARY KEY CHECK(id=1),enabled INTEGER,idle INTEGER,epoch TEXT NOT NULL);
INSERT OR IGNORE INTO activity_policy36 VALUES(1,NULL,5,lower(hex(randomblob(16))));'''
RESTORE_TABLES=[('activity36',5),('activity_policy36',4)]


def policy(c):
    row=c.execute('SELECT enabled,idle,epoch FROM activity_policy36 WHERE id=1').fetchone()
    return dict(enabled=bool(row[0]),chosen=row[0]!=None,idle=row[1],epoch=row[2],library=storage.library_id())


def _split(a,b):
    while a<b:
        day=dt.datetime.fromtimestamp(a/1000).date()
        tomorrow=dt.datetime.combine(day+dt.timedelta(days=1),dt.time())
        end=min(b,int(tomorrow.timestamp()*1000))
        if end<=a:raise ValueError('系统日期无效')
        yield day.isoformat(),a,end
        a=end


def _add(c,kind,pid,a,b):
    # Subtract previously recorded coverage first. Retries and two visible windows
    # cannot count a single millisecond twice. Coalesce only contiguous equal spans.
    for day,start,end in _split(a,b):
        cursor=start
        taken=c.execute('SELECT begin,stop FROM activity36 WHERE day=? AND stop>? AND begin<? ORDER BY begin',(day,start,end)).fetchall()
        for left,right in [*taken,(end,end)]:
            if left>cursor:
                if not c.execute('UPDATE activity36 SET stop=? WHERE day=? AND stop=? AND kind=? AND pid=?',(left,day,cursor,kind,pid)).rowcount:
                    c.execute('INSERT INTO activity36 VALUES(?,?,?,?,?)',(day,cursor,left,kind,pid))
            cursor=max(right,cursor)


def _summary(c,d):
    today=dt.date.today();date=d.get('day');year=int(d.get('year') or 0)
    if date:date=dt.date.fromisoformat(date).isoformat()
    if year and not 1970<=year<=today.year:raise ValueError('年份无效')
    start,end=(str(year)+'-01-01',str(year)+'-12-31') if year else ((today-dt.timedelta(days=364)).isoformat(),today.isoformat())
    totals=collections.defaultdict(int);days=collections.defaultdict(dict);per=collections.defaultdict(int);details=[];private={}
    for day,category,pid,ms in c.execute('SELECT day,kind,pid,sum(stop-begin) FROM activity36 GROUP BY day,kind,pid ORDER BY day'):
        if pid:
            if pid not in private:private[pid]=w.private(pid) or (core.LIB/pid/'.standalone').exists() or not (core.LIB/pid/'ingestion.json').is_file()
            if private[pid]:category,pid='private',''
        totals[day]+=ms
        if pid:per[pid]+=ms
        if start<=day<=end or d.get('action')=='export':days[day][category]=days[day].get(category,0)+ms
        if date==day and category!='private':details.append(dict(kind=category,paper=pid,ms=ms))
    streak=0;cursor=today if today.isoformat() in totals else today-dt.timedelta(days=1)
    while cursor.isoformat() in totals:streak+=1;cursor-=dt.timedelta(days=1)
    week=(today-dt.timedelta(days=today.weekday())).isoformat()
    return dict(**policy(c),today=today.isoformat(),start=start,end=end,years=sorted({today.year,*[int(k[:4]) for k in totals]},reverse=True),days=dict(days),week=sum(t for day,t in totals.items() if day>=week),total=sum(totals.values()),streak=streak,per_paper=dict(per),categories=CATEGORIES,details=details)


def handle(d):
    op=d.get('action','status')
    if op in ('status','summary','export'):
        with fastpath.read() as c:return policy(c) if op=='status' else _summary(c,d)
    with w.db() as c:
        c.execute('BEGIN IMMEDIATE');p=policy(c)
        if op=='set':
            idle=d.get('idle',p['idle']);enabled=d.get('enabled',p['enabled'])
            if type(idle)!=int or not 1<=idle<=30 or type(enabled)!=bool:raise ValueError('静读时限为1至30分钟')
            c.execute('UPDATE activity_policy36 SET enabled=?,idle=?,epoch=? WHERE id=1',(int(enabled),idle,uuid.uuid4().hex))
        elif op=='clear' and d.get('confirm') is True:
            c.execute('DELETE FROM activity36');c.execute('UPDATE activity_policy36 SET epoch=? WHERE id=1',(uuid.uuid4().hex,))
        elif op=='log':
            if not p['enabled'] or d.get('epoch')!=p['epoch'] or d.get('library')!=p['library']:return dict(p,skipped=True)
            spans=d.get('spans');now=w.stamp()
            if not isinstance(spans,list) or len(spans)>120:raise ValueError('计时批次异常')
            for span in spans:
                a,b,kind,pid=span['begin'],span['stop'],span['kind'],span.get('paper','')
                if not (type(a)==type(b)==int and now-86400000<=a<b<=now+2000 and b-a<=30000 and kind in CATEGORIES):raise ValueError('计时区间无效')
                if pid:
                    folder=core.LIB/w.ident(pid)
                    if w.private(pid) or (folder/'.standalone').exists():kind,pid='private',''
                    elif not (folder/'ingestion.json').is_file():continue
                if kind=='private':pid=''
                _add(c,kind,pid,a,b)
        else:raise ValueError('未知统计操作')
        return policy(c)
