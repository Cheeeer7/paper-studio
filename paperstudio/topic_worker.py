"""Isolated offline lexical worker. No API credentials, downloads or model files."""
import collections,hashlib,json,math,re,sys
sys.path.insert(0,sys.argv[1])
import networkx as nx
import heapq

def words(text):
    for v in re.findall(r'[a-z][a-z0-9_-]+|[\u3400-\u9fff]+',str(text).casefold()):
        if v[0].isascii():
            if v not in {'and','for','the','with','from','using','study','analysis','between','based','this','that','method','data','research','model','our','what','are','has','was','its','into','which','more','than'}:yield v
        else:
            for i in range(len(v)-1):
                if v[i:i+2] not in {'研究','基于','通过','结果','表明','方法','一种','进行','分析','影响','模型','数据','使用','可以','中的','我们','本文','以及','提出'}:yield v[i:i+2]

def build(data,old):
    ids=sorted(data);n=len(ids);samples=[data[k] for k in ids];weights=(.55,.25,.15,.05)
    graph=nx.Graph();graph.add_nodes_from(range(n));edges={};members={}
    # Hash stable document identifiers. Lexical ID order has no semantic meaning.
    salts=[int.from_bytes(hashlib.blake2s(k.encode(),digest_size=4).digest(),'little') for k in ids]
    def tie(i,j):
        z=salts[i]^salts[j]
        z=((z^(z>>16))*0x7feb352d)&0xffffffff
        z=((z^(z>>15))*0x846ca68b)&0xffffffff
        return z^(z>>16)
    index=collections.defaultdict(list);vectors=[];available=[];stamps={}
    for i,rec in enumerate(samples):
        x=collections.Counter();stamps[ids[i]]=hashlib.sha256(json.dumps(rec,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        for k in range(4):
            tokens=words(rec[k]) if k==1 else rec[k]
            for name in tokens:
                if name:x[k,name]+=1
        for key in x:index[key].append(i)
        vectors.append(x)
    for i,vec in enumerate(vectors):
        norms=[0.]*4
        for key in list(vec):
            freq=len(index[key]);cat=key[0]
            if n>15 and freq>.8*n and cat==1:del vec[key];continue
            v=(1+math.log(vec[key]))*(1+math.log((n+1)/(freq+1)));norms[cat]+=v*v;vec[key]=v
        for key in vec:vec[key]/=math.sqrt(norms[key[0]])
        available.append([bool(x) for x in norms])
    previous=old.get('fingerprints',{});diff={k for k in set(previous)|set(stamps) if previous.get(k)!=stamps.get(k)}
    affected={i for i,k in enumerate(ids) if k in diff};old_edges=old.get('neighbors',{})
    if old.get('method')==2 and len(diff)<max(6,n//12):
        for i in list(affected):
            for key in vectors[i]:
                if len(index[key])<max(300,n*.25):affected.update(index[key])
        for i,k in enumerate(ids):
            if any(j in diff for j,_ in old_edges.get(k,[])):affected.add(i)
    else:affected=set(range(n))
    num={k:i for i,k in enumerate(ids)}
    for i,vec in enumerate(vectors):
        if i not in affected and ids[i] in old_edges:
            edges[i]={num[j]:v for j,v in old_edges[ids[i]] if j in num};continue
        scores=collections.defaultdict(float)
        for key,v in vec.items():
            rows=index[key]
            if len(rows)>384:
                # A document's candidate window must span the whole posting, independent of input order.
                at=salts[i]%len(rows);rows=rows[at:at+192]+rows[:max(0,at+192-len(rows))]
            for j in rows:
                if i!=j:scores[j]+=weights[key[0]]*v*vectors[j][key]
        for j in scores:
            scale=sum(weights[k] for k in range(4) if available[i][k] and available[j][k]);scores[j]=scores[j]/scale if scale else 0
        best=heapq.nsmallest(20,scores,key=lambda j:(-round(scores[j],6),tie(i,j),j));edges[i]={j:round(scores[j],6) for j in best if scores[j]>=.19}
    for i,near in edges.items():
        for j,s in near.items():
            if i in edges[j]:graph.add_edge(i,j,weight=s*s)
            elif len(edges[i]) and s>=.35:graph.add_edge(i,j,weight=s*s*.42)
    groups=[];relations={};used=set()
    if graph.size():
        parts=nx.community.louvain_communities(graph,weight='weight',seed=42,resolution=1.05)
        for part in sorted(parts,key=lambda p:(-len(p),min(p))):
            if len(part)<2:continue
            keys=sorted(ids[k] for k in part);oldids=[(len(set(keys)&set(g['papers']))/len(set(keys)|set(g['papers'])),g['id']) for g in old.get('items',[]) if g['id'] not in used];best=max(oldids,default=(0,''));gid=best[1] if best[0]>=.45 else hashlib.sha256('|'.join(keys).encode()).hexdigest()[:20];used.add(gid)
            freq=collections.Counter();topics=collections.Counter()
            for i in sorted(part):
                freq.update(set(str(v) for v in [*samples[i][0].values(),*samples[i][4]] if v and 1<len(str(v))<=28))
                for (cat,token),wt in vectors[i].items():
                    if cat==1:topics[token]+=wt
            labels=sorted([k for k in freq if freq[k]>=2],key=lambda k:(-freq[k],k));labels+=[k for k in sorted(topics,key=lambda x:(-topics[x],x)) if k not in labels];name=' · '.join(labels[:2]) or '相近研究'
            groups.append(dict(id=gid,name=name,papers=keys));members.update({k:gid for k in part})
        for i,near in edges.items():
            if i not in members:continue
            also=[];why=[]
            for j in sorted(near,key=lambda k:-near[k]):
                gid=members.get(j)
                if gid and gid!=members[i] and gid not in also and near[j]>=.25 and len(also)<2:also.append(gid)
                if len(why)<3 and gid:
                    common=sorted(set(samples[i][0])&set(samples[j][0]));names=[samples[i][0][k] for k in common][:4]
                    common_words=sorted(set(words(samples[i][1]))&set(words(samples[j][1])))
                    why.append(dict(paper=ids[j],score=round(near[j],3),concepts=names,words=common_words[:5]))
            relations[ids[i]]=dict(main=members[i],also=also,why=why)
    return dict(method=2,items=groups,related=relations,indexed=ids,fingerprints=stamps,neighbors={ids[k]:[(ids[j],v) for j,v in near.items()] for k,near in edges.items()})
if __name__=='__main__':print(json.dumps(build(*json.load(sys.stdin)),ensure_ascii=False))
