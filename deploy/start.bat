@echo off
chcp 65001 >nul
cd /d "%~dp0"
if defined JAVA_HOME (
  "%JAVA_HOME%\bin\java" -Dfile.encoding=UTF-8 -jar liteark.jar --spring.config.additional-location=optional:file:./conf/ %*
) else (
  java -Dfile.encoding=UTF-8 -jar liteark.jar --spring.config.additional-location=optional:file:./conf/ %*
)
