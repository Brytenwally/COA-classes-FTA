"""ctx.py: for every uncommitted change in FTA, compare the lines around it with CoA's, to find misplaced ones."""
import os, re, subprocess

F = os.environ.get("FTA_CORE", "/home/user/azerothcore_fta").rstrip("/") + "/"
C = os.environ.get("COA_CORE", "/home/user/brytenwally/azerothcore-wotlk-coa").rstrip("/") + "/"
files=subprocess.run("git diff --name-only -- src",shell=True,cwd=F,capture_output=True,text=True).stdout.split()
def pn(L,a,b):
    p=a-1
    while p>=0 and not L[p].strip(): p-=1
    n=b
    while n<len(L) and not L[n].strip(): n+=1
    return L[p].strip() if p>=0 else '', L[n].strip() if n<len(L) else ''
for f in files:
    try: cl=open(C+f,errors='replace').read().split('\n')
    except: continue
    idx={}
    for i,l in enumerate(cl): idx.setdefault(l.strip(),[]).append(i)
    fl=open(F+f,errors='replace').read().split('\n')
    d=subprocess.run(['git','diff','-U0','--',f],cwd=F,capture_output=True,text=True).stdout
    for m in re.finditer(r'^@@ -\S+ \+(\d+)(?:,(\d+))? @@',d,re.M):
        a=int(m[1])-1; n=int(m[2] or 1)
        if n==0: continue
        blk=[l.strip() for l in fl[a:a+n]]; first=[l for l in blk if l]; 
        if not first: continue
        p,q=pn(fl,a,a+n); ok=False; best=None
        k0=next(i for i,l in enumerate(blk) if l); k1=max(i for i,l in enumerate(blk) if l)
        for s in idx.get(blk[k0],[]):
            if cl[s+k1-k0:s+k1-k0+1] and cl[s+k1-k0].strip()==blk[k1]:
                P,Q=pn(cl,s,s+k1-k0+1)
                if P==p or Q==q: ok=True
                sc=(P==p)+(Q==q)
                if best is None or sc>best[0]: best=(sc,P,Q)
        if best is None: print(f"{f}:{a+1} own-text ({n}) {blk[k0][:80]}"); continue
        if best[0]<2: print(f"{f}:{a+1} score {best[0]} | {blk[k0][:70]}\n     fta: {p[:80]} || {q[:80]}\n     coa: {best[1][:80]} || {best[2][:80]}")
