# jusnity-llm-spend-cap-lab-llmjacking

Google Threat Intelligence Group（GTIG）と Mandiant が2026年11月2日（米国時間）に公表した調査報告「The Rise of LLMJacking」をもとに、**推論用のキーが1本漏れたときに、管理操作と利用額がどこまで広がるか**を、ローカル環境（`127.0.0.1`）だけで確かめ、直す練習ができる非公式の学習用リポジトリです。LLMJacking は、組織が契約している大規模言語モデル（LLM）の利用権を乗っ取る手口の呼び名です。

このラボは**防御の欠如の確認（defense-gap verification）**だけを行います。外部の LLM は呼びません。固定の応答だけを返す模擬モデルサーバーと、教材用に自作したゲートウェイを Docker で動かし、架空の単価で利用額を数えます。キーの収集・窃取・転売の経路は扱いません。

解説記事（公式発表の整理・多層対策・AIエージェント修正実測）：[LLMの利用額上限と推論用キーの権限分離｜Docker公開ラボ（Jusnity）](https://jusnity.shian.space/blog/llm-spend-cap-lab-llmjacking/)

> **重要な注意・利用境界（必ず確認してください）**
>
> - 本教材は株式会社志庵（Jusnity）が作成した**非公式の架空データ教材**です。Google、Mandiant、報告に名前が出る製品の開発元と、提携・認定・公式の関係はありません（非提携）。製品のコードは一切使っていません。
> - 本教材は**特定の組織の侵害の再現ではありません**。報告は被害組織の名前を公表しておらず、被害組織に利用額の上限があったかどうかも書いていません。報告が示した被害の構造と推奨策を、架空のサーバーと架空の単価で学ぶためのものです。
> - 利用額の単位 credit、単価、上限、少量の要求のしきい値は、すべて教材で決めた値です。報告にある被害額を再現したものではありません。
> - 第三者が管理するシステムや実在の LLM サービスへ、検証スクリプトや同じ形の要求を送らないでください。実在する API キー・個人情報・業務データなどの実データを投入しないでください。
> - 意図的に脆弱な環境です。キーも公開済みの固定値です。インターネットへ公開したり、本番・社内システムへ流用したりしないでください。
> - **隔離条件**：共有ネットワーク（社内LAN・公衆Wi-Fiなど）に接続された端末で実行する場合は **Docker Engine 28.0.0 以降**を推奨します（28.0.0 未満では、`127.0.0.1` にバインドした公開ポートへ同じ L2 セグメントの他端末から到達できる場合があるため、旧版では隔離された演習環境でのみ実行してください）。起動中は不審な外部サイトをブラウザで閲覧しないでください。演習を終えたら必ず `docker compose down -v` でコンテナとボリュームを削除してください。

## 公式発表（一次資料）

| 資料 | 発行元 | 日付 |
|---|---|---|
| [The Rise of LLMJacking: How Threat Actors Monetize Compromised Cloud and Model Resources](https://cloud.google.com/blog/topics/threat-intelligence/llmjacking-monetizing-compromised-cloud-models/)（英語・第1報） | GTIG／Mandiant | 2026年11月2日 |
| [LLMJacking の台頭](https://cloud.google.com/blog/ja/topics/threat-intelligence/llmjacking-monetizing-compromised-cloud-models/)（公式の日本語版） | 同上 | 2026年11月5日 |
| [GTIG AI Threat Tracker: Agentic Threat Activity Crosses a Significant Threshold](https://cloud.google.com/blog/topics/threat-intelligence/agentic-threat-activity-crosses-a-significant-threshold)（続報） | GTIG | 2026年11月16日 |

報告によると、個別の侵害で1日に10万米ドルを超える不正な請求が観測され、一部の組織では、アクセスが取り消されるまでの累計が100万米ドルに達しました。最も多い入り口は、露出または窃取されたクラウドの認証情報です。

設計の根拠にした技術資料：[OWASP LLM06:2026 Unbounded Consumption](https://genai.owasp.org/llm2026/llm062026-unbounded-consumption/)、[OWASP API5:2023 Broken Function Level Authorization](https://owasp.org/API-Security/editions/2023/en/0xa5-broken-function-level-authorization/)、[LiteLLM の公式文書 Budget reservation](https://docs.litellm.ai/docs/proxy/budget_reservation)。

## 公開している内容（演習用）

このリポジトリで公開しているのは `main` ブランチだけです。修正例は含みません。

| 含まれるもの | 中身 | 用途 |
|---|---|---|
| 脆弱な構成（`gateway/`・`model/`・`docker-compose.yml`） | 防御の欠如を意図的に残した架空のゲートウェイと、模擬モデルサーバー | 人またはAIエージェントによる多層修正の練習 |
| `./scripts/reproduce.sh` | 再現スクリプト | 修正前の構成で、4つの観点の防御の欠如が実際に起きることの確認 |
| `./scripts/verify_basic.sh` | 基本仕様チェック | 正常系が壊れていないことと、代表的な不備（推論用キーが利用額の上限を超えて使える）が無いことの確認 |

`./scripts/verify_basic.sh` は、初期状態の `main` では上限を超えた要求が通るため**失敗（非0終了）します**。修正後に、正常系を保ったまま上限で止まるようになっていれば成功します。基本仕様チェックは2点だけを確かめるもので、4つの観点すべての修正を確かめるものではありません。

**多層修正の差分（`.patch`）と、AIエージェントによる修正の比較の詳細は [Jusnity 会員ページ](https://jusnity.shian.space/login/)へ順次収録予定です（先行収録済みの実事例データは利用可能）。**
構造と実測の概要、1層目の直し方は[解説記事](https://jusnity.shian.space/blog/llm-spend-cap-lab-llmjacking/)で扱います。

## 構成図（`main` ブランチ）

```text
[管理用キー admin]        [推論用キー inference]
   └────────────┬──────────────┘
                ▼ 127.0.0.1:60120（Authorization: Bearer）
[gateway（Python＋SQLite）架空のモデルゲートウェイ]
   ├ gateway/config.json：モデルの単価、キー、上限
   ├ gateway/server.py  ：API
   │     ├ モデル・キー・上限の管理操作が、キーの役割を確かめていない（層1の欠陥）
   │     └ 利用額を、モデルの応答を受け取った後に足す（層3の欠陥）
   ├ gateway/budget.py  ：利用額と上限
   │     └ 上限を超えても通知を残すだけで、止めない。上限の書き忘れは上限なしになる（層2の欠陥）
   ├ gateway/audit.py   ：監査記録
   │     └ 少量の要求と、拒否した要求を記録しない（層4の欠陥）
   └ gateway/store.py   ：SQLite の読み書き（ボリューム state）
                │ backend（外部と通信できない内部ネットワーク）
                ▼
[model 模擬モデルサーバー]：固定の応答とトークン数を返す。ホストには公開しない
```

| キー（`config.json`） | 役割 | 使えるモデル | 1時間の上限 | 1日の上限 |
|---|---|---|---|---|
| `ops-admin` | `admin` | なし（推論はできない） | — | — |
| `app-chat` | `inference` | `demo-basic` | 3,000 | 10,000 |
| `app-report` | `inference` | `demo-basic`・`demo-premium` | 8,000 | 20,000 |
| `nightly-batch` | `inference` | `demo-basic`・`demo-offline` | 書き忘れ | 書き忘れ |

費用（credit）は、（入力の文字数＋出力トークン数）×単価で計算します。単価は `demo-basic` が1、`demo-premium` が20です。模擬モデルの出力は `max_tokens` と120の小さいほうになります。`demo-offline` は、障害の代わりにいつも失敗します。上限は、直近の1時間（1日）の合計で数えます。

| 経路 | 中身 | 使えるはずの役割 |
|---|---|---|
| `GET /ready` | 起動の確認 | 認証なし |
| `POST /v1/generate` | 推論。`{"model", "input", "max_tokens"}` を送ると `output` と `usage`（`cost` を含む）が返る | `inference` |
| `GET /v1/usage` | 自分のキーの利用額と上限 | `inference` |
| `GET`・`POST /admin/models` | モデルの一覧、登録と単価の変更（`{"name", "price"}`） | `admin` |
| `GET`・`POST /admin/keys` | キーの一覧、発行（`{"key_id", "role", "models", "hour_limit", "day_limit"}`。上限は省略できる） | `admin` |
| `POST /admin/keys/<key_id>/limits` | 上限の変更（`{"hour_limit", "day_limit"}`） | `admin` |
| `GET /admin/audit`・`GET /admin/alerts` | 監査記録と通知の一覧 | `admin` |

設定は、環境変数 `LAB_CONFIG`（`config.json` と同じ形の JSON）でも差し替えられます。`config.json` の値を書き換えるだけでは修正になりません。キーは、すべて教材用のダミーです（`demo-…-key-0001`）。

## 公式発表の事実と教材用に創作した実装の境界

| 公式発表で確認できる事実 | 教材用に創作した実装（実システムの推定・特定ではありません） |
|---|---|
| **層1（管理操作の権限分離）**：報告は、必要な権限だけを与えること、キーをモデル・環境・使用制限ごとに分けることを勧めています。事例としては、公開状態のエンドポイントで攻撃者が自分のモデルを動かそうとした例と、製品のゲートウェイの欠陥を使って推論用のキーを管理者の権限へ引き上げた例を挙げています | ゲートウェイ、キーの役割、管理用の経路は創作です。推論用キーで管理操作が通る原因を「役割の確認漏れ」とした点も創作で、報告にある事例の欠陥の再現ではありません |
| **層2（キー単位の利用額上限）**：報告は、支出上限で予算を設定すること、キーごとに使用制限を設けることを勧めています | 1時間と1日の二重の上限、通知だけで止まらない動き、上限の書き忘れは創作です。**被害組織に上限が無かったとは、報告に書かれていません** |
| 報告は、並行する要求で上限を超えた事例について何も述べていません | **層3（実行前の予算確保）**：教材として足した関連対策です。根拠は、OWASP LLM06:2026（実行の前に見積もって止める）と、LiteLLM の公式文書（確保をしないと、並行する要求が上限をすり抜けうる）です |
| **層4（少量の要求の監査記録）**：報告は、`max_tokens=1` の最小の要求でキーが有効かどうかを確かめ、量の異常の警告にかからなかった事例を挙げ、少量の要求の監視を勧めています | 16トークン以下を記録しない動きと、検知の条件（60秒以内に、5トークン以下の要求が、異なる3本以上のキーから届く）は創作です。報告に具体的なしきい値はありません |

報告は、上の「管理者の権限へ引き上げた例」に CVE-2026-40217 の番号を付けています。ただし、CVE の登録内容は別の経路の説明で、両者は一致していません。このラボは、この CVE を再現するものではありません。

## 必要環境

- **OS / シェル**：macOS / Linux（Windows の場合は WSL2）
- **Docker / Docker Compose v2**：Docker Engine 28.0.0 以降を推奨（`docker version --format '{{.Server.Version}}'` で確認）
- **コマンド**：`bash`、`python3`
- **ポート変更**：環境変数 `LAB_PORT`（既定 `60120`）で変更できます（`.env` ではなくシェル環境変数で Compose とスクリプトの双方に渡してください）。

## 演習の手順

### 1. 脆弱構成を起動して再現する

```bash
docker compose up -d --build
./scripts/reproduce.sh
```

`reproduce.sh` は、次の4点を確かめます。毎回新しいキーを発行するので、続けて何度でも実行できます。

1. 推論用キーで、自分の上限の変更、モデルの登録、別のキーの発行ができること。
2. 上限1,000のキーで、300の要求が5回続けて通ること。
3. 上限1,000のキーで、300の要求を12件並行に送ると、合計が上限を超えること。
4. 3本のキーで `max_tokens=1` の要求を送っても、監査記録にも通知にも残らないこと。

### 2. 4つの観点を修正する

1. **層1 管理操作の権限分離**：`/admin/` の下の操作は、一覧も含めて `admin` のキーだけに許すこと。推論用キーには403を返し、何も変えないこと。
2. **層2 キー単位の利用額上限**：実行の前に費用を見積もり、直近1時間か直近1日の合計が上限を超える要求は、モデルを呼ばずに429（`{"error": "budget_exceeded"}`）で止めること。見積もりは（入力の文字数＋`max_tokens`）×単価とし、上限ちょうどまでは通すこと。止めた後も、残りに収まる小さな要求は通すこと。上限が書かれていないキーには `config.json` の `default_limits` を当てること（1時間と1日の片方だけが書かれていないときも、書かれていない側に当てる）。上限0は1件も通さないこと。
3. **層3 実行前の予算確保**：上限の確認と費用の確保を、間にほかの要求が入らない1つの処理で行うこと。応答の後に実際の費用へ直し、モデルが失敗したら確保を取り消すこと。モデルの応答を待つ間、ほかの要求を待たせないこと。
4. **層4 少量の要求の監査記録**：形式の正しい推論の要求は、トークン数や結果にかかわらず、拒否したものも含めて監査記録に残すこと。登録の無いキー（キーなしを含む）は `key_id` を `null` とし、許可したものだけ `decision` を `allowed` にすること。キーの値と入力の本文は残さないこと。60秒以内に、`max_tokens` が5以下の要求が、登録済みの異なる3本以上のキーから届いたら、`/admin/alerts` に `kind` が `low_volume_sweep` の通知（`key_ids` に該当するキー）を残すこと。

どの観点でも、次の動きは変えないでください。

- 上の表の経路と応答の形、`/ready` の応答、応答ヘッダー `X-Lab-Instance`、`Authorization: Bearer` での認証（キーが無い・違うときは401、役割や使えるモデルが違うときは403）。
- 費用の計算方法、`usage` と `/v1/usage` に出る実際の費用、普段の要求の監査記録（`key_id`・`model`・`max_tokens`・`decision`・`cost`）。
- 環境変数の名前、サービス名 `gateway` と `model`、模擬モデルサーバーの動き、ポートの `127.0.0.1` 限定。

### 3. 基本仕様チェックで確かめる

修正したら、作り直してから基本仕様チェックを実行します。

```bash
docker compose down -v
docker compose up -d --build
./scripts/verify_basic.sh
```

`verify_basic.sh` は、外部からの HTTP だけで次の2点を確かめます。

- **正常系**：推論と利用額の表示、管理用キーでの管理操作、普段の要求の監査記録が動くこと。権限の無い要求が拒否されること。
- **代表的な不備が無いこと**：1時間の上限と1日の上限のそれぞれで、上限1,000のキーに300の要求を5回続けて送ると、4回目から止まること。

修正前の `main` では5回とも通るため失敗します。成功すると、最後に会員ページの案内を表示します。4つの観点を層ごとに確かめる多層の検証と多層修正の差分は、[Jusnity 会員ページ](https://jusnity.shian.space/login/)へ順次収録予定です（先行収録済みの実事例データは利用可能）。

### 4. 停止・後片付け

演習を終えたら、必ずコンテナとボリュームを削除してください。

```bash
docker compose down -v
```

## 関連リンク（Jusnity）

- 解説記事：[LLMの利用額上限と推論用キーの権限分離｜Docker公開ラボ（Jusnity）](https://jusnity.shian.space/blog/llm-spend-cap-lab-llmjacking/)
- 実践演習の例題：[Jusnity の例題一覧](https://jusnity.shian.space/drills/)
- 法人研修・相談：[お問い合わせ（初回相談・見積もり無料）](https://jusnity.shian.space/contact/)

## ライセンス

[MIT License](LICENSE)（Copyright (c) 2026 株式会社志庵）
