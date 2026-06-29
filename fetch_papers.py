#!/usr/bin/env python3
"""
fetch_papers.py
過去7日間にOpenAlexに登録された新着論文を取得し、JSONで出力する。
翻訳・意義づけは Claude Code 本体に任せ、このスクリプトは「素材集め」に専念する。

使い方:
    python3 fetch_papers.py            # 直近7日
    python3 fetch_papers.py --days 14  # 直近14日
出力:
    標準出力に整形済みテキスト（Claude が読む用）
    raw_papers.json にも保存
"""

import sys
import json
import time
import datetime
import argparse
import urllib.parse
import requests

# === ここを編集すれば検索内容を変えられます =========================
# 各クエリは title_and_abstract に対する検索。
# 単語を空白でつなぐと AND 検索（関連度が上がる）。
QUERIES = [
    "ants community assembly",
    "canopy ants",
    "forest canopy community ecology",
    "geodiversity biodiversity",
    "community assembly ants",
    "ant community ecology forest",
    "geodiversity community ecology",
    "canopy arthropod community assembly",
]
# 「あなたのメールアドレス」を入れると OpenAlex の優先レーンを使えます（任意）
MAILTO = "nakatuji.4141@gmail.com"
MAX_PER_QUERY = 25
# 雑誌の足切り。OpenAlex の 2yr_mean_citedness（計算方法はIFとほぼ同じ）で代用する。
# 真のClarivate IFは有料DB専売のため無料APIでは取得不可。これは実質的な近似値。
IF_PROXY_THRESHOLD = 4.0
# ====================================================================

OPENALEX = "https://api.openalex.org/works"


def reconstruct_abstract(inv_index):
    """OpenAlex は abstract を inverted index で返すので元の文に戻す。"""
    if not inv_index:
        return ""
    positions = []
    for word, idxs in inv_index.items():
        for i in idxs:
            positions.append((i, word))
    positions.sort()
    return " ".join(w for _, w in positions)


def fetch(days):
    since = (datetime.date.today() - datetime.timedelta(days=days)).isoformat()
    seen = {}
    seen_titles = set()
    for q in QUERIES:
        # title_and_abstract.search は語をAND扱いし、タイトル+要旨のみを対象にするので精度が高い。
        # type:article で論文に限定し、is_paratext:false で補足資料・付録を除外。
        params = {
            "filter": (
                f"from_publication_date:{since},"
                f"title_and_abstract.search:{q},"
                f"type:article,is_paratext:false"
            ),
            "sort": "publication_date:desc",
            "per-page": MAX_PER_QUERY,
            "mailto": MAILTO,
        }
        url = OPENALEX + "?" + urllib.parse.urlencode(params)
        data = None
        for attempt in range(4):  # 429 に備えて指数バックオフでリトライ
            try:
                r = requests.get(url, timeout=30)
                if r.status_code == 429:
                    time.sleep(3 * (attempt + 1))
                    continue
                r.raise_for_status()
                data = r.json()
                break
            except Exception as e:
                if attempt == 3:
                    print(f"[warn] query '{q}' failed: {e}", file=sys.stderr)
                time.sleep(2 * (attempt + 1))
        if data is None:
            continue
        for w in data.get("results", []):
            wid = w.get("id")
            if not wid or wid in seen:
                continue
            title = w.get("title") or "(no title)"
            norm = "".join(ch.lower() for ch in title if ch.isalnum())
            if norm in seen_titles:
                continue
            seen_titles.add(norm)
            authors = [
                a["author"]["display_name"]
                for a in w.get("authorships", [])[:6]
                if a.get("author")
            ]
            ploc = w.get("primary_location") or {}
            source = ploc.get("source") or {}
            seen[wid] = {
                "title": title,
                "authors": authors,
                "venue": source.get("display_name"),
                "source_id": source.get("id"),
                "if_proxy": None,  # 後でソース指標を引いて埋める
                "date": w.get("publication_date"),
                "doi": w.get("doi"),
                "oa_url": (w.get("open_access") or {}).get("oa_url"),
                "cited_by": w.get("cited_by_count", 0),
                "matched_query": q,
                "abstract": reconstruct_abstract(w.get("abstract_inverted_index")),
            }
        time.sleep(2)  # OpenAlex への礼儀（レート制限回避）
    return list(seen.values())


def fetch_source_metrics(source_ids):
    """ソース(雑誌)ごとの 2yr_mean_citedness を取得して {source_id: metric} を返す。"""
    metrics = {}
    ids = [s for s in source_ids if s]
    # OpenAlex ID は URL 形式なので末尾の S... 部分に変換
    short = {s: s.rstrip("/").split("/")[-1] for s in ids}
    uniq = list(short.values())
    for i in range(0, len(uniq), 50):  # 50件ずつまとめて問い合わせ
        batch = uniq[i:i + 50]
        params = {
            "filter": "ids.openalex:" + "|".join(batch),
            "select": "id,display_name,summary_stats",
            "per-page": 50,
            "mailto": MAILTO,
        }
        url = "https://api.openalex.org/sources?" + urllib.parse.urlencode(params, safe="|")
        for attempt in range(4):
            try:
                r = requests.get(url, timeout=30)
                if r.status_code == 429:
                    time.sleep(3 * (attempt + 1))
                    continue
                r.raise_for_status()
                for s in r.json().get("results", []):
                    m = (s.get("summary_stats") or {}).get("2yr_mean_citedness")
                    metrics[s["id"]] = m
                break
            except Exception as e:
                if attempt == 3:
                    print(f"[warn] source metrics failed: {e}", file=sys.stderr)
                time.sleep(2 * (attempt + 1))
        time.sleep(2)
    return metrics


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    args = ap.parse_args()

    papers = fetch(args.days)

    # 雑誌の指標（実質IF）を引いて閾値で足切り
    metrics = fetch_source_metrics({p["source_id"] for p in papers})
    kept = []
    for p in papers:
        m = metrics.get(p["source_id"])
        p["if_proxy"] = round(m, 2) if isinstance(m, (int, float)) else None
        if p["if_proxy"] is not None and p["if_proxy"] >= IF_PROXY_THRESHOLD:
            kept.append(p)
    papers = kept

    # アブストラクトがある論文を優先、新しい順
    papers.sort(key=lambda p: (bool(p["abstract"]), p["date"] or ""), reverse=True)

    with open("raw_papers.json", "w", encoding="utf-8") as f:
        json.dump(papers, f, ensure_ascii=False, indent=2)

    print(f"# 新着論文 {len(papers)} 件（過去{args.days}日 / 実質IF≥{IF_PROXY_THRESHOLD} / {datetime.date.today().isoformat()} 時点）\n")
    for i, p in enumerate(papers, 1):
        print(f"## {i}. {p['title']}")
        print(f"- 著者: {', '.join(p['authors']) if p['authors'] else '不明'}")
        print(f"- 誌名: {p['venue'] or '不明'}（実質IF {p['if_proxy']}） / 出版日: {p['date'] or '不明'}")
        print(f"- DOI: {p['doi'] or '—'}  / 被引用: {p['cited_by']}  / hit: {p['matched_query']}")
        print(f"- Abstract: {p['abstract'][:1200] if p['abstract'] else '(なし)'}")
        print()


if __name__ == "__main__":
    main()
