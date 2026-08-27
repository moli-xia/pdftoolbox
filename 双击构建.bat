@echo off
rem 一键构建《PDF 工具箱》64位 / 32位 版本（自动集成运行库）
chcp 65001 >nul
cd /d "%~dp0"
python build.py
echo.
pause
