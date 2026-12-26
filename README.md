# docker-handson

Docker勉強会のハンズオンで使用する，簡易的な分散型SNSである．各参加者が自分のPC上に `app` と `db` の2コンテナを起動し，公開ポート越しに互いの投稿を取得して1つのタイムラインに表示する．中央サーバは無い．

- 仕様：[`docs/spec.md`](docs/spec.md)
- 構成図と通信経路：[`docs/architecture/README.md`](docs/architecture/README.md)
- 参加者向け手順書：[`docs/handson.md`](docs/handson.md)

## Docker関連ファイルの入手

このリポジトリには `Dockerfile`，`.dockerignore`，`compose.yaml` を含めていない．ハンズオンでは，これらは主催者から配布される．受け取ったファイルはリポジトリ直下（この `README.md` と同じ階層）に置く．配布の時期は [`docs/handson.md`](docs/handson.md) を参照する．

## 必要なもの

- Docker（Docker Desktop など）と Docker Compose v2
- 他の参加者と同じネットワークに接続されたPC（Phase 5 で使う）
- 空いているTCPポート1つ（既定は 8080）

## 起動（Docker Compose）

配布された `compose.yaml` をリポジトリ直下に置いてから実行する．
```sh
cp .env.example .env
# .env を開き，NODE_NAME，DB_PASSWORD，PEER_URLS を自分の環境に合わせる
docker compose up -d --build
docker compose ps
curl -fsS http://127.0.0.1:8080/health
```

画面は `http://127.0.0.1:8080/` で開く．`DB_PASSWORD` が未設定の場合，Compose は起動せずにエラーを出す．

停止する．

```sh
docker compose down
```

`docker compose down -v` は名前付きVolumeも削除するため，保存した投稿が失われる．

## 手動での起動（Composeを使わない場合）

ハンズオンでは Phase 1〜5 を手動で進める．ここでは最小限の形だけを示す．手順の全文は [`docs/handson.md`](docs/handson.md) を参照する．

```sh
# 1. ネットワークとVolumeを用意する
docker network create sns-net
docker volume create sns-db-volume

# 2. DBを起動する（ホストへポートを公開しない）
docker run -d --name db --network sns-net \
  -e POSTGRES_DB=sns -e POSTGRES_USER=sns -e POSTGRES_PASSWORD=change-me \
  -v sns-db-volume:/var/lib/postgresql/data postgres:16

# 3. appを起動する（DBへはコンテナ名 db で接続する）
docker run -d --name app --network sns-net -p 8080:8080 \
  -e NODE_NAME=Alice -e APP_PORT=8080 \
  -e DB_HOST=db -e DB_PORT=5432 -e DB_NAME=sns -e DB_USER=sns -e DB_PASSWORD=change-me \
  -e PEER_URLS=http://192.168.1.11:8080 -e PEER_TIMEOUT=3 \
  docker-handson-app
```

イメージは `docker build -t docker-handson-app .` で作成する（配布された `Dockerfile` を使う）．`app` はDBが無くても起動し，DBに接続できない間は画面と `/health` にその状態を表示する．

## 環境変数

| 環境変数 | 既定値 | 説明 |
| --- | --- | --- |
| `NODE_NAME` | anonymous | 投稿者名として表示されるSNSの名前 |
| `APP_PORT` | 8080 | コンテナ内の待受ポート．Composeではホストにも同じ番号で公開する |
| `DB_HOST` | db | DBコンテナのホスト名 |
| `DB_PORT` | 5432 | DBのポート番号 |
| `DB_NAME` | sns | データベース名 |
| `DB_USER` | sns | DBユーザ名 |
| `DB_PASSWORD` | （空） | DBパスワード．Composeでは必須 |
| `PEER_URLS` | （空） | 通信先SNSのURL．カンマ区切りで複数指定する |
| `PEER_TIMEOUT` | 3 | 通信先SNSへのタイムアウト秒数 |

`PEER_URLS` が空でも，自分の投稿と閲覧はできる．

## API

| メソッド | エンドポイント | 役割 |
| --- | --- | --- |
| GET | `/` | 画面を返す |
| GET | `/api/posts/local` | 自身のDBにある投稿だけを返す |
| POST | `/api/posts` | 投稿を保存する（`{"content": "..."}`） |
| GET | `/api/timeline` | 自身と他のSNSの投稿を統合して返す |
| GET | `/health` | アプリとDBの稼働状態を返す（DB障害時は503） |

```sh
curl -fsS -X POST http://127.0.0.1:8080/api/posts \
  -H 'Content-Type: application/json' \
  -d '{"content":"はじめての投稿"}'
curl -fsS http://127.0.0.1:8080/api/timeline
```

レスポンスの詳細は [`docs/spec.md`](docs/spec.md) の第4.5節を参照する．

## 開発

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

DockerイメージとCompose構成の検証は，配布された `Dockerfile` と `compose.yaml` をリポジトリ直下に置いた状態で行う．

```sh
docker build -t docker-handson-app .
docker compose config --quiet
```

単体テストはネットワークと実DBから分離しており，DBとピア通信は差し替えている．PostgreSQL固有の挙動とコンテナ間通信は，実際にコンテナを起動して確認する．

## ディレクトリ構成

```text
app/
├── __init__.py       # Flaskアプリの生成
├── __main__.py       # 起動（python -m app）
├── config.py         # 環境変数の読み込みと検証
├── routes.py         # ルーティング，入力検証，レスポンス
├── db.py             # DB接続，スキーマ初期化，投稿の保存・取得
├── peers.py          # 他のSNSからの投稿取得
├── timeline.py       # 投稿の統合，重複除去，整列
├── templates/        # 画面
└── static/           # CSSとJavaScript
tests/                # 単体テスト，APIテスト，ピア通信テスト
docs/                 # 仕様書，構成図，ハンズオン手順書
```

DBのポートはホストに公開しない．`app` だけが `-p` で公開され，他の参加者はそのポートへ接続する．本サービスは信頼できる参加者間の閉じたネットワークでの利用を前提とし，インターネットへの公開は想定しない．
