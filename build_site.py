#!/usr/bin/env python3
"""
build_site.py — Claude が書いた注釈を取り込み、タイムラインと文献リストを更新する

入力:
  raw_feed.json, raw_screening.json        （fetch_feed.py / fetch_screening.py の出力）
  annotations/YYYY-MM-DD.json              （Claude が書く日本語要約・判定）
出力:
  docs/feed.json        … 研究者タイムライン（docs/index.html が読む）
  docs/screening.json   … 採用したスクリーニング論文（同上）
  screening/library.csv … 採用論文の蓄積リスト（Excel で開ける）
  feed_history.json / screening_history.json … 重複防止の履歴

注釈ファイルの形式:
{
  "feed": {
    "W123...": {"summary_ja": "3行程度の要約", "why_ja": "自分の研究との接点・面白さ（1文）"},
    "W456...": {"skip": true}            # 関心外なら skip（履歴には入る）
  },
  "screening": {
    "W789...": {"decision": "include", "relation": "直接関係|比較・背景|手法|反証・対立",
                "summary_ja": "...", "memo": "自分の仮説・研究との関係",
                "topics": ["canopy_ants"]},   # 任意：複数テーマにヒットしたとき、載せるテーマを絞る
    "W000...": {"decision": "exclude", "reason": "短く"}
  }
}
"""
import argparse, csv, datetime, os, sys
import oa_common as oa

FEED_KEEP = 500


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=datetime.date.today().isoformat())
    ap.add_argument("--ann", default=None, help="注釈ファイル（既定: annotations/<date>.json）")
    args = ap.parse_args()
    today = args.date
    ann_path = args.ann or f"annotations/{today}.json"

    ann = oa.load_json(ann_path, None)
    if ann is None:
        sys.exit(f"{ann_path} がありません。先に注釈を書いてください。")
    fa, sa = ann.get("feed", {}), ann.get("screening", {})

    # ---- 研究者タイムライン ----
    raw_feed = oa.load_json("raw_feed.json", [])
    feed = oa.load_json("docs/feed.json", [])
    known = {x["id"] for x in feed}
    fh = oa.load_json("feed_history.json", {})
    added_feed, missing = 0, []
    for p in raw_feed:
        fh[p["id"]] = today
        a = fa.get(p["id"])
        if a is None:
            missing.append(p["id"]); continue
        if a.get("skip") or p["id"] in known:
            continue
        rec = {k: v for k, v in p.items() if k != "abstract"}
        rec.update({"summary_ja": a.get("summary_ja", ""), "why_ja": a.get("why_ja", ""), "added": today})
        feed.append(rec); added_feed += 1
    feed.sort(key=lambda x: (x["added"], x["date"] or ""), reverse=True)
    oa.save_json("docs/feed.json", feed[:FEED_KEEP], indent=1)
    oa.save_json("feed_history.json", oa.prune_history(fh, 180))

    # ---- スクリーニング ----
    raw_scr = oa.load_json("raw_screening.json", [])
    scr = oa.load_json("docs/screening.json", [])
    skn = {x["id"] for x in scr}
    sh = oa.load_json("screening_history.json", {})
    os.makedirs("screening", exist_ok=True)
    csv_path = "screening/library.csv"
    new_csv = not os.path.exists(csv_path)
    cfg = oa.load_json("config/screening_topics.json", {"topics": []})
    labels = {t["key"]: t["label"] for t in cfg["topics"]}
    inc = exc = 0
    with open(csv_path, "a", encoding="utf-8-sig" if new_csv else "utf-8", newline="") as f:
        w = csv.writer(f)
        if new_csv:
            w.writerow(["added", "topic", "relation", "title", "authors", "year", "venue",
                        "doi", "summary_ja", "memo", "openalex_id"])
        for p in raw_scr:
            a = sa.get(p["id"])
            if a is None:
                missing.append(p["id"]); continue
            for k in p["topics"]:
                sh[f"{k}:{p['id']}"] = today
            if a.get("decision") != "include":
                exc += 1; continue
            p = dict(p)
            if a.get("topics"):  # 注釈でテーマを絞り込める
                p["topics"] = [k for k in p["topics"] if k in a["topics"]] or p["topics"]
            if p["id"] in skn:  # 別のテーマで採用済みならテーマだけ追加
                for x in scr:
                    if x["id"] == p["id"]:
                        x["topics"] = list(dict.fromkeys(x.get("topics", []) + p["topics"]))
                        x["topic_labels"] = " / ".join(labels.get(k, k) for k in x["topics"])
                continue
            topic = " / ".join(labels.get(k, k) for k in p["topics"])
            rec = {k: v for k, v in p.items() if k != "abstract"}
            rec.update({"topic_labels": topic, "relation": a.get("relation", ""),
                        "summary_ja": a.get("summary_ja", ""), "memo": a.get("memo", ""), "added": today})
            scr.append(rec); inc += 1
            w.writerow([today, topic, rec["relation"], p["title"],
                        "; ".join(p["authors"]) + (" et al." if p["n_authors"] > len(p["authors"]) else ""),
                        (p["date"] or "")[:4], p["venue"] or "", p["doi"] or "",
                        rec["summary_ja"], rec["memo"], p["id"]])
    scr.sort(key=lambda x: (x["added"], x["date"] or ""), reverse=True)
    oa.save_json("docs/screening.json", scr, indent=1)
    oa.save_json("screening_history.json", sh)

    oa.save_json("docs/meta.json", {"updated": today,
                                     "topics": [{"key": t["key"], "label": t.get("tab", t["label"])} for t in cfg["topics"]]})
    print(f"タイムライン +{added_feed}件 / スクリーニング 採用 {inc}件・不採用 {exc}件")
    if missing:
        print(f"[warn] 注釈のない候補 {len(missing)}件（スクリーニング分は次回また候補に出ます）: {', '.join(missing[:10])}")


if __name__ == "__main__":
    main()
