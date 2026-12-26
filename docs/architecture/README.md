# アーキテクチャ構成

[`spec.md`](../spec.md) のシステム構成を図示したものである．各参加者が独立した app と db を持ち，中央サーバも共有DBも存在しない．

![分散型SNSの構成](distributed-sns.png)

- `distributed-sns.html`：ライト/ダークを切り替えられる単体のHTML（画像とフォントを内包し，オフラインで開ける）
- `distributed-sns.png` / `distributed-sns-dark.png`：上と同じ図の画像

## 構成要素

| 要素 | 図での表記 | 内容 |
| --- | --- | --- |
| 参加者のPC | 参加者A のPC（192.168.1.10） | ブラウザとDockerホストを兼ねる．IPアドレスは例 |
| Docker Network | Docker Network（sns-net） | ユーザー定義ネットワーク．app は db をコンテナ名 `db` で名前解決する |
| app | app / Flask · :8080 | Web画面の提供，投稿の保存，他のSNSとの通信を行う．ホストへポートを公開する唯一のコンテナ |
| db | db / PostgreSQL · 5432 | 自身のSNSへの投稿だけを保存する．ホストへポートを公開しない |
| Docker Volume | Docker Volume / sns-db-volume | db のデータディレクトリに接続する名前付きVolume．dbを作り直しても投稿が残る |

## 通信経路

| 経路 | プロトコル | 備考 |
| --- | --- | --- |
| ブラウザ → app | HTTP（公開ポート） | `http://127.0.0.1:8080`．画面とAPIはこの経路だけで完結する |
| app → db | SQL（コンテナ内） | 宛先は `DB_HOST=db`．`localhost` やコンテナの固定IPを使わない |
| app → 相手の app | HTTP（ホスト間） | `PEER_URLS` に指定した `http://<相手のIP>:<公開ポート>` へ `/api/posts/local` を要求する |
| db → Volume | マウント | データの永続化．Volumeを接続し直せば同じ投稿を参照できる |

ブラウザは自身のSNSのAPIだけを呼び出す．相手のSNSの画面へは遷移せず，ピアとの通信はすべて app のバックエンドが行う．

## タイムライン取得の流れ

`GET /api/timeline` は，自身の投稿と各参加者の投稿を統合する．相手の `/api/timeline` は呼び出さないため，投稿の再配布や再帰的な通信は起きない．

```mermaid
sequenceDiagram
    participant B as ブラウザ
    participant A as app（自分）
    participant D as db（自分）
    participant P as app（相手）
    B->>A: GET /api/timeline
    A->>D: 自分の投稿を取得（最新50件）
    par 通信先ごとに並行して実行
        A->>P: GET /api/posts/local（PEER_TIMEOUT で打ち切り）
        P-->>A: 相手のDBにある投稿だけを返す
    end
    A->>A: 統合して投稿IDで重複除去，投稿日時の降順に整列
    A-->>B: 統合した投稿と通信先のエラー情報
```

`POST /api/posts` は自身のdbにだけ書き込む．相手から取得した投稿はメモリ上で統合するだけで，自身のdbには保存しない．

## 障害時の挙動

- 相手のSNSが停止している，または `PEER_TIMEOUT` を超えた場合も，自身のSNSは動作を続ける．取得できなかった通信先は，URLとエラーを画面に表示する．
- 自身のdbに接続できない場合は，投稿の保存・取得の失敗を画面に表示する．ピアの障害と混同しない．
- appはdbが無い状態でも起動し，画面を返す（Phase 1 で確認する挙動）．

## この図が表さないもの

図は実行時の構成だけを示す．以下は [`spec.md`](../spec.md) と，別途作成するハンズオン手順書で扱う．

- Phase 1〜6 の作業順序と各段階で実行するDockerコマンド
- `compose.yaml` の設定項目（サービス定義，healthcheck，環境変数の受け渡し）
- 各APIのレスポンスJSONの詳細（[`spec.md`](../spec.md) の第4.5節に記載）

## 図の更新

`distributed-sns.html` が唯一の原本である．画像とフォントはデータURIとして埋め込んであるため，この1ファイルを編集して開き直せば反映される．画像を作り直す場合は，同じHTMLをブラウザで開いて撮り直す．

アイコンは svgl と Lucide のものを使用している．各ロゴはそれぞれの権利者に帰属する．
