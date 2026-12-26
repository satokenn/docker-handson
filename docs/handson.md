# ハンズオン手順書

Docker初心者向けの，分散型SNSを自分のPCに構築する手順である．所要時間は120分程度を想定する．仕様は [`spec.md`](spec.md)，完成形の構成図は [`architecture/README.md`](architecture/README.md) を参照する．

この手順書では，1台のSNSを自分のPCに手動で組み立て（Phase 1〜5），最後にDocker Composeで同じ構成をまとめる（Phase 6）．アプリケーションの実装は変更しない．

```text
Phase 1  アプリだけを起動する（DBはまだ無い）
Phase 2  DBを起動する（アプリとはまだつながっていない）
Phase 3  ネットワークでアプリとDBをつなぐ
Phase 4  Volumeでデータを永続化する
Phase 5  他の参加者のSNSとつながる
Phase 6  Docker Composeでまとめる
```

## 事前準備

- Docker Desktop（または Docker Engine と Docker Compose v2）をインストールしておく．
- このリポジトリを取得し，そのディレクトリで作業する．以下のコマンドはすべてリポジトリ直下で実行する．
- `Dockerfile` は Phase 1 で，`compose.yaml` は Phase 6 で，主催者から配布される．受け取ったファイルはリポジトリ直下（この手順書と同じ階層）に置く．配布されるまでは自分で用意しないこと．
- 他の参加者と同じネットワークに接続したPCを用意する（Phase 5 で使う）．
- Windowsでは，コマンドをWSLのターミナルで実行する．コマンドプロンプトやPowerShellでは，行末の `\` で改行したコマンドが動かない．
- コマンド中の `NODE_NAME=Alice` の `Alice` は，自分の名前に置き換える．全員が `Alice` のままだと，Phase 5 で誰の投稿か区別できない．
- コンテナ名は `app`，`db`，ネットワーク名は `sns-net`，Volume名は `sns-db-volume` を使う．以前にこの手順を試したことがある場合は，次のコマンドで削除しておく．前回の投稿も消える．初めての場合は実行しなくてよい．

```sh
docker rm -f app db
docker network rm sns-net
docker volume rm sns-db-volume
```

`No such container` や `not found` と表示されたものは，もともと存在しないだけなので問題ない．

## Phase 1：アプリケーションの起動

### 目的

Dockerfileからイメージを作り，コンテナとして起動する．DBが無くてもアプリが起動し，投稿の保存に失敗することを確認する．

### 前のPhaseからの差分

何もないところから始める．この時点ではDBコンテナは存在しない．

### 実行するコマンド

```sh
# 配布されたDockerfileをリポジトリ直下に置いてから実行する
# Dockerfileからイメージを作る
docker build -t docker-handson-app .

# 作られたイメージを確認する
docker image ls docker-handson-app

# コンテナとして起動する（ポート8080をホストへ公開）
docker run -d --name app -p 8080:8080 -e NODE_NAME=Alice docker-handson-app

# 起動しているか確認する
docker ps

# ログを見る
docker logs app
```

### 期待される結果

- `docker image ls` に `docker-handson-app` が表示される．
- `docker ps` の PORTS に `0.0.0.0:8080->8080/tcp` が出る．
- ブラウザで `http://127.0.0.1:8080/` を開くと，`Alice のSNS` の画面が表示される．画面上部に「このSNSは自分のPC上で動作しています」と出る．
- 画面の「通信先SNSの接続状況」に `データベースに接続できません: ...` と表示される．
- 文字を入力して投稿ボタンを押すと，`投稿できませんでした: ...` と表示される．保存はできないが，画面は動いている．

`/health` はDBに接続できないため503を返す．

```sh
curl -i http://127.0.0.1:8080/health
```

```text
HTTP/1.1 503 SERVICE UNAVAILABLE
{"db":"error","db_error":"database error: [Errno -2] Name or service not known","node":"Alice","status":"degraded"}
```

### つまずきやすい点

