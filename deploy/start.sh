#!/usr/bin/env bash
# 轻舟 LiteArk 启动脚本（Linux / macOS）
set -e
cd "$(dirname "$0")"
if [ -n "$JAVA_HOME" ]; then
  JAVA="$JAVA_HOME/bin/java"
else
  JAVA=java
fi
# conf/application.yml 存在时自动作为外置配置覆盖 jar 内默认配置
exec "$JAVA" -Dfile.encoding=UTF-8 -jar liteark.jar \
  --spring.config.additional-location=optional:file:./conf/ "$@"
