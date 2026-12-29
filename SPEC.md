# KomaDeck 仕様書

- **バージョン**: 1.0.2
- **対象OS**: Windows 10 / 11 (x64)
- **形態**: デスクトップ常駐アプリ（WebView2 + Python / PyInstaller / Inno Setup）

---

## 1. 概要
**KomaDeck** は、タスクバーやホットキーから即座に呼び出せ、スマートフォン風のアイコングリッドからアプリ・ファイル・フォルダ・URL・コマンドを起動できる、シンプル・ダークモード設計の Windows ランチャーアプリケーションです。

---

## 2. 機能仕様

### 2.1 呼び出し・終了挙動
| 機能 | 仕様 |
| --- | --- |
| タスクバー起動 | ピン留めした `KomaDeck.exe` のクリックで表示/非表示をトグル（単一インスタンスIPC: `127.0.0.1:47831`） |
| タスクトレイ常駐 | 左クリックで開閉。右クリックメニューに「開く / 閉じる」「スタートメニューを再スキャン」「終了」 |
| グローバルホットキー | 既定 `Alt + Space`（`data/config.json` の `hotkey` で変更可能） |
| 起動後自動クローズ | アイテム起動成功時に自動でウィンドウを非表示（設定で ON/OFF 可） |
| フォーカス喪失クローズ | ウィンドウ外クリック時に自動で非表示（設定で ON/OFF 可、ファイル選択ダイアログ表示中は抑止） |
| `Esc` キー | メニュー/モーダル閉じる → 検索語クリア → 整理モード終了 → ウィンドウ非表示の順で処理 |

### 2.2 検索・操作
- ウィンドウ表示時に上部検索バーへ自動フォーカス。
- スペース区切り AND 検索（表示名・パス・種別・ジャンルを対象）。
- 検索スコア順: 完全一致 > 前方一致 > 部分一致 > 起動回数加点。
- キーボード操作: `ArrowLeft` / `ArrowRight` / `ArrowUp` / `ArrowDown` でグリッド2次元移動、`Enter` で起動（整理モード中は表示/非表示トグル）。

### 2.3 並び替え
- 既定の並び順:
  1. `launch_count`（起動回数）降順
  2. `last_launched`（最終起動日時）降順
  3. `name`（表示名）昇順

### 2.4 ジャンル（カテゴリ）
- 1件以上のアイテムにジャンルが設定されると、検索バー直下にピル型タブ（`すべて` + 各ジャンル）を自動表示。
- 未設定のままの場合はタブ行を隠し、ミニマルな見た目を維持。
- 既定サジェスト候補: `仕事` / `開発` / `ゲーム` / `ツール` / `Web` / `メディア` / `フォルダ` / `その他`（自由入力可）。
- 特定ジャンル選択中に「＋」で新規追加すると、そのジャンルが初期入力される。

### 2.5 整理モード（表示 / 非表示）
- 右上の目の斜線アイコンから切替。
- 非表示アイテムも含めて全件表示（非表示中は半透明＋斜線バッジ）。
- クリック（または `Enter`）で起動せずに表示 / 非表示を即トグル。
- 検索バー・ジャンルタブと併用可能。

### 2.6 アイテム管理
- **対応種別 (`kind`)**:
  - `app`: `.exe` / `.lnk`
  - `file`: 任意のファイル
  - `folder`: フォルダ
  - `url`: `http://` / `https://` / `mailto:`
  - `command`: コマンド / スクリプト / `explorer.exe shell:AppsFolder\...`
- **登録方法**:
  - ヘッダーの「＋」ボタン（追加モーダル、ファイル/フォルダ参照対応）
  - ウィンドウへのドラッグ＆ドロップ（フルパス受け取りで自動判別・登録）
  - PC内の自動スキャン
- **右クリックメニュー**: 起動 / 編集 / 場所を開く / 起動回数をリセット / 非表示・削除（スタートメニュー由来は `hidden: true` で再スキャン時の復活を防止）。

