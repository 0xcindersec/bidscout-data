#!/usr/bin/env python3
"""BidScout SAM.gov pull. Runs on GitHub Actions runner (has internet).
Tries (1) official opportunities v2 API with SAM_API_KEY if provided,
(2) SAM.gov public search endpoint used by the website (no key)."""
import os, json, sys, time, urllib.request, urllib.parse, datetime

Q=os.environ.get('Q','').strip()
NAICS=[n.strip() for n in os.environ.get('NAICS','').split(',') if n.strip()]
DAYS=int(os.environ.get('DAYS','14') or 14)
LIMIT=int(os.environ.get('LIMIT','50') or 50)
KEY=os.environ.get('SAM_API_KEY','').strip()
UA='Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'
now=datetime.datetime.utcnow()
start=now-datetime.timedelta(days=DAYS)
out={'fetched_at':now.strftime('%Y-%m-%dT%H:%M:%SZ'),'q':Q,'naics':NAICS,'days':DAYS,'limit':LIMIT,'results':[],'source':None,'debug':[]}

def get(url, headers=None, timeout=40):
    req=urllib.request.Request(url, headers={'User-Agent':UA,'Accept':'application/json','Accept-Language':'en-US,en;q=0.9', **(headers or {})})
    r=urllib.request.urlopen(req, timeout=timeout)
    return r.status, r.read().decode('utf-8','replace')

def try_v2():
    if not KEY: return None
    params={'api_key':KEY,'postedFrom':start.strftime('%m/%d/%Y'),'postedTo':now.strftime('%m/%d/%Y'),'limit':str(min(LIMIT,1000)),'offset':'0'}
    if NAICS: params['naics']=NAICS[0]
    if Q: params['title']=Q
    url='https://api.sam.gov/opportunities/v2/search?'+urllib.parse.urlencode(params)
    try:
        st,body=get(url)
        out['debug'].append(f'v2 status={st} len={len(body)}')
        if st==200:
            d=json.loads(body); return d.get('opportunitiesData',[])
    except Exception as e:
        out['debug'].append('v2 err '+str(e)[:200])
    return None

def try_public():
    got=[]
    for nc in (NAICS or ['']):
        params={'index':'opp','page':'0','size':str(min(LIMIT,100)),'sort':'-modifiedDate','is_active':'true'}
        if Q: params['q']=Q
        if nc: params['naics']=nc
        params['modifiedFrom']=start.strftime('%m/%d/%Y')
        params['modifiedTo']=now.strftime('%m/%d/%Y')
        url='https://sam.gov/api/prod/sgs/v1/search/?'+urllib.parse.urlencode(params)
        try:
            st,body=get(url, headers={'Referer':'https://sam.gov/search/','Origin':'https://sam.gov'})
            out['debug'].append(f'public naics={nc} status={st} len={len(body)}')
            if st==200:
                try:
                    d=json.loads(body)
                except Exception:
                    out['debug'].append('non-json '+body[:150]); continue
                res=(d.get('_embedded') or {}).get('results') or d.get('results') or []
                if res and not out['source']: out['source']='public-search'
                got.extend(res)
                if 'page' in d: out['debug'].append('page='+json.dumps(d['page'])[:120])
            else:
                out['debug'].append(body[:150])
        except Exception as e:
            out['debug'].append('public err '+str(e)[:200])
    return got

res=None
r2=try_v2()
if r2 is not None:
    res=r2; out['source']='v2-api'
else:
    res=try_public()
out['results']=res or []
os.makedirs('data',exist_ok=True)
ts=now.strftime('%Y%m%dT%H%M%SZ')
fn=f'data/sam-{ts}.json'
json.dump(out, open(fn,'w'), indent=1)
json.dump(out, open('data/latest.json','w'), indent=1)
print('WROTE',fn,'results',len(out['results']),'source',out['source'])
print('DEBUG',out['debug'])
