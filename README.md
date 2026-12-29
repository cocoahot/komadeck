# KomaDeck

シンプル・ダークモードのスマホ風 Windows ランチャーアプリです（現在バージョン: **v1.0.2**）。

## 動作要件
- Windows 10 / 11 (x64)
- .NET Framework 4.8 以降
- Microsoft Edge WebView2 Runtime（Windows 11 では標準搭載）

## 特徴
- **タスクバー / ホットキーから即起動**: タスクバーにピン留めしたアイコン、タスクトレイ、`Alt + Space` でいつでも開閉
- **Launchしたら自動で閉じる**: 起動直後・外クリック・`Esc` でスッと非表示
- **よく使う順に自動整列**: 起動回数と最近使った日時で自動ソート
- **ジャンル別タブ**: `すべて` / `ゲーム` / `開発` / `Web` / `仕事` / `メディア` / `ツール` などをピルタブで即切り替え
- **整理モード**: 右上の目の斜線アイコンから、クリックするだけで表示 / 非表示をサクサク切り替え
- **全自動スキャン & ジャンル分類**:
  - スタートメニューの `.lnk`
  - Microsoft Store アプリ（`Get-StartApps` / `AppxManifest.xml` から高解像度アイコンも自動抽出）
  - `Program Files` / `AppData\Local\Programs` 内の主要 `.exe`
  - ルールベースのジャンル自動割り振り（手動設定したジャンルは上書きしません）

## 配布 / ポータブル版の起動時の注意
`dist/KomaDeck/` フォルダごと配布できます（初回起動時に自動でそのPCのアプリをスキャン＆ジャンル分類します）。
`data/` フォルダを削除した状態で渡すと、クリーンな初期状態からスキャンされます。

ポータブル版（ZIP）をブラウザからダウンロードして起動に失敗する（`Failed to resolve Python.Runtime.Loader.Initialize` など）場合は、ZIPを展開する前に以下を行ってください:
1. ダウンロードした `KomaDeck-Portable-1.0.2.zip` を右クリック →「プロパティ」
2. 下部のセキュリティ欄にある「許可する（ブロック解除）」にチェック →「OK」
3. その後で展開して `KomaDeck.exe` を起動してください

## 開発 / ビルド
```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python app.py
```

EXEビルド（`KomaDeck.spec` に `pythonnet` / `clr_loader` の同梱設定を含みます）:
```powershell
.\.venv\Scripts\pyinstaller --noconfirm --clean KomaDeck.spec
```

## 設定・カスタマイズ
- `data/config.json`: ホットキー（既定: `alt+space`）、ウィンドウサイズ、`close_on_blur`、`close_on_launch`
- `data/items.json`: 登録アイテム・ジャンル・非表示フラグ・起動回数
- `auto_classifier.py`: ジャンル自動判定ルール
- `app_scanner.py`: スキャン対象・除外キーワード

## デバッグログ（不具合調査用）
通常起動時はログファイルを生成しません。不具合が発生した場合は、以下のいずれかの方法でデバッグログを有効にして起動してください。

- **起動引数で有効化**: `KomaDeck.exe --debug`（開発時は `python app.py --debug`）
- **環境変数で有効化**: `KOMADECK_DEBUG=1` を設定して起動

### ログの出力先
`data\komadeck-debug.log`（実行ファイルまたは `app.py` と同じ階層の `data` フォルダ内）に追記されます。
起動時にファイルサイズが 5MB を超えていた場合は `komadeck-debug.log.old` にリネームして新規作成します。

不具合をご報告いただく際は、差し支えない範囲でこの `komadeck-debug.log` を添付していただけると原因特定がスムーズになります。