- `docker run` の `-d` を忘れるとフォアグラウンドで動き続け，プロンプトが戻らない．止めるときは `Ctrl+C`，または `docker stop app`．
- `-e NODE_NAME=Alice` を変えると画面のSNS名が変わる．この値はコンテナを作るときに決まるため，後から環境変数だけを変えることはできない（コンテナを作り直す）．
- `DB_HOST` を指定していないが，アプリの既定値は `db` である．この時点では `db` という名前のコンテナが無いため，名前解決に失敗している．

## Phase 2：データベースの起動

### 目的

PostgreSQLのイメージを取得し，DBコンテナを起動する．この時点ではアプリとはつながっていないことも確認する．

### 前のPhaseからの差分

DBコンテナを追加する．ネットワークとVolumeはまだ使わない．

### 実行するコマンド

```sh
# PostgreSQLのイメージを取得する
docker pull postgres:16

# DBコンテナを起動する（ホストへポートは公開しない）
docker run -d --name db \
  -e POSTGRES_DB=sns \
  -e POSTGRES_USER=sns \
  -e POSTGRES_PASSWORD=change-me \
  postgres:16

# 起動を確認する
docker ps
docker logs db

# DBの中に入って，テーブルを確認する
docker exec -it db psql -U sns -d sns -c '\dt'
```

### 期待される結果

- `docker logs db` の最後に `database system is ready to accept connections` が出る．
- `docker ps` の PORTS は `5432/tcp` とだけ表示され，ホスト側のポートは公開されていない．
- `\dt` は `Did not find any relations.` を返す．テーブルはアプリが初めてDBに接続したときに作られる．
- この時点で `http://127.0.0.1:8080/health` は，まだ503のままである．

### つまずきやすい点

- パスワード `change-me` はこの手順書の例である．好きな値にしてよいが，Phase 3 以降でアプリに渡す `DB_PASSWORD` と必ず同じ値にする．
- `docker logs db` に `database system is ready` が出るまで数秒かかる．すぐに接続するとまだ失敗することがある．
- `-v` を付けずに起動したため，データは名前のないVolumeに入る．Phase 4 でこの扱いを確認する．

## Phase 3：コンテナ間通信

### 目的

ユーザー定義のDocker Networkを作り，アプリからDBへ「コンテナ名」で接続できるようにする．投稿が保存されることを確認する．

### 前のPhaseからの差分

ネットワーク `sns-net` を作り，`app` と `db` を接続する．アプリにはDBの接続先を環境変数で渡す．

### 実行するコマンド

```sh
# ユーザー定義のネットワークを作る
docker network create sns-net

# 既存のコンテナをネットワークに接続する
docker network connect sns-net db
docker network connect sns-net app

# ネットワークの中身を確認する（Containers に app と db が入る）
docker network inspect sns-net
```

`docker network connect` はネットワークの接続だけを変える．アプリが持つ環境変数はコンテナを作ったときのままなので，DBのパスワードが空のままであり，このままでは接続に失敗する．環境変数を変えるにはコンテナを作り直す．

```sh
# アプリを作り直す（DBの接続先とパスワードを渡す）
docker rm -f app
docker run -d --name app --network sns-net -p 8080:8080 \
  -e NODE_NAME=Alice -e APP_PORT=8080 \
  -e DB_HOST=db -e DB_PORT=5432 -e DB_NAME=sns -e DB_USER=sns -e DB_PASSWORD=change-me \
  docker-handson-app
```

### 期待される結果

```sh
curl -fsS http://127.0.0.1:8080/health
# {"db":"ok","db_error":null,"node":"Alice","status":"ok"}
```

画面から投稿すると「投稿しました．」と表示され，タイムラインに自分の投稿が出る．DBにも行が入っている．

```sh
docker exec -it db psql -U sns -d sns -c 'select id, author, content, created_at from posts;'
```

`docker network inspect sns-net` の `Containers` に `app` と `db` が並び，同じネットワークに入っていることが分かる．アプリは `localhost` ではなくコンテナ名 `db` を宛先にしている点が重要である．

### つまずきやすい点

- `DB_HOST=localhost` や固定IPを指定すると失敗する．コンテナの中の `localhost` はそのコンテナ自身を指す．
- `DB_PASSWORD` がDBの `POSTGRES_PASSWORD` と違うと，`password authentication failed` になる．
- アプリをネットワークへ接続しただけで環境変数が変わると思い込むと，原因が分かりにくい．環境変数は起動時に固定される．

