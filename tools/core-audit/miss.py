"""miss.py: engine files of CoA with the most added lines that FTA does not have (missing, added, file)."""
import os, re, subprocess

# Folders to compare: the AzerothCore version CoA was built on, CoA's core (read-only) and the FTA core.
B = os.environ.get("AC_BASE", "/home/user/ac-base-coa").rstrip("/") + "/src/server/game/"
C = os.environ.get("COA_CORE", "/home/user/brytenwally/azerothcore-wotlk-coa").rstrip("/") + "/src/server/game/"
F = os.environ.get("FTA_CORE", "/home/user/azerothcore_fta").rstrip("/") + "/src/server/game/"
norm=lambda s: re.sub(r"\s+","",s)
def hunks(rel):
    o=subprocess.run(["diff","-U0","-w",B+rel,C+rel],capture_output=True,text=True,errors="replace").stdout
    hs=[];cur=None
    for l in o.split("\n"):
        if l.startswith("@@"): cur=[l,[],[]]; hs.append(cur)
        elif cur is not None and l[:1]=="+": cur[1].append(l[1:])
        elif cur is not None and l[:1]=="-": cur[2].append(l[1:])
    fta=set(map(norm,open(F+rel,errors="replace").read().split("\n"))) if os.path.exists(F+rel) else set()
    out=[]
    for h,a,d in hs:
        aa=[x for x in a if len(norm(x))>3 and not norm(x).startswith("//")]
        m=[x for x in aa if norm(x) not in fta]
        out.append((h,a,d,aa,m))
    return out
if __name__=="__main__":
    files=subprocess.run("cd %s && find . -name '*.cpp' -o -name '*.h'"%C,shell=True,capture_output=True,text=True).stdout.split()
    r=[]
    for f in files:
        f=f[2:]
        if not os.path.exists(B+f): r.append((0,0,"NEW "+f)); continue
        hs=hunks(f); t=sum(len(h[3]) for h in hs); m=sum(len(h[4]) for h in hs)
        if t: r.append((m,t,f))
    r.sort(reverse=True)
    for x in r[:75]: print(*x)
    print("total",sum(x[0] for x in r),sum(x[1] for x in r)); print([x[2][4:] for x in r if x[2].startswith("NEW")])
