#!/usr/bin/env python3
"""
fetch_screening.py — テーマ別スクリーニングの候補を集める

config/screening_topics.json の各テーマの検索式で新着論文を取得し、
raw_screening.json に出力する。採否の判定・要約は Claude Code 本体が行い、
build_site.py で screening/library.csv とページに反映する。

初回だけ --days 1095 などで過去分をまとめて拾うと、文献リストの土台が作れる。
"""
import argparse, datetime
import oa_common as oa

HISTORY_FILE = "screening_history.json"   # 判定済み（採用・不採用とも）。消さない
LEGACY_TOPICS = {"canopy_ants", "canopy_soil_fauna"}  # 履歴がテーマ別になる前のテーマ


def seen(hist, key, wid):
    return f"{key}:{wid}" in hist or (wid in hist and key in LEGACY_TOPICS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--max-per-query", type=int, default=50, help="テーマ側に max_per_query がなければこの値")
    ap.add_argument("--only", default=None, help="このテーマ（key）だけ取得する。カンマ区切り可")
    args = ap.parse_args()

    cfg = oa.load_json("config/screening_topics.json", {"topics": []})
    hist = oa.load_json(HISTORY_FILE, {})
    s = oa.since(args.days)
    items, titles = {}, set()

    topics = cfg["topics"]
    if args.only:
        keys = set(args.only.split(","))
        topics = [t for t in topics if t["key"] in keys]
    for t in topics:
        extra = ""
        if t.get("issn"):
            extra = ",primary_location.source.issn:" + "|".join(t["issn"])
        per = min(t.get("max_per_query", args.max_per_query), 200)
        for q in t["queries"]:
            d = oa.get(oa.WORKS, {"filter": f"title_and_abstract.search:{q},from_publication_date:{s},is_paratext:false,type:article|review{extra}",
                                  "sort": "publication_date:desc", "per-page": per})
            for w in (d or {}).get("results", []):
                rec = oa.to_record(w)
                if seen(hist, t["key"], rec["id"]):
                    continue
                norm = "".join(c.lower() for c in rec["title"] if c.isalnum())
                if rec["id"] in items:
                    if t["key"] not in items[rec["id"]]["topics"]:
                        items[rec["id"]]["topics"].append(t["key"])
                    continue
                if norm in titles:
                    continue
                titles.add(norm)
                rec["topics"] = [t["key"]]
                items[rec["id"]] = rec

    out = sorted(items.values(), key=lambda x: (x["topics"][0], x["date"] or ""), reverse=True)
    oa.save_json("raw_screening.json", out, indent=2)

    labels = {t["key"]: t["label"] for t in cfg["topics"]}
    print(f"# スクリーニング候補 {len(out)}件（出版日 {s} 以降 / {datetime.date.today().isoformat()}）\n")
    print("## 判定基準")
    for t in cfg["topics"]:
        print(f"- {t['label']}（{t['key']}）: {t['criteria']}")
    print()
    for i, p in enumerate(out, 1):
        print(f"## {i}. [{' / '.join(labels[k] for k in p['topics'])}] {p['title']}")
        print(f"- id: {p['id']} / 著者: {', '.join(p['authors'][:5])}{' ほか' if p['n_authors'] > 5 else ''}")
        print(f"- 誌名: {p['venue'] or '不明'} / 出版日: {p['date']} / DOI: {p['doi'] or '—'}")
        print(f"- Abstract: {p['abstract'][:1500] if p['abstract'] else '(なし)'}\n")


if __name__ == "__main__":
    main()
