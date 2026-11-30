#!/usr/bin/env bash
# 轻舟 LiteArk 发布包构建脚本（本地与 GitHub Actions 共用）
# 用法：scripts/build-release.sh [版本号] [输出zip路径]
# 例：  scripts/build-release.sh V1.2.0 ./LiteArk-V1.2.0-deploy-20261130.zip
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="${1:-V1.2.0}"
OUT="${2:-$ROOT/release/LiteArk-${VERSION}-deploy-$(date +%Y%m%d).zip}"
STAGE="$ROOT/target/release-stage/LiteArk-${VERSION}-deploy"

echo "[1/5] 构建前端"
cd "$ROOT/web"
npm ci
npm run build

echo "[2/5] 注入静态资源到 jar 资源目录"
mkdir -p "$ROOT/src/main/resources/static"
rm -rf "$ROOT/src/main/resources/static"/*
cp -R "$ROOT/web/dist"/. "$ROOT/src/main/resources/static"/

echo "[3/5] 构建 fat jar（JDK8）"
cd "$ROOT"
mvn -B clean package -DskipTests

echo "[4/5] 组装发布包目录"
rm -rf "$STAGE"
mkdir -p "$STAGE/conf" "$STAGE/docs"
cp target/liteark.jar "$STAGE/liteark.jar"
cp deploy/start.sh deploy/start.bat "$STAGE/"
cp deploy/README.md "$STAGE/README.md"
cp deploy/conf/application.yml "$STAGE/conf/application.yml"
cp docs/功能说明.md docs/权限说明.md docs/网盘功能说明.md docs/配置说明.md docs/二次验证功能说明.md "$STAGE/docs/"

echo "[5/5] 生成 zip：$OUT"
mkdir -p "$(dirname "$OUT")"
cd "$(dirname "$STAGE")"
zip -q -r "$OUT" "$(basename "$STAGE")"
unzip -tq "$OUT"
echo "完成：$OUT（$(du -h "$OUT" | cut -f1)）"
