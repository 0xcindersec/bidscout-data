#!/usr/bin/env python3
"""BidScout sample builder (GitHub Actions runner): filters the public SAM.gov daily extract
(https://s3.amazonaws.com/falextracts/Contract%20Opportunities/datagov/ContractOpportunitiesFullCSV.csv)
by NAICS prefixes, states, set-aside, keywords and open deadline -> writes a compact JSON of matches."""
import os, csv, json, sys, gzip, datetime, re

CSV_GZ = os.environ.get('CSV_PATH','/tmp/opps.csv')
NAICS = [n.strip() for n in os.environ.get('NAICS','').split(',') if n.strip()]
STATES = [s.strip().upper() for s in os.environ.get('STATES','').split(',') if s.strip()]
SETASIDE = os.environ.get('SETASIDE','').strip().lower()
KEYWORDS = [k.strip().lower() for k in os.environ.get('KEYWORDS','').split(',') if k.strip()]
DAYS = int(os.environ.get('DAYS','14') or 14)
MIN_DEADLINE_DAYS = int(os.environ.get('MIN_DEADLINE_DAYS','1') or 1)
LIMIT = int(os.environ.get('LIMIT','50') or 50)
LABEL = os.environ.get('LABEL','sample')
today = datetime.date.today()
posted_since = today - datetime.timedelta(days=DAYS)
min_deadline = today + datetime.timedelta(days=MIN_DEADLINE_DAYS)

def norm(s): return re.sub(r'[^a-z0-9]','', (s or '').lower())

def pdate(s):
    s=(s or '').strip()
    for f in ('%Y-%m-%d','%m/%d/%Y','%Y-%m-%dT%H:%M:%S%z','%Y-%m-%d %H:%M:%S'):
        try: return datetime.datetime.strptime(s[:len('2026-12-21T00:00:00+00:00')] if 'T' in s else s, f).date()
        except Exception: pass
    m=re.match(r'(\d{4})-(\d{2})-(\d{2})', s)
    if m: return datetime.date(int(m.group(1)),int(m.group(2)),int(m.group(3)))
    m=re.match(r'(\d{2})/(\d{2})/(\d{4})', s)
    if m: return datetime.date(int(m.group(3)),int(m.group(1)),int(m.group(2)))
    return None

matches=[]; total=0; active=0
with open(CSV_GZ, 'r', encoding='utf-8', errors='replace', newline='') as f:
    rd=csv.DictReader(f)
    hdr={norm(c):c for c in rd.fieldnames or []}
    print('columns:', list(rd.fieldnames or [])[:60])
    def col(*names):
        for n in names:
            c=hdr.get(norm(n))
            if c: return c
        return None
    C={k:col(*v) for k,v in {
      'noticeid':['noticeid','noticeId'],'title':['title'],'solnum':['solnum','solicitationnumber'],'type':['noticetype','type'],
      'posted':['posteddate','postedDate'],'deadline':['responsedeadline','responseDeadLine'],'naics':['naicscode','naicsCode','naics'],
      'psc':['classificationcode','classificationCode'],'state':['popstate','popState'],'city':['popcity'],'active':['active'],
      'setaside':['setaside','setAside','typeOfSetAside'],'link':['link','uiLink'],'desc':['description'],'dept':['department'],'subtier':['subtier'],'office':['office'],
      'contact':['primarycontactemail','primaryContactEmail'],'contactname':['primarycontactname']}.items()}
    print('mapped:', C)
    for row in rd:
        total+=1
        def g(k):
            c=C.get(k); return (row.get(c) or '').strip() if c else ''
        if g('active').lower() not in ('','yes','true','1','active'): continue
        active+=1
        nc=g('naics')
        if NAICS and not any(nc.startswith(p) for p in NAICS): continue
        st=g('state').upper()
        if STATES and st not in STATES: continue
        dl=pdate(g('deadline'))
        if MIN_DEADLINE_DAYS>=0 and dl is not None and dl < min_deadline: continue
        pd=pdate(g('posted'))
        if DAYS>0 and pd is not None and pd < posted_since: continue
        if SETASIDE:
            sa=(g('setaside')+' '+g('type')).lower()
            if SETASIDE not in sa: continue
        if KEYWORDS:
            hay=(g('title')+' '+g('desc')).lower()
            if not any(k in hay for k in KEYWORDS): continue
        matches.append({'notice_id':g('noticeid'),'title':g('title'),'solicitation':g('solnum'),'type':g('type'),
          'posted':g('posted'),'deadline':g('deadline'),'naics':nc,'psc':g('psc'),'set_aside':g('setaside'),
          'state':st,'city':g('city'),'agency':(g('dept')+' / '+g('subtier')).strip(' /'),'office':g('office'),
          'contact_email':g('contact'),'contact_name':g('contactname'),'link':g('link'),'description':g('desc')[:700]})

def dl_key(m):
    d=pdate(m['deadline']); return (d or datetime.date(2099,1,1), m['title'])
matches.sort(key=dl_key)
out={'built_at':datetime.datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ'),'label':LABEL,'filters':{'naics':NAICS,'states':STATES,'set_aside':SETASIDE,'keywords':KEYWORDS,'days':DAYS,'min_deadline_days':MIN_DEADLINE_DAYS},
     'rows_scanned':total,'active_rows':active,'matched':len(matches),'results':matches[:LIMIT]}
os.makedirs('data/samples',exist_ok=True)
ts=datetime.datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')
fn=f'data/samples/{LABEL}-{ts}.json'
json.dump(out, open(fn,'w'), indent=1)
json.dump(out, open(f'data/samples/{LABEL}-latest.json','w'), indent=1)
print('MATCHED',len(matches),'saved',fn)
for m in matches[:10]:
    print('-', m['deadline'], '|', m['naics'], '|', m['set_aside'], '|', m['state'], '|', m['title'][:90], '|', m['agency'][:50])
