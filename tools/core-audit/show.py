"""show.py <file, relative to src/server/game>: the CoA changes in one file that FTA does not have."""
import sys
from miss import hunks

f=sys.argv[1]
for h,a,d,aa,m in hunks(f):
    if not m: continue
    print(h, "" if len(m)>=len(aa)*.6 else "(partly in FTA: %d/%d missing)"%(len(m),len(aa)))
    for x in d[:12]: print("-"+x)
    for x in a: print("+"+x)
