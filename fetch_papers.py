#!/usr/bin/env python3
"""
fetch_papers.py  (v2)
毎週、生態学・群集生態学の新着論文を「やや幅広く」集め、関心への一致度とIFで
スコア付けして上位N件に絞る。翻訳・意義づけは Claude Code 本体が行う。
"""
import os, sys, json, time, datetime, argparse, urllib.parse, requests

MAILTO = "nakatuji.4141@gmail.com"
ECOLOGY_CONCEPT = "C18903297"  # OpenAlex "Ecology"

QUERIES_BROAD = [
    "community assembly", "community ecology", "species coexistence",
    "beta diversity", "metacommunity", "forest canopy",
    "functional diversity community",
]
QUERIES_NICHE = [
    "geodiversity", "arboreal ants", "ant community ecology",
    "canopy ants", "leaf litter ant",
]
INTEREST_STRONG = ["geodiversity", "arboreal ant", "canopy ant", "formicid",
                   " ant ", "ants ", "community assembly", "metacommunit"]
INTEREST_MED = ["coexistence", "beta diversity", "functional diversity",
                "canopy", "community ecology", "assembly rule", "niche"]
# 関心から外れやすい話題はマイナス（ハード除外ではなく減点。関心語と両立すれば残る）
NEGATIVE = ["microbiom", "rhizosphere", "microbial communit", "bacterial communit",
            "gut microbi", "16s rrna", "metagenom", "editorial:"]
MAX_PER_QUERY = 40
IF_BONUS_HIGH = 4.0
IF_BONUS_MID = 2.0
HISTORY_FILE = "seen_history.json"
HISTORY_KEEP_DAYS = 60

WORKS = "https://api.openalex.org/works"
SOURCES = "https://api.openalex.org/sources"

def reconstruct_abstract(inv):
    if not inv: return ""
    pos=[]
    for w,idxs in inv.items():
        for i in idxs: pos.append((i,w))
    pos.sort()
    return " ".join(w for _,w in pos)

def _get(url, params):
    for a in range(4):
        try:
            r=requests.get(url,params=params,timeout=30)
            if r.status_code==429:
                time.sleep(3*(a+1)); continue
            r.raise_for_status(); return r.json()
        except Exception as e:
            if a==3: print(f"[warn] {e}",file=sys.stderr)
            time.sleep(2*(a+1))
    return None

def run_query(q, since, eco):
    f=(f"from_publication_date:{since},title_and_abstract.search:{q},"
       f"type:article,is_paratext:false")
    if eco: f+=f",concepts.id:{ECOLOGY_CONCEPT}"
    d=_get(WORKS,{"filter":f,"sort":"publication_date:desc",
                  "per-page":MAX_PER_QUERY,"mailto":MAILTO})
    time.sleep(1.5)
    return d.get("results",[]) if d else []

def fetch(days):
    since=(datetime.date.today()-datetime.timedelta(days=days)).isoformat()
    seen,titles={},set()
    plan=[(q,True) for q in QUERIES_BROAD]+[(q,False) for q in QUERIES_NICHE]
    for q,eco in plan:
        for w in run_query(q,since,eco):
            wid=w.get("id")
            if not wid or wid in seen: continue
            t=w.get("title") or "(no title)"
            norm="".join(c.lower() for c in t if c.isalnum())
            if norm in titles: continue
            titles.add(norm)
            au=[a["author"]["display_name"] for a in w.get("authorships",[])[:6] if a.get("author")]
            src=(w.get("primary_location") or {}).get("source") or {}
            seen[wid]={"id":wid,"title":t,"authors":au,"venue":src.get("display_name"),
                "source_id":src.get("id"),"if_proxy":None,"date":w.get("publication_date"),
                "doi":w.get("doi"),"oa_url":(w.get("open_access") or {}).get("oa_url"),
                "cited_by":w.get("cited_by_count",0),"matched_query":q,
                "abstract":reconstruct_abstract(w.get("abstract_inverted_index"))}
    return list(seen.values())

def fetch_source_metrics(ids):
    m={}; uniq=list({s.rstrip("/").split("/")[-1] for s in ids if s})
    for i in range(0,len(uniq),50):
        b=uniq[i:i+50]
        p={"filter":"ids.openalex:"+"|".join(b),"select":"id,display_name,summary_stats",
           "per-page":50,"mailto":MAILTO}
        url=SOURCES+"?"+urllib.parse.urlencode(p,safe="|")
        d=_get(url,None)
        if d:
            for s in d.get("results",[]):
                m[s["id"]]=(s.get("summary_stats") or {}).get("2yr_mean_citedness")
        time.sleep(1.5)
    return m

def score(p):
    text=(p["title"]+" "+p["abstract"]).lower(); s=0.0
    for kw in INTEREST_STRONG:
        if kw in text: s+=3
    for kw in INTEREST_MED:
        if kw in text: s+=1.5
    ifp=p["if_proxy"]
    if isinstance(ifp,(int,float)):
        if ifp>=IF_BONUS_HIGH: s+=3
        elif ifp>=IF_BONUS_MID: s+=1.5
    for kw in NEGATIVE:
        if kw in text: s-=4
    if p["abstract"]: s+=0.5
    return s

def load_history():
    if os.path.exists(HISTORY_FILE):
        try: return json.load(open(HISTORY_FILE,encoding="utf-8"))
        except Exception: return {}
    return {}

def save_history(h,ids):
    today=datetime.date.today().isoformat()
    for i in ids: h[i]=today
    cut=(datetime.date.today()-datetime.timedelta(days=HISTORY_KEEP_DAYS)).isoformat()
    h={k:v for k,v in h.items() if v>=cut}
    json.dump(h,open(HISTORY_FILE,"w",encoding="utf-8"),ensure_ascii=False)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--days",type=int,default=10)
    ap.add_argument("--top",type=int,default=15)
    args=ap.parse_args()
    hist=load_history()
    papers=[p for p in fetch(args.days) if p["id"] not in hist]
    met=fetch_source_metrics({p["source_id"] for p in papers})
    for p in papers:
        m=met.get(p["source_id"])
        p["if_proxy"]=round(m,2) if isinstance(m,(int,float)) else None
        p["score"]=round(score(p),1)
    papers.sort(key=lambda p:(p["score"],p["date"] or ""),reverse=True)
    top=papers[:args.top]
    save_history(hist,[p["id"] for p in papers])
    json.dump(top,open("raw_papers.json","w",encoding="utf-8"),ensure_ascii=False,indent=2)
    print(f"# 新着論文ダイジェスト候補 上位{len(top)}件（過去{args.days}日 / 母集団{len(papers)}件から選抜 / {datetime.date.today().isoformat()}）\n")
    for i,p in enumerate(top,1):
        ifp=p["if_proxy"]
        print(f"## {i}. {p['title']}")
        print(f"- 著者: {', '.join(p['authors']) if p['authors'] else '不明'}")
        print(f"- 誌名: {p['venue'] or '不明'}（実質IF {ifp if ifp is not None else '—'}） / 出版日: {p['date'] or '不明'}")
        print(f"- DOI: {p['doi'] or '—'} / 被引用: {p['cited_by']} / score: {p['score']} / hit: {p['matched_query']}")
        print(f"- Abstract: {p['abstract'][:1200] if p['abstract'] else '(なし)'}")
        print()

if __name__=="__main__":
    main()
