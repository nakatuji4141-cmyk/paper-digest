# 週次・生態学論文ダイジェスト（自動実行用）

毎週日曜の夜に、生態学・群集生態学の新着論文を「やや幅広く」集め、
上位15件を日本語で要約する。目的は最新動向を大まかに把握すること。

## 専門の関心（要約・並べ替えの判断軸）
群集生態学 / 林冠 / アリ / 群集集合 / 地質多様性。
ただし母集団は生態学全般から広めに取り、上の関心に近いものを上位に置く。

## 毎回の手順

1. 新着論文を取得（過去10日・上位15件選抜）:
   ```
   python3 fetch_papers.py
   ```
   - 取得結果は標準出力と `raw_papers.json` に入る。
   - スクリプトが「生態学分野フィルタ＋関心スコア＋実質IF」で自動選抜済み。
     IFはハード足切りではなく加点なので、関心に近い専門誌（IF4未満）も残る。
   - `seen_history.json` で既出論文を記録し、翌週以降の重複を自動除外する。

2. 取得した各論文について、明らかに関心外（純粋な医学・工学・観光等）が
   混じっていれば除外してよい。除外分は末尾に題名だけ1行で残す。

3. 残した各論文を**日本語**でまとめる:
   - **タイトル（原題のまま）**
   - 著者・誌名（実質IF併記）・出版日・DOI（あれば OA リンクも）
   - **要旨の和訳**: アブストラクトを自然な学術的日本語に。直訳調を避け、
     専門用語は適切な訳語＋必要なら英語併記。
   - **意義（1〜2文）**: 何を新しく明らかにしたか、なぜ重要かを簡潔に。
     可能なら自分の関心（群集集合・林冠・アリ・地質多様性）との接点に触れる。

4. score の高い順に並べ、`digests/YYYY-MM-DD.md` として保存する。
   - 冒頭に「今週の注目1〜2本」を一言ずつ。
   - 該当0件の週は、その旨を1行だけ書いて保存する。

5. 【配信・重要】次の3点を必ずリポジトリにコミットする:
   - `digests/YYYY-MM-DD.md`（今週のダイジェスト本体）
   - `seen_history.json`（重複防止の履歴。コミットしないと毎週リセットされ
     同じ論文が再掲されるので必須）
   さらに Google Drive 接続があれば、ダイジェスト本体を
   「論文ダイジェスト/YYYY-MM-DD」として Drive にも保存し、
   月曜の朝にどこからでも読めるようにする。

## 林冠フィード（研究者タイムライン＋文献スクリーニング）

ダイジェストの後に、続けて次を行う。結果は `docs/index.html`（GitHub Pages）で
Twitter風のタイムラインとして読める。

6. 候補を取得:
   ```
   python3 fetch_feed.py        # 研究者の新着論文＋その論文を引用した新着論文 → raw_feed.json
   python3 fetch_screening.py   # テーマ（タブ）ごとの検索結果 → raw_screening.json
   ```
   どちらも履歴（feed_history.json / screening_history.json）で既出を除外済み。

7. 注釈を書く: `annotations/YYYY-MM-DD.json` を作る（形式は build_site.py 冒頭を参照）。
   - **feed**: raw_feed.json の全件について、
     - 関心外（医学・工学、群集生態とほぼ無関係なもの）は `{"skip": true}`
     - それ以外は `summary_ja`（2〜3文の日本語要約。何をどう調べ、何がわかったか）と
       `why_ja`（自分の研究との接点を1文。特になければ空文字）
   - **screening**: raw_screening.json の全件について、
     config/screening_topics.json の `criteria` に照らして
     `decision`（include / exclude）を判定する。迷ったら include。
     ただし「群集生態学の重要論文」（community_ecology）は基準を厳しめにし、採用は2〜3割程度にする。
     複数テーマにヒットした論文は、`topics` で載せるテーマを絞ってよい。
     - include なら `relation`（直接関係 / 比較・背景 / 手法 / 反証・対立 のいずれか）、
       `summary_ja`、`memo`（自分の仮説・研究とどう関係するか）
     - exclude なら `reason` を短く
   - 要旨がない論文は、タイトルと誌名から判断し、要約に「要旨はOpenAlex未収録」と書く。
   - 自分の関心: 林冠・樹上アリの垂直成層、火山島（三宅島・奄美）の遷移とアリ群集、
     地形×群集、nestedness/turnover、樹冠土壌・着生植物の土壌動物、
     着生植物の林冠への移植仮説、アカメガシワの花外蜜腺（EFN）と稚樹〜成木の変化、LiDAR。

8. 反映:
   ```
   python3 build_site.py
   ```
   `docs/feed.json` `docs/screening.json` `screening/library.csv` と履歴が更新される。

9. 【必ずコミット】`annotations/` `docs/` `screening/` `feed_history.json`
   `screening_history.json` をコミットしてプッシュする。
   （raw_*.json はコミット不要）

### 設定の変更
- 研究者の追加・削除: `config/researchers.json`（OpenAlex の著者IDで指定）
- スクリーニングのテーマ・検索式・判定基準: `config/screening_topics.json`
  - テーマを1つ追加すると、ページに新しいタブが自動で増える（`tab` がタブ名）
  - `issn` で雑誌を限定できる。新しいテーマを足したら、初回だけ
    `python3 fetch_screening.py --days 180 --only <key>` で過去分を取り込むとよい
- 被引用論文は研究者1人あたり上位8件まで（`fetch_feed.py --max-citing`）

## 検索内容を変えたいとき
fetch_papers.py 冒頭の以下を編集する:
- QUERIES_BROAD / QUERIES_NICHE … 検索語
- INTEREST_STRONG / INTEREST_MED … 上位に押し上げたい関心語
- NEGATIVE … 抑えたい話題（既定で微生物マイクロバイオーム系を減点）
- IF_BONUS_HIGH / MID … IF加点の閾値
件数は `python3 fetch_papers.py --top 20 --days 14` のように調整可。

## 注意
- 翻訳・意義づけは LLM 本体（あなた）が行う。外部翻訳APIは使わない。
