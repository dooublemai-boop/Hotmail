@echo off
setlocal
cd /d "%~dp0"

if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

pyinstaller ^
  --clean ^
  "Hotmail账号管理.spec"

echo.
echo 打包完成：dist\Hotmail账号管理.exe
pause
