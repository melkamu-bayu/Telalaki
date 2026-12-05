"""Regenerate the FR-level Requirements Traceability Matrix rows.

Usage: python3 docs/14-project-management/tools/generate_rtm.py [output.md]
Parses DOC-05 (FRs), API inventory, screen inventories (DOC-11/12/13) and test plans.
Exits with code 1 if any requirement lacks an API, screen or test (CI documentation check).
"""
import re,glob,collections
import os,sys
D=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..')+os.sep
frs=collections.OrderedDict()
for line in open(D+'03-product-requirements/DOC-05-functional-requirements-specification.md'):
    m=re.match(r'\| (FR-[A-Z]+(?:-[A-Z]+)?-\d+) \| (.+?) \| ([MSC]) \| (.+?) \|',line)
    if m: frs[m.group(1)]=dict(text=m.group(2),prio=m.group(3),br=m.group(4).strip())
def expand(cell):
    out=set()
    for part in re.split(r',\s*',cell):
        part=part.strip()
        m=re.match(r'(FR-[A-Z]+(?:-[A-Z]+)?-)(\d+)((?:/\d+)*)(?:…(\d+))?',part)
        if not m: continue
        pre=m.group(1); nums=[m.group(2)]+[x for x in m.group(3).split('/') if x]
        if m.group(4):
            for n in range(int(m.group(2)),int(m.group(4))+1): out.add(f'{pre}{n:02d}')
        for n in nums: out.add(f'{pre}{int(n):02d}')
    return out
def collect(path,idpat,col):
    res=collections.defaultdict(set)
    for line in open(path):
        if not line.startswith('|'): continue
        cells=[c.strip() for c in line.strip().strip('|').split('|')]
        if not cells or not re.match(idpat,cells[0]): continue
        cell=cells[col] if col<len(cells) else ''
        for fr in expand(cell): res[fr].add(cells[0])
    return res
api=collect(D+'06-api-specifications/API-ENDPOINT-INVENTORY.md',r'API-\d+',-1)
scr=collections.defaultdict(set)
for f,c in [('07-mobile-applications/DOC-11-customer-mobile-app-specification.md',-1),('07-mobile-applications/DOC-12-driver-mobile-app-specification.md',-1),('08-admin-web/DOC-13-admin-web-portal-specification.md',-1)]:
    for k,v in collect(D+f,r'(?:[CDA]S|PW)-\d+',c).items(): scr[k]|=v
tst=collections.defaultdict(set)
for f in glob.glob(D+"12-testing/TEST-*.md"):
    for k,v in collect(f,r'TC-',-1).items(): tst[k]|=v
NA={('FR-AUTH-03','screen'):'N/A (token handling)',('FR-SYS-07','api'):'N/A (scheduled jobs)',('FR-SYS-08','api'):'N/A (cross-cutting middleware)',('FR-SYS-10','screen'):'N/A (used by upload components)',('FR-SYS-12','api'):'N/A (cross-cutting, Accept-Language)'}
cur=[None]
def fmt(s,kind=None):
    s=sorted(s)
    if s: return ', '.join(s)
    return NA.get((cur[0],kind),'**GAP**')
rows=[]; gaps=collections.Counter()
for fr,d in frs.items():
    a,s,t=api.get(fr,set()),scr.get(fr,set()),tst.get(fr,set())
    cur[0]=fr
    r=f"| {fr} | {d['br']} | {d['prio']} | {fmt(a,'api')} | {fmt(s,'screen')} | {fmt(t,'test')} |"
    if 'GAP' in r: gaps['gap']+=1
    rows.append(r)
print(len(frs),'FRs; gaps:',dict(gaps))
out=sys.argv[1] if len(sys.argv)>1 else None
if out: open(out,'w').write('\n'.join(rows)+'\n')
for r in rows:
    if 'GAP' in r: print(r)
sys.exit(1 if gaps else 0)
