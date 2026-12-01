# Sieve Example v0.0.2

新しい Sieve パッケージの足場です。エンジンのコードを書く前に、試験・CI・
公開の流れをそろえておきます。

このリポジトリは GitHub のテンプレートリポジトリです。「Use this template」から
パッケージを始めてください。`sieve_example.py` は試験とビルドを動かすための
最小のモジュールで、新しいパッケージでは自分のモジュールに置き換えます。

## 含まれるもの

- `.github/workflows/test.yml` — Ubuntu・Windows・macOS（Python 3.12）と、
  Ubuntu の Python 3.10 での試験。公開面の文章の点検と、プルリクエストの
  コミットメッセージの点検。
- `.github/workflows/release.yml` — ビルド、版の一致の確認、`CHANGELOG.md`
  からの Release 本文、`SHA256SUMS.txt`、来歴証明、下書きの GitHub Release、
  Release に wheel と sdist が付いていることの確認。手動の実行は試走で、
  Release も来歴証明も作りません。
- `tools/check_public_text.py`・`tools/check_release_assets.py`・
  `tools/check_release_version.py`・`tools/extract_changelog.py`。
- 上記すべての試験と、実行時の依存のない `pyproject.toml`。

## パッケージを始める

1. このテンプレートからリポジトリを作ります。
2. `sieve_example.py` と、`pyproject.toml` の名前（`name`・`py-modules`・
   `[project.scripts]`・`[project.urls]`）を変えます。
3. `tests/` のモジュール名（`import sieve_example`）と、2 つの README の
   タイトルを変えます。
4. `CHANGELOG.md` を、最初の版の節に置き換えます。
5. `python3 -m unittest discover -s tests` を実行します。

## リリース

`pyproject.toml`・モジュール・`CHANGELOG.md`・README のタイトルの版が
そろってから、`v<version>` の tag を打ちます。ワークフローが、wheel・sdist・
`SHA256SUMS.txt` を付けた下書きの Release を用意します。ファイルを
`SHA256SUMS.txt` と照合し、同じ 2 ファイルを PyPI に上げてから、下書きを
公開してください。

## ライセンス

MIT License。[LICENSE](https://github.com/neguseatama/sieve-template/blob/main/LICENSE) を参照してください。

Copyright (c) 2026 Kai IWASAKI