### 2.7 自動スキャン & ジャンル自動分類
- **スキャン対象 (`app_scanner.py`)**:
  1. スタートメニュー（`%ProgramData%`, `%APPDATA%` 配下の `*.lnk`）
  2. Microsoft Store アプリ（`Get-StartApps` + `Get-AppxPackage`、`AppxManifest.xml` から高解像度ロゴをPNG抽出）
  3. 主要 `.exe`（`%LOCALAPPDATA%\Programs`, `%ProgramFiles%`, `%ProgramFiles(x86)%` を深さ2まで保守的に走査）
- **除外フィルタ**: アンインストーラー、アップデータ、ヘルパー、クラッシュレポーター、ランタイム、システム管理サブプロセス等を自動除外。
- **ジャンル自動判定 (`auto_classifier.py`)**: アプリ名・ターゲットパス・AppID のルールベースで `ゲーム` / `開発` / `Web` / `仕事` / `メディア` / `フォルダ` / `ツール` を割り当て。既存の手動ジャンルは上書きしない。

### 2.8 設定モーダル
- 起動後に自動で閉じる（ON/OFF）
- 外をクリックしたら閉じる（ON/OFF）
- グローバルホットキー表示
- 「PC内のアプリを自動スキャン」ボタン
- 「未分類をジャンル分け」ボタン
- 「スタートメニューに登録」ボタン（PowerShell経由で作成し、MSIX Python の AppData 仮想化を回避）
- 非表示アイテム一覧と「再表示」ボタン
- 「アプリを完全に終了」ボタン

---

## 3. UI / UX 仕様
- **テーマ**: ダークモード固定（背景 `#111216`、サーフェス `#181a20`、アクセント `#8ca2ff`）
- **ウィンドウ**: フレームレス、最前面表示（`on_top=True`）、Windows 11 DWM 角丸＆ダークモード属性適用、既定サイズ `540 × 620`（最小 `380 × 420`、リサイズ可）
- **グリッド**: `repeat(auto-fill, minmax(90px, 1fr))`、角丸スクワークルアイコン（`50 × 50px`、`border-radius: 14px`）＋最大2行ラベル
- **フォント**: `"Segoe UI Variable", "Segoe UI", "Yu Gothic UI", "Meiryo", system-ui, sans-serif`

---

## 4. アーキテクチャ & ファイル構成

```text
komadeck/
├── app.py                # エントリーポイント、IPC、トレイ、ホットキー、DWM/アイコン設定、JS API
├── launcher_core.py      # データ永続化、ソート、起動処理、CRUD、スキャン/分類呼び出し
├── app_scanner.py        # スタートメニュー / ストア / 主要EXE 統合スキャナー
├── auto_classifier.py    # ジャンル自動判定ルールエンジン
├── icon_extractor.py     # Win32アイコン抽出（PrivateExtractIconsW / SHGetFileInfoW → PNG）＆アプリアイコン生成
├── create_shortcut.py    # スタートメニューショートカット生成CLI
├── launch.vbs            # コンソールなし起動ラッパー
├── requirements.txt      # Python依存パッケージ
├── README.md             # 利用・ビルド手順
├── SPEC.md               # 本仕様書
├── ui/
│   ├── index.html        # UI構造・モーダル
│   ├── style.css         # ミニマルダークスタイル
│   └── app.js            # 検索・キー操作・整理モード・ジャンルタブ・API連携
├── installer/
│   ├── KomaDeck.iss    # Inno Setup インストーラー定義
│   └── LICENSE_TERMS.txt # 利用規約・免責事項
├── dist/KomaDeck/      # PyInstaller ビルド成果物（onedir）
└── release/
    └── KomaDeck-Setup-1.0.2.exe  # 配布用インストーラー
```

---

## 5. データ仕様（ローカル保存のみ）

すべてのデータは実行ファイルと同じ階層の `data/` フォルダに保存されます（外部送信なし）。

### 5.1 `data/items.json`
配列形式で各アイテムを保持します。

