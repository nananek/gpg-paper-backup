# gpg-paper-backup

GPG秘密鍵を紙に印刷して保管するためのPDFジェネレーター。

最悪の事態でも、紙とOCR（またはQRコードリーダー）があれば鍵を復元できます。

## Features

- **ASCII Armor (Base64)** — 原文をそのまま印刷。直接 `gpg --import` 可能
- **Crockford's Base32** — OCR誤認識に強いエンコーディング（`I/L/O` を除外、復元時に自動補正）
- **QRコード** — エラー訂正レベルH（最高）、大きい鍵は自動分割
- **復元スクリプト内蔵** — スクリプト自身のソースコードもPDFに印刷
- **冊子形式** — 表紙・裏表紙付き、4の倍数ページにパディング
- **フォント** — macOSではMenlo、その他環境ではCourierにフォールバック

## Install

```bash
pip install reportlab qrcode pillow
```

## Docker（推奨）

秘密鍵を扱うため、ネットワークを完全に遮断した状態で実行できます。

### ビルド済みイメージを使う場合

```bash
# イメージを事前にpull（この後ネットワークは遮断されます）
docker pull ghcr.io/YOUR_USERNAME/gpg-paper-backup:latest

mkdir -p input output
gpg --export-secret-key --armor YOUR_KEY_ID > input/secret-key-backup.asc

# ネットワーク遮断状態でPDF生成
docker run --rm --network=none \
  -v "$PWD/input:/input:ro" \
  -v "$PWD/output:/output" \
  ghcr.io/YOUR_USERNAME/gpg-paper-backup:latest \
  /input/secret-key-backup.asc -o /output/gpg-paper-backup.pdf

shred -u input/secret-key-backup.asc
```

### ローカルビルドする場合

```bash
mkdir -p input output
gpg --export-secret-key --armor YOUR_KEY_ID > input/secret-key-backup.asc

# ネットワーク遮断状態でPDF生成
docker compose up --build

open output/gpg-paper-backup.pdf  # macOS
# xdg-open output/gpg-paper-backup.pdf  # Linux

shred -u input/secret-key-backup.asc
```

`docker-compose.yml` で `network_mode: "none"` を指定しているため、コンテナからの外部通信は一切できません。秘密鍵がネットワーク経由で漏洩するリスクをゼロにします。

### 復元（Docker経由）

```bash
# OCRしたBase32テキストを input/base32.txt に配置
docker compose run --rm gpg-paper-backup \
  --restore /input/base32.txt -o /output/restored.asc
```

## Usage

### バックアップ作成

```bash
# GPG秘密鍵をエクスポート
gpg --export-secret-key --armor YOUR_KEY_ID > secret-key-backup.asc

# PDF生成
python gpg-paper-backup.py secret-key-backup.asc -o gpg-paper-backup.pdf

# 作業ファイルを安全に削除
shred -u secret-key-backup.asc
```

### 復元（Crockford's Base32から）

```bash
# OCRしたBase32テキストを保存して:
python gpg-paper-backup.py --restore base32.txt -o restored.asc

# インポート
gpg --import restored.asc
```

### 復元（QRコードから）

QRコードをスキャンして得られたテキストを `restored.asc` として保存し、`gpg --import` するだけです。

## PDF構成

| ページ | 内容 |
|--------|------|
| 1 | 表紙（メタデータ、SHA-256） |
| 2 | ASCII Armor（原文Base64） |
| 3 | Crockford's Base32（OCR用） |
| 4 | QRコード |
| 5 | 復元手順 |
| 6+ | ソースコード（行番号・SHA-256付き） |
| ... | 空白ページ（4の倍数に調整） |
| 末尾 | 裏表紙（保管ガイドライン） |

## paperkey との併用

`paperkey` で秘密鍵固有部分だけを抽出すれば、印刷量を大幅に削減できます:

```bash
gpg --export-secret-key YOUR_KEY_ID | paperkey --output paperkey.txt
# paperkey.txt をASCII armorではなくテキストとして保管
```

復元時は公開鍵と合成します:

```bash
paperkey --pubring pubkey.gpg --secrets paperkey.txt | gpg --import
```

## Crockford's Base32 について

通常のBase64で紛らわしい文字（`0/O`, `1/I/l`）を除外した32文字のエンコーディングです。
復元時に `O→0`, `I→1`, `L→1` の自動補正が入るため、OCRミスに強い特性があります。

- アルファベット: `0-9 A-H J-K M N P-T V-Z`
- 除外文字: `I`, `L`, `O`, `U`

## 保管のヒント

- 耐火・防水金庫や貸金庫に保管
- 直射日光を避ける（退色防止）
- ラミネート加工で湿気対策
- 定期的にQRコードが読み取れるか確認
- デジタルコピーをクラウドに置かない

## License

MIT
