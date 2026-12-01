#!/usr/bin/env python3
"""
fetch_feed.py — 研究者タイムラインの候補を集める

config/researchers.json の各研究者について
  (1) 本人の新着論文
  (2) 本人の論文を引用した新着論文
を OpenAlex から取得し、raw_feed.json に出力する。
要約（日本語）は Claude Code 本体が行い、build_site.py でページに反映する。
"""
import argparse, datetime
import oa_common as oa

HISTORY_FILE = "feed_history.json"
HISTORY_KEEP_DAYS = 120


def author_works(aid):
    ws = oa.get_all(oa.WORKS, {"filter": f"author.id:{aid}",
                               "select": "id,title,publication_year"})
    return {oa.short_id(w["id"]): (w.get("title") or "", w.get("publication_year")) for w in ws}


def new_by_author(aid, since):
    ws = oa.get_all(oa.WORKS, {"filter": f"author.id:{aid},from_publication_date:{since},is_paratext:false",
                               "sort": "publication_date:desc"}, max_pages=2)
    return [w for w in ws if w.get("type") not in ("erratum", "retraction", "paratext")]


def citing(work_ids, since):
    """work_ids のいずれかを引用する新着論文（OR は1回100件まで）"""
    out = {}
    ids = list(work_ids)
    for i in range(0, len(ids), 80):
        batch = ids[i:i + 80]
        for w in oa.get_all(oa.WORKS, {"filter": f"cites:{'|'.join(batch)},from_publication_date:{since},is_paratext:false",
                                       "sort": "publication_date:desc"}, max_pages=3):
            out[oa.short_id(w["id"])] = w
    return list(out.values())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=30,
                    help="出版日がこの日数以内のものを対象（OpenAlexへの登録遅れを吸収するため長め。重複は履歴で除外）")
    ap.add_argument("--max-citing", type=int, default=8, help="研究者1人あたりの被引用論文の上限")
    args = ap.parse_args()

    cfg = oa.load_json("config/researchers.json", {"researchers": []})
    hist = oa.load_json(HISTORY_FILE, {})
    s = oa.since(args.days)
    items = {}

    for r in cfg["researchers"]:
        name, aid = r["name"], r["id"]
        mine = author_works(aid)

        for w in new_by_author(aid, s):
            rec = oa.to_record(w)
            if rec["id"] in hist:
                continue
            rec.update({"kind": "new", "researcher": name})
            items[rec["id"]] = rec

        cands = []
        for w in citing(mine.keys(), s):
            wid = oa.short_id(w["id"])
            if wid in hist or wid in items or wid in mine:
                continue  # 既出・本人の論文（自己引用）は除外
            cited = [oa.short_id(x) for x in w.get("referenced_works", []) if oa.short_id(x) in mine]
            rec = oa.to_record(w)
            rec.update({"kind": "cites", "researcher": name,
                        "cited_works": [{"title": mine[c][0], "year": mine[c][1]} for c in cited][:3],
                        "n_cited": len(cited)})
            cands.append(rec)
        # 自分の関心に近いもの＋本人の論文を多く引用しているものを優先
        for c in cands:
            c["score"] = round(oa.interest_score(c) + 1.5 * min(c["n_cited"], 4), 1)
        cands.sort(key=lambda x: (x["score"], bool(x["abstract"]), x["date"] or ""), reverse=True)
        for rec in cands[:args.max_citing]:
            items.setdefault(rec["id"], rec)

    out = sorted(items.values(), key=lambda x: (x["kind"] != "new", x["researcher"], x["date"] or ""))
    oa.save_json("raw_feed.json", out, indent=2)

    today = datetime.date.today().isoformat()
    print(f"# 研究者タイムライン候補 {len(out)}件（出版日 {s} 以降 / {today}）\n")
    for i, p in enumerate(out, 1):
        tag = "🆕 本人の新着" if p["kind"] == "new" else f"🔁 引用（{p['n_cited']}本）"
        print(f"## {i}. [{p['researcher']}] {tag}: {p['title']}")
        print(f"- id: {p['id']} / 著者: {', '.join(p['authors'][:5])}{' ほか' if p['n_authors'] > 5 else ''}")
        print(f"- 誌名: {p['venue'] or '不明'} / 出版日: {p['date']} / DOI: {p['doi'] or '—'}")
        if p["kind"] == "cites":
            for c in p["cited_works"]:
                print(f"- 引用された論文: {c['title']} ({c['year']})")
        print(f"- Abstract: {p['abstract'][:1200] if p['abstract'] else '(なし)'}\n")


if __name__ == "__main__":
    main()