## Phase 4：データの永続化

### 目的

DBコンテナを削除するとデータが失われることを確認し，名前付きVolumeで解決する．

### 前のPhaseからの差分

DBコンテナに名前付きVolumeを接続する．

### 実行するコマンド

```sh
# DBコンテナを削除する（投稿が消えることを確認する）
docker rm -f db

# 同じ設定でもう一度起動する（Volumeは指定しない）
docker run -d --name db --network sns-net \
  -e POSTGRES_DB=sns -e POSTGRES_USER=sns -e POSTGRES_PASSWORD=change-me \
  postgres:16

# 少し待ってから，画面を再読み込みする（投稿が消えている）
curl -fsS http://127.0.0.1:8080/api/posts/local
# {"node":"Alice","posts":[]}
```

ここまでのデータは，コンテナと一緒に作られた名前のないVolumeに入っていた．コンテナを削除すると，そのVolumeは使われなくなる．

次に，名前付きVolumeを使って同じ操作をやり直す．

```sh
# 名前付きVolumeを作る
docker volume create sns-db-volume
docker volume ls
docker volume inspect sns-db-volume

# DBを作り直し，作ったVolumeをデータディレクトリに接続する
docker rm -f db
docker run -d --name db --network sns-net \
  -e POSTGRES_DB=sns -e POSTGRES_USER=sns -e POSTGRES_PASSWORD=change-me \
  -v sns-db-volume:/var/lib/postgresql/data \
  postgres:16
```

投稿を1件保存してから，DBコンテナだけを削除して作り直す．

```sh
docker rm -f db
docker run -d --name db --network sns-net \
  -e POSTGRES_DB=sns -e POSTGRES_USER=sns -e POSTGRES_PASSWORD=change-me \
  -v sns-db-volume:/var/lib/postgresql/data \
  postgres:16
```

### 期待される結果

- Volumeを使う前は，DBコンテナを作り直すと投稿が消える．
- 名前付きVolumeを接続した後は，DBコンテナを作り直しても投稿が残る．`curl -fsS http://127.0.0.1:8080/api/posts/local` に前の投稿が含まれる．
- アプリは再起動していないが，DBが戻れば自動的に接続できる（`/health` が200に戻る）．

### つまずきやすい点

- マウント先はイメージによって異なる．`postgres:16` では `/var/lib/postgresql/data` である．別のバージョンを使う場合は確認する．
- `docker volume ls` には，名前のないVolumeが長い英数字の名前で残る．このハンズオンの動作には影響しないので，そのままでよい．
- `docker rm -v` や `docker compose down -v` はVolumeも削除する．投稿が消える操作であることを意識する．

## Phase 5：参加者間のサービス連携

### 目的

公開ポートを通じて，他の参加者のSNSから投稿を取得できるようにする．自分のタイムラインに他の参加者の投稿が表示されることを確認する．

### 前のPhaseからの差分

`PEER_URLS` を設定してアプリを起動し直す．他の参加者と相互に設定する．

### 実行するコマンド

まず，自分のPCのIPアドレスを調べる．

```sh
# macOS
ipconfig getifaddr en0

# Linux
hostname -I

# Windows（コマンドプロンプト）
ipconfig
```

調べたIPアドレスと公開ポートを，他の参加者に伝える．アプリは `-p` でポートを公開しているため，他のPCから次のように叩けることを確認する．

```sh
# 他の参加者のPCから実行する（IPは相手のもの）
curl -fsS http://192.168.1.10:8080/api/posts/local
```

自分のアプリを，通信先を指定して作り直す．`PEER_URLS` の `192.168.1.11` は，相手から教えてもらったIPアドレスに置き換える．

```sh
docker rm -f app
docker run -d --name app --network sns-net -p 8080:8080 \
  -e NODE_NAME=Alice -e APP_PORT=8080 \
  -e DB_HOST=db -e DB_PORT=5432 -e DB_NAME=sns -e DB_USER=sns -e DB_PASSWORD=change-me \
  -e PEER_URLS=http://192.168.1.11:8080 -e PEER_TIMEOUT=3 \
  docker-handson-app
```

