# SignPath Foundation 申請メモ（無料 OSS コード署名）

1. **GitHub リポジトリを公開（Public）にする**
   - `LICENSE`（MIT）とソースコード、`README.md` を push する
   - `.gitignore` により `data/`（個人データ）・`dist/`・`release/` は push されません

2. **GitHub Actions でビルドできることを確認する**
   - `v1.0.0` などのタグを push すると `.github/workflows/release.yml` が自動でインストーラー・ポータブルZIP・`SHA256SUMS.txt` を生成します

3. **SignPath Foundation に申請する**
   - https://signpath.org/ から申請
   - 必要な情報: 公開 GitHub リポジトリ URL、ライセンス（MIT）、GitHub Actions でビルドしていること、簡単なプロジェクト説明（Windows 向けオープンソースのダークモードランチャー）

4. **承認されたら**
   - GitHub Secrets に `SIGNPATH_API_TOKEN` を設定
   - `.github/workflows/release.yml` の `Build Installer EXE` 後（または `Build KomaDeck.exe` 後）に `signpath/github-action-submit-signing-request` ステップを追加すれば、以降のリリースから自動で正式署名が付きます
