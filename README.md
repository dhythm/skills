# dhythm Skills

| スキル | 用途 |
| --- | --- |
| [youtube-upload](skills/youtube-upload/SKILL.md) | YouTube への非公開アップロード、サムネイル設定、公開・予約 |
| [jetcut-caption](skills/jetcut-caption/SKILL.md) | 動画の無音カットと字幕生成 |
| [software-effort-estimate](skills/software-effort-estimate/SKILL.md) | ソフトウェア開発の工数見積もり |
| [service-specification](skills/service-specification/SKILL.md) | 実装済みサービスの仕様書作成 |
| [development-document](skills/development-document/SKILL.md) | プロトタイプを起点にした開発用ドキュメント作成 |

## YouTube 投稿

[youtube-upload](skills/youtube-upload/SKILL.md) は動画プロジェクトごとに `.agents/skills/`（Codex）または `.claude/skills/`（Claude Code）へ取り込みます。[初回設定](skills/youtube-upload/references/setup.md) で投稿先のチャンネル ID を指定し、ブラウザで Google にログインします。認証情報は OS の資格情報ストアに保存します。

「`$youtube-upload` で完成動画のタイトルと概要欄を作って、非公開でアップロードして」のように依頼できます。公開・限定公開・予約は動画 ID を指定して別途実行します。

## ドキュメントの構成図

見積もり・開発用ドキュメント・サービス仕様書には、業務フローとは別に**システム構成図**を必ず掲載します。接続経路が分かるときは**ネットワーク構成図**も掲載し、公開入口、サーバーの配置、非公開領域、通信方式や外部接続を示します。経路が不明なときは、その理由と前提を明記します。

[開発用ドキュメントの見本](skills/development-document/references/example.html) では両方の図を確認できます。HTMLをダウンロードしてブラウザで開き、目次から「システム・ネットワーク構成図」に進んでください。構成図はHTMLに埋め込んだSVGで、オフラインでも読めます。作図にはPython 3.9以降の標準ライブラリを使います。

## ソフトウェア開発の工数見積もり

[software-effort-estimate](skills/software-effort-estimate/SKILL.md) は、業務の仮説から機能と作業を分解し、作業行・機能・横断タスク・シナリオ別総時間を一つのHTMLにまとめる Agent Skill です。

[架空データの完成HTML見本](skills/software-effort-estimate/references/example-estimate.html) は、GitHubのファイル画面から **Download raw file** で保存し、ブラウザで開けます。機能の小計から作業内訳、業務フローから該当作業へ移動できます。

Codexではリポジトリを取得し、`skills/software-effort-estimate` ディレクトリを利用するプロジェクトの `.agents/skills/` にコピーすると、`$software-effort-estimate` で呼び出せます。スキルを利用する際の入力・出力は非公開の作業領域に置いてください。

Python 3.9以降の標準ライブラリだけで架空例を試せます。以下はリポジトリのルートから実行します。

```sh
python3 skills/software-effort-estimate/scripts/render.py skills/software-effort-estimate/examples/equipment.json /tmp/equipment-estimate.html
python3 -m unittest discover -s skills/software-effort-estimate/tests
```

改善時は [公開スキルの保守規則](AGENTS.md) を参照してください。

## 実装済みサービスの仕様書

[service-specification](skills/service-specification/SKILL.md) は、実装とテスト記録から業務フローと機能別仕様を起こし、設計・DB・環境・非機能・工数付きの申し送りを単一のHTMLにまとめる Agent Skill です。[完成HTML見本](skills/service-specification/references/example.html)

`skills/service-specification` をプロジェクトの `.agents/skills/` にコピーし、`$service-specification` で呼び出せます。「この版の実装から、業務担当者が受入確認に使えるサービス仕様書を作って」のように対象版と用途を伝えます。

## プロトタイプを起点にした開発用ドキュメント

[development-document](skills/development-document/SKILL.md) は、業務担当者と開発者が「いま何があり、公開までに何を作り、何を確かめるか」を読み合わせるためのスキルです。現行実装、初期公開の機能と横断作業、必要に応じた公開後の対応を順に示し、想定時間と担当別の業務フローを一つのHTMLにまとめます。[架空の観測枠割当サービスの完成見本](skills/development-document/references/example.html)

`skills/development-document` をプロジェクトの `.agents/skills/` にコピーし、`$development-document このプロトタイプを基に、初期公開までの作業と想定時間を読み合わせたい` のように依頼します。