### 期待される結果

- 自分の画面のタイムラインに，他の参加者の投稿が投稿元の名前付きで表示される．
- 「通信先SNSの接続状況」に `接続OK（n件）` と表示される．
- 相手のSNSが停止している場合は `接続エラー` と理由が表示され，自分の投稿は表示され続ける．

```sh
curl -fsS http://127.0.0.1:8080/api/timeline
```

`posts` に自分の投稿と他の参加者の投稿が新しい順で並び，`peers` に通信先ごとの成否が出る．

### つまずきやすい点

- `PEER_URLS` は自分から相手への設定である．自分が相手の投稿を見るには自分の `PEER_URLS`，相手が自分の投稿を見るには相手の `PEER_URLS` が必要になる．片方だけでは相互には見えない．
- 複数の通信先を指定する場合はカンマ区切りにする．`PEER_URLS=http://192.168.1.11:8080,http://192.168.1.12:8080`（空白を入れない）．
- 相手のPCのファイアウォールが8080番を塞いでいると接続できない．同じネットワークに接続しているかも確認する．
- 相手が応答しない場合，`PEER_TIMEOUT` 秒で打ち切られる．複数の通信先があっても，待ち時間は合計されない（並行して問い合わせる）．

## Phase 6：Docker Composeによる構成管理

### 目的

Phase 1〜5 で手動で行った設定を `compose.yaml` にまとめ，1つのコマンドで同じ構成を再現する．

### 前のPhaseからの差分

手動で起動したコンテナを片付け，Composeで同じ構成を作る．主催者から配布される `compose.yaml` を使う．Phase 4 で作った `sns-db-volume` をそのまま使うため，これまでの投稿は残る．

```sh
# 手動で作ったコンテナとネットワークを片付ける（Volumeは残す）
docker rm -f app db
docker network rm sns-net
```

### 実行するコマンド

```sh
# 設定ファイルを作る
cp .env.example .env
```

`.env` を開き，次の値を自分の環境に合わせる．`DB_PASSWORD` には，Phase 4 でDBを起動したときの `POSTGRES_PASSWORD` と同じ値を書く．

```dotenv
NODE_NAME=Alice
APP_PORT=8080
DB_PASSWORD=change-me
PEER_URLS=http://192.168.1.11:8080
PEER_TIMEOUT=3
```

```sh
# 定義を確認する（構文誤りがあればここで分かる）
docker compose config --quiet

# ビルドして起動する
docker compose up -d --build

# 状態を見る
docker compose ps
docker compose logs app

# 動作を確認する
curl -fsS http://127.0.0.1:8080/health
curl -fsS http://127.0.0.1:8080/api/timeline
```

ブラウザで画面を開き，Phase 5 までの投稿が残っていることを確認する．確認できたら，停止と再起動を試す．

```sh
# 停止する（コンテナとネットワークは消え，Volumeは残る）
docker compose down

# もう一度起動する
docker compose up -d
```

### compose.yaml の読み方

| 項目 | 役割 |
| --- | --- |
| `services.app` | アプリのコンテナ．`build: .` でリポジトリの Dockerfile から作る |
| `services.app.ports` | `8080:8080`．ホストへ公開する唯一のポート |
| `services.app.environment` | `.env` の値をコンテナへ渡す．`DB_HOST` は `db` 固定 |
| `services.app.depends_on` | `db` が healthy になるまで待ってから起動する |
| `services.db.image` | `postgres:16`．ポートは公開しない |
| `services.db.volumes` | `sns-db-volume` をデータディレクトリへ接続する |
| `services.db.healthcheck` | `pg_isready` でDBの起動を判定する |
| `networks.sns-net` | 2つのコンテナが名前で解決し合うネットワーク |
| `volumes.sns-db-volume` | 投稿を残す名前付きVolume．`name` の指定により，Phase 4 で作ったものを使う |

### 期待される結果

- `docker compose ps` に `app` と `db` が表示され，`db` は `healthy` になる．
- Phase 5 と同じように，画面で投稿でき，他の参加者の投稿が表示される．
- `docker compose down` で停止した後，もう一度 `docker compose up -d` しても投稿が残っている（Volumeが引き継がれる）．
- `docker compose down -v` を実行するとVolumeも削除され，投稿が消える．

