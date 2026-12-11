# 台帳の仕様（v1）

JSONの最小実例は ../examples/equipment.json。作業時間は0以上の整数で、下限、基準、上限の順。対象外はシナリオ名を省略し、未調査の時間をゼロとして扱わない。未調査の範囲は assumptions に明記する。1件以上のシナリオを定義する。

| フィールド | 記載内容 |
|---|---|
| title, assumptions | 見積もり名、前提・除外・未決事項（文章の配列） |
| scenarios | 比較する案の名前を表示順に並べる。最初の案が差分の基準 |
| features | id、name、priority、source。機能と内部確認用の出典。sourceは顧客向けHTMLの出力対象外 |
| work | id、feature、name、actor、trigger、scope、done、basis、hours。featureがnullなら横断タスク。hoursはシナリオ名から3点時間への対応表 |
| flows | name、steps。各工程のid、actor、action、next、work。nextの各要素にto（同じ図の工程ID）とwhen（遷移条件）。workには関連作業IDを列挙 |
| quality | name、target、test、work。目標値が仮説なら明記し、計上する作業への参照を列挙 |

任意の decisions は question（合意したいこと）、assumption（採用仮説）、impact（仮説変更時の作業差分）、work（関連作業ID）の配列。従来のv1台帳で省略すると、論点欄は「確認事項の記載はありません」と表示される。

IDは文書全体で一意の英字始まりの英数字・ハイフン。工程は主な実行順で並べ、分岐・差戻しはnextで表す。完了工程のnextは空配列。下限・上限の合算は全行が同時に下振れ・上振れした参考幅であり、統計的な信頼区間ではない。

## 継続改善

計算規則・入力項目を変える場合は互換性を確認し、必要なら版を上げる。公開用の回帰ケースは新規の架空データを使い、追加範囲の差分、共通作業の一重計上、リンク先の存在を確認する。実案件の振り返りや成果物は依頼者の非公開領域で管理する。
