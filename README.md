# Skills
## ソフトウェア開発の工数見積もり

[software-effort-estimate](skills/software-effort-estimate/SKILL.md) は、業務の仮説から機能と作業を分解し、作業行・機能・横断タスク・シナリオ別総時間を一つのHTMLにまとめる Agent Skill です。

Codexではリポジトリを取得し、`skills/software-effort-estimate` ディレクトリを利用するプロジェクトの `.agents/skills/` にコピーすると、`$software-effort-estimate` で呼び出せます。スキルを利用する際の入力・出力は非公開の作業領域に置いてください。

Python 3.9以降の標準ライブラリだけで架空例を試せます。以下はリポジトリのルートから実行します。

```sh
python3 skills/software-effort-estimate/scripts/render.py skills/software-effort-estimate/examples/equipment.json /tmp/equipment-estimate.html
python3 -m unittest discover -s skills/software-effort-estimate/tests
```

改善時は [公開スキルの保守規則](AGENTS.md) を参照してください。
