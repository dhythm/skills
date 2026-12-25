# 動画プロジェクトごとの初回設定

## プロジェクトに取り込む

Node.js 24.2 以降と OS の資格情報ストアを使う。macOS ではログインキーチェーンを利用する。グローバルインストールは不要。動画プロジェクトのルートで、利用するエージェントに合わせて配置先を選ぶ。Claude Code の場合は `.claude/skills/youtube-upload` に置き換える。

```sh
SKILL=.agents/skills/youtube-upload
mkdir -p "$SKILL"
rsync -a --exclude node_modules/ /path/to/skills/skills/youtube-upload/ "$SKILL/"
npm ci --prefix "$SKILL" --omit=dev --ignore-scripts
YT="$SKILL/scripts/youtube.ts"
node "$YT" --help
```

スキルを取り込み済みならコピーは不要。依存関係は各コピー内に入る。更新や別の Mac での取得後も同じ `npm ci` が使える。リポジトリに含めるのはスキルのソースとロックファイルで、`node_modules/` は除外する。新しいターミナルでは `SKILL` と `YT` を再設定する。

## プロジェクト直下の設定

`youtube-upload.json` を動画プロジェクトのルートに作る。最小構成は次のとおり。[YouTube の詳細設定](https://www.youtube.com/account_advanced) に表示されるチャンネル ID を使う。ハンドルやユーザー ID は使わない。

```json
{
  "channelId": "UCから始まる24文字のチャンネルID"
}
```

- 投稿先を非公開にする場合は、先に動画プロジェクトの `.gitignore` に `/youtube-upload.json` を追加する。共有する場合も秘密情報は入れない。
- 動画ごとに共通する申告だけ、任意で `madeForKids` と `syntheticMedia` を真偽値で追加できる。コマンドの指定が優先される。
- 設定は実行ディレクトリからだけ読み込む。親ディレクトリや直前に使ったチャンネルへのフォールバックはない。チャンネル ID が異なれば別々に認証する。同じ OS ユーザーで同じチャンネルを指定したプロジェクトは認証を共有する。

## ログイン前に試す

プレビューだけなら上の `npm ci` と次の OAuth 認証を省略できる。以下はローカルのファイルと入力値だけを検証する。動画の再生可否、チャンネルの所有権、投稿の可否は確認しない。

```sh
node "$YT" upload --video ./movie.mp4 --title '投稿テスト'
node "$YT" publish --id example1234 --publish-at '2030-05-01T19:00:00+09:00'
```

`preview: true` が表示されれば未送信。予約の例には架空の動画 ID を使っている。実際にはアップロード結果の ID と希望する未来の時刻を使う。

## 初回の OAuth 認証

1. [Google Cloud](https://console.cloud.google.com/) でプロジェクトを選び、[YouTube Data API v3](https://console.cloud.google.com/apis/library/youtube.googleapis.com) を有効にする。Google Auth Platform でアプリ情報と対象ユーザーを設定し、外部テスト中は本人をテストユーザーに追加する。
2. [クライアント](https://console.cloud.google.com/auth/clients) で「デスクトップ アプリ」の OAuth クライアントを作る。JSON はダウンロード時から Git 管理外に置き、本人だけが読めるようにする。認証に使う Mac のローカルターミナルで次を実行し、ブラウザで投稿先を選ぶ。ファイル名は手元のものに置き換える。

```sh
node "$YT" auth --client-file "$HOME/Downloads/client_secret_example.json"
node "$YT" channel
```

3. 表示された名前・ID と設定を照合する。通常の権限は `youtube.upload` と `youtube.readonly`。後者はチャンネル照合と動画の処理確認に使う。公開・予約も CLI で行う場合のみ、より広い編集・削除権限を含む `youtube.force-ssl` に同意する。初回に `--allow-publish` を付けるか、後から `node "$YT" auth --allow-publish` で切り替えられる。公開を Studio で行うなら不要。

クライアント ID、クライアントシークレット、更新トークンは OS の資格情報ストア（サービス `com.dhythm.youtube-upload`、アカウントはチャンネル ID）に保存する。元のダウンロードファイルは自動削除しない。アクセストークンはメモリ内だけで更新する。キーチェーンは同じ OS ユーザーの信頼できないコードからの隔離を保証しない。実行するスキルの出所と更新差分を確認する。

## 再認証と復旧

- 外部向けのテスト中は通常7日で更新トークンが失効する。`node "$YT" auth` で再認証する。公開機能を使い続ける場合は `--allow-publish` も指定する。
- `node "$YT" logout` は該当チャンネルの保存情報をこの OS ユーザーから削除する。同じチャンネルを使う他のプロジェクトにも影響する。Google 側の許可を取り消すには [アカウントの接続管理](https://myaccount.google.com/connections) を使う。
- アップロードは同一プロセス内で分割転送し、一時的な障害時に受信済み位置を確認する。終了後はセッション URL を保持しない。再投稿の前に Studio を確認する。
- サムネイルは PNG / JPEG、通常最大50 MiB（Movies は2 MiB）。失敗時はチャンネルのカスタムサムネイル利用資格も確認する。

公式資料は [デスクトップ OAuth](https://developers.google.com/identity/protocols/oauth2/native-app)、[更新トークンの期限](https://developers.google.com/identity/protocols/oauth2#expiration)、[分割転送](https://developers.google.com/youtube/data/guides/using_resumable_upload_protocol)、[サムネイル](https://developers.google.com/youtube/data/reference/rest/v3/thumbnails/set)、[公開設定](https://developers.google.com/youtube/data/reference/rest/v3/videos#status.publishAt)、[動画の更新](https://developers.google.com/youtube/data/reference/rest/v3/videos/update) を参照。