### つまずきやすい点

- 起動時に `volume "sns-db-volume" already exists but was not created by Docker Compose` という警告が出る．Phase 4 で手動で作ったVolumeを使っているためであり，問題ない．
- 画面に `password authentication failed` と出る場合は，`.env` の `DB_PASSWORD` が Phase 4 のパスワードと違う．`.env` を直して，もう一度 `docker compose up -d` を実行する．
- `DB_PASSWORD` が `.env` に無いと，Composeは起動せずに `required variable DB_PASSWORD is missing a value` と表示する．これはパスワードを空のまま起動しないための仕様である．
- `docker compose down` と `docker compose down -v` は別物である．`-v` はデータを消す．
- 手動で起動した `app` が残っていると，ポート8080が競合する．`docker ps` で確認し，`docker rm -f app` で消してから実行する．

## 後片付け

```sh
docker compose down

# Volumeも消す場合（投稿が失われる）
docker compose down -v

# イメージを消す場合
docker image rm docker-handson-app
```

## 付録A：環境変数

| 環境変数 | 既定値 | 説明 |
| --- | --- | --- |
| `NODE_NAME` | anonymous | 投稿者名として表示されるSNSの名前 |
| `APP_PORT` | 8080 | コンテナ内の待受ポート |
| `DB_HOST` | db | DBコンテナのホスト名（コンテナ名） |
| `DB_PORT` | 5432 | DBのポート番号 |
| `DB_NAME` | sns | データベース名 |
| `DB_USER` | sns | DBユーザ名 |
| `DB_PASSWORD` | （空） | DBパスワード．`POSTGRES_PASSWORD` と同じ値にする |
| `PEER_URLS` | （空） | 通信先SNSのURL．カンマ区切りで複数指定できる |
| `PEER_TIMEOUT` | 3 | 通信先SNSへのタイムアウト秒数 |

## 付録B：APIの動作確認

```sh
# 投稿する
curl -i -X POST http://127.0.0.1:8080/api/posts \
  -H 'Content-Type: application/json' \
  -d '{"content":"はじめての投稿"}'

# 自分のSNSの投稿だけを取得する（他の参加者からも叩ける）
curl -fsS http://127.0.0.1:8080/api/posts/local

# 他のSNSの投稿を統合して取得する
curl -fsS http://127.0.0.1:8080/api/timeline

# 稼働状態を確認する（DB障害時は503）
curl -i http://127.0.0.1:8080/health
```

`POST /api/posts` は，内容が空・空白のみ・500文字を超える場合に400を返す．DBに接続できない場合は503を返し，保存できていないのに成功を返すことはない．

## 付録C：困ったときは

| 症状 | 確認すること |
| --- | --- |
| `port is already allocated` | 同じポートを使っているコンテナが残っている．`docker ps` で確認し，`docker rm -f <名前>` で消す． |
| 画面に「データベースに接続できません」 | `DB_HOST` が `db` か，同じネットワークにいるか，`DB_PASSWORD` が正しいかを確認する．`docker logs app` と `docker logs db` を見る（Phase 6 では `docker compose logs app` と `docker compose logs db`）． |
| `/health` が503のまま | DBが起動しきっていない可能性がある．`docker logs db` で `ready to accept connections` を待つ． |
| 投稿が保存されない | DBに接続できていない．テーブルは初回接続時に作られるため，接続できていないと `posts` テーブルも存在しない． |
| 相手の投稿が出ない | 自分の `PEER_URLS` が相手のIPとポートを指しているか，相手が起動しているか，ファイアウォールで塞がれていないかを確認する．画面の「通信先SNSの接続状況」に理由が出る． |
| `接続エラー: timeout after 3.0s` | 相手が応答していない．`PEER_TIMEOUT` を延ばすか，`curl` で相手の `/api/posts/local` を直接叩いて切り分ける． |
| Composeが起動しない | `.env` に `DB_PASSWORD` があるか，`docker compose config --quiet` で定義の誤りが無いかを確認する． |
