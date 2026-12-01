"""OpenAlex 共通ヘルパー（fetch_feed.py / fetch_screening.py で使用）"""
import os, sys, time, json, datetime, requests

try:
    from fetch_papers import MAILTO as _DEFAULT_MAILTO
except Exception:
    _DEFAULT_MAILTO = ""
MAILTO = os.environ.get("OPENALEX_MAILTO", _DEFAULT_MAILTO)

WORKS = "https://api.openalex.org/works"


def get(url, params):
    params = dict(params or {})
    if MAILTO:
        params["mailto"] = MAILTO
    for a in range(4):
        try:
            r = requests.get(url, params=params, timeout=40)
            if r.status_code == 429:
                time.sleep(3 * (a + 1)); continue
            r.raise_for_status()
            time.sleep(1.0)
            return r.json()
        except Exception as e:
            if a == 3:
                print(f"[warn] {e}", file=sys.stderr)
            time.sleep(2 * (a + 1))
    return None


def get_all(url, params, max_pages=10):
    """page ページングで全件取得（cursor は API キーなしだと 401 になることがある）"""
    out = []
    for page in range(1, max_pages + 1):
        p = dict(params); p["page"] = page; p.setdefault("per-page", 200)
        d = get(url, p)
        if not d:
            break
        res = d.get("results", [])
        out += res
        if len(res) < p["per-page"]:
            break
    return out


INTEREST = {  # タイムラインの並べ替え用（関心に近い被引用論文を優先）
    3: ["canopy", "arboreal", " ant ", " ants", "formicid", "epiphyt", "vertical strat"],
    1.5: ["forest", "succession", "microclimate", "topograph", "community", "arthropod",
          "insect", "invertebrate", "beta diversity", "tropical", "stratification"],
    -3: ["virus", "clinical", "patient", "lightning", "chemistry-climate", "genomic resources"],
}


def interest_score(rec):
    text = f" {rec['title']} {rec.get('abstract', '')} ".lower()
    return sum(w for w, kws in INTEREST.items() for k in kws if k in text)


def short_id(wid):
    return (wid or "").rstrip("/").split("/")[-1]


def reconstruct_abstract(inv):
    if not inv:
        return ""
    pos = [(i, w) for w, idxs in inv.items() for i in idxs]
    pos.sort()
    return " ".join(w for _, w in pos)


def to_record(w):
    """OpenAlex の work を、ダイジェスト用の共通レコードに変換"""
    src = (w.get("primary_location") or {}).get("source") or {}
    authors = [a["author"]["display_name"] for a in w.get("authorships", []) if a.get("author")]
    return {
        "id": short_id(w.get("id")),
        "title": w.get("title") or "(no title)",
        "authors": authors[:8],
        "n_authors": len(authors),
        "venue": src.get("display_name"),
        "date": w.get("publication_date"),
        "doi": w.get("doi"),
        "oa_url": (w.get("open_access") or {}).get("oa_url"),
        "abstract": reconstruct_abstract(w.get("abstract_inverted_index")),
    }


def since(days):
    return (datetime.date.today() - datetime.timedelta(days=days)).isoformat()


def load_json(path, default):
    if os.path.exists(path):
        try:
            return json.load(open(path, encoding="utf-8"))
        except Exception:
            pass
    return default


def save_json(path, obj, indent=None):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=indent)


def prune_history(h, keep_days):
    cut = since(keep_days)
    return {k: v for k, v in h.items() if v >= cut}
