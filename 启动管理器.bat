@echo off
chcp 65001 >nul
title 多模态模型管理器
echo 正在启动桌面应用...
"%~dp0venv\Scripts\python.exe" "%~dp0desktop.py"