```json
{
  "id": "sm_0123456789abcd",
  "name": "アプリ表示名",
  "target": "C:\\Path\\To\\App.exe",
  "args": "",
  "working_dir": "",
  "kind": "app",
  "category": "ツール",
  "source": "startmenu",
  "icon_path": ".../data/icons/xxxxxxxxxxxxxxxx.png",
  "launch_count": 0,
  "last_launched": 0.0,
  "hidden": false,
  "created_at": 1700000000.0
}
```

### 5.2 `data/config.json`
```json
{
  "hotkey": "alt+space",
  "window_width": 540,
  "window_height": 620,
  "close_on_blur": true,
  "close_on_launch": true,
  "icon_size": 52,
  "startmenu_scanned": true
}
```

### 5.3 `data/icons/`
- 抽出したアイコンを SHA-1 先頭16文字の PNG としてキャッシュ。
- UI へは `data:image/png;base64,...` で返却。

### 5.4 `data/komadeck-debug.log`（任意・デバッグ時のみ）
- 起動引数 `--debug` または環境変数 `KOMADECK_DEBUG=1` のときのみ追記出力（通常時は生成しない）。
- 起動情報（時刻・バージョン・Python・OS）、単一インスタンス判定、.NET Framework チェック、アプリスキャン結果、アイコン抽出失敗、ホットキー登録成否、例外スタックトレースを記録。
- 起動時に 5MB を超えていた場合は `komadeck-debug.log.old` へリネームして簡易ローテーション。

---

## 6. JS API 一覧（`window.pywebview.api`）
| メソッド | 概要 |
| --- | --- |
| `get_items()` | 表示対象アイテムをよく使う順で取得 |
| `get_all_items()` | 非表示含む全アイテムを取得（整理モード用） |
| `get_hidden_items()` | 非表示アイテム一覧を取得 |
| `get_config()` / `update_config(patch)` | 設定の取得・更新 |
| `add_item(payload)` / `update_item(id, patch)` | アイテムの追加・編集 |
| `set_hidden(id, hidden)` | 表示 / 非表示の切り替え |
| `reset_count(id)` | 起動回数・最終起動日時をリセット |
| `delete_item(id)` | アイテム削除（スタートメニュー由来は非表示化） |
| `scan_start_menu()` | スタートメニューのみ再スキャン |
| `scan_all_apps()` | スタートメニュー＋ストア＋主要EXEを統合スキャン |
| `auto_classify_uncategorized()` | 未分類アイテムのみジャンル自動判定 |
| `launch_item(id)` | アイテムを起動し回数を加算 |
| `open_item_location(id)` | エクスプローラーで対象ファイルを表示 |
| `pick_path(kind)` | ネイティブのファイル/フォルダ選択ダイアログ |
| `create_startmenu_shortcut()` | スタートメニューショートカットを作成 |
| `hide_window()` / `quit_app()` | 非表示 / 完全終了 |

---

## 7. ビルド・配布仕様
- **EXEビルド**: PyInstaller (`--onedir --windowed --icon data\komadeck.ico`)
- **AppUserModelID**: `KomaDeck.App`（タスクバーで独立アプリとして識別）
- **インストーラー**: Inno Setup 6 (`installer/KomaDeck.iss`)
  - 出力: `release/KomaDeck-Setup-1.0.2.exe`
  - インストール先既定: `%LOCALAPPDATA%\Programs\KomaDeck`（管理者権限不要）
  - 個人データ（`data/`）は同梱しない
  - 利用規約・免責事項（`installer/LICENSE_TERMS.txt`）への同意画面あり
  - 日本語 / 英語対応、スタートメニュー作成、デスクトップ/自動起動（任意）、アンインストーラー登録

---

## 8. 既知の制限・今後の拡張候補
- 未署名バイナリのため、他環境での初回実行時に Windows SmartScreen 警告が表示される場合がある。
- 一部 Microsoft Store アプリ（標準形式のロゴを持たないパッケージ）は汎用アイコンで表示される。
- **今後の拡張候補**:
  - 設定画面からのホットキー直接変更
  - ジャンルタブの並び順・リネーム・一括振り分け
  - ウィンドウ表示位置の選択（画面中央 / タスクバー付近 / カーソル付近）
  - コード署名・自動アップデート機能
