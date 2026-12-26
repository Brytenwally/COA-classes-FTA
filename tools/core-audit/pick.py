"""pick.py <file> <line,line,...>: apply the chosen CoA changes ("+" start lines, as show.py prints them) to FTA.
Moved spell IDs are translated. patch may place a change wrongly: run ctx.py afterwards and compile."""
import difflib, os, re, subprocess, sys
from miss import B, C, F

rel=sys.argv[1]; want=set(map(int,sys.argv[2].split(',')))
rm=dict(tuple(map(int,l.split('\t')[:2])) for l in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../docs/spell-id-remap.tsv')) if l[0].isdigit())
b=open(B+rel).read().split('\n'); c=open(C+rel).read().split('\n')
out=subprocess.run(['git','diff','--no-index','-U0',B+rel,C+rel],capture_output=True,text=True).stdout
hs=[tuple(int(x) if x else 1 for x in m) for m in re.findall(r'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@',out,re.M)]
starts={h[2] for h in hs}
assert want<=starts,("no hunk",sorted(want-starts))
subs=[('GetAuraOfRankedSpellOrTwin(','GetAuraOfRankedSpell('),('GetAuraEffectOfRankedSpellOrTwin(','GetAuraEffectOfRankedSpell('),('HasAuraOrTwin(','HasAura(')]
def fix(l):
    for a,z in subs: l=l.replace(a,z)
    def r(m):
        v=int(m.group(0))
        if v>1000 and v in rm: print('  id',v,'->',rm[v],'|',l.strip()[:90]); return str(rm[v])
        return m.group(0)
    return re.sub(r'(?<![\w.])\d{4,7}(?![\w.])',r,l)
new=[];p=0
for bs,bn,cs,cn in hs:
    if cs not in want: continue
    i=bs-1 if bn else bs
    new+=b[p:i]; new+=[fix(l) for l in c[cs-1:cs-1+cn]]; p=i+bn
new+=b[p:]
d='\n'.join(difflib.unified_diff(b,new,'a/'+rel,'b/'+rel,lineterm='',n=3))+'\n'
open('/tmp/p.diff','w').write(d)
r=subprocess.run(['patch','-p1','-F3','--no-backup-if-mismatch','-r','/tmp/rej.diff',F+rel,'/tmp/p.diff'],capture_output=True,text=True)
print(r.stdout[-1500:],r.stderr[-300:])
if r.returncode: print(open('/tmp/rej.diff').read())
