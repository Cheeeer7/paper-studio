"""Optional, local-only multilingual E5. No network loading or telemetry."""
import sys,threading,functools,hashlib
from . import workspace as w
from .lookup import sync
MODEL='e5-761b726-v1'
@functools.lru_cache(maxsize=1)
def engine():
    # Never import executable code from a newly selected paper archive.
    sys.path.append(str(w.storage.RUNTIME))
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer
    p=w.HOME/'model'
    for name,sha in [('model.onnx','f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193'),('tokenizer.json','0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39')]:
        with (p/name).open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=sha:raise ValueError('模型校验失败')
    tokenizer=Tokenizer.from_file(str(p/'tokenizer.json'))
    tokenizer.enable_truncation(max_length=192);tokenizer.enable_padding(pad_id=1,pad_token='<pad>')
    opts=ort.SessionOptions();opts.intra_op_num_threads=3;opts.inter_op_num_threads=1
    session=ort.InferenceSession(str(p/'model.onnx'),sess_options=opts,providers=['CPUExecutionProvider'])
    return np,tokenizer,session
def encode(texts):
    np,tok,session=engine()
    inputs=tok.encode_batch(texts)
    features={k:np.asarray([getattr(x,attr) for x in inputs],dtype=np.int64) for k,attr in [('input_ids','ids'),('attention_mask','attention_mask'),('token_type_ids','type_ids')]}
    x=session.run(None,{i.name:features[i.name] for i in session.get_inputs()})[0]
    mask=features['attention_mask'][:,:,None]
    v=(x*mask).sum(axis=1)/mask.sum(axis=1).clip(min=1)
    return (v/np.linalg.norm(v,axis=1,keepdims=True).clip(min=1e-10)).astype('float32')
def build():
    with w.GUARD,w.db() as c:
        papers=sync(c,False)
    for pid in papers:
        if w.private(pid):continue
        with w.db() as c:
            rev=c.execute('select rev from indexed where pid=?',(pid,)).fetchone()[0]
            rows=c.execute("select rowid,caption,content from passages where pid=? and kind not in ('表格数据','书目') and rowid not in (select cast(anchor as integer) from vec where pid=? and model=?)",(pid,pid,MODEL)).fetchall()
        rows.sort(key=lambda r:len(r[2]))
        for i in range(0,len(rows),16):
            part=rows[i:i+16]
            with w.GUARD:
                if w.private(pid):break
                a=encode(['passage: '+str(r[1])+' '+r[2][:1100] for r in part])
                with w.db() as c:
                    now=c.execute('select rev from indexed where pid=?',(pid,)).fetchone()
                    if not now or rev!=now[0] or w.private(pid):break
                    c.executemany('insert or replace into vec values(?,?,?,?)',[(pid,str(r[0]),MODEL,v.tobytes()) for r,v in zip(part,a)])
        print(pid,len(rows),'passages processed',flush=True)
def rerank(c,q,public,kind):
    public=[p for p in public if not w.private(p)]
    if not public:return []
    sql='select v.anchor,v.embedding from vec v join passages s on s.rowid=cast(v.anchor as integer) and s.pid=v.pid where v.model=? and v.pid in ('+','.join('?' for _ in public)+')'
    args=[MODEL,*public]
    if kind:sql+=' and s.kind=?';args.append(kind)
    rows=c.execute(sql,args).fetchall()
    if not rows:return []
    np,_,_=engine();query=encode(['query: '+q])[0]
    mat=np.frombuffer(b''.join(r[1] for r in rows),dtype='float32').reshape(len(rows),-1)
    scores=np.einsum('ij,j->i',mat,query)
    results=[]
    for i in np.argsort(-scores)[:28]:
        if scores[i]<.72:continue
        s=c.execute('select * from passages where rowid=?',(int(rows[i][0]),)).fetchone()
        if s and s['pid'] in public and not w.private(s['pid']):results.append((s,float(scores[i])))
    return results
if __name__=='__main__':build()
