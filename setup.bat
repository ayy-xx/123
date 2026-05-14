@echo off
chcp 65001 >nul
echo ========================================
echo   MiMo 多模态工具 - 环境设置
echo ========================================
echo.

REM 检查 Python
py --version >nul 2>&1
if %errorlevel% neq 0 (
    echo 错误: 未找到 Python，请先安装 Python 3.8+
    pause
    exit /b 1
)

echo [1/3] 创建虚拟环境...
if not exist "%~dp0venv" (
    py -m venv "%~dp0venv"
    echo 虚拟环境已创建
) else (
    echo 虚拟环境已存在，跳过
)

echo.
echo [2/3] 安装依赖...
"%~dp0venv\Scripts\pip.exe" install -r "%~dp0requirements.txt" -i https://pypi.tuna.tsinghua.edu.cn/simple
if %errorlevel% neq 0 (
    echo 依赖安装失败，请检查网络连接
    pause
    exit /b 1
)

echo.
echo [3/3] 设置 API Key 环境变量...
echo.
set /p API_KEY="请输入你的 MiMo API Key: "

if "%API_KEY%"=="" (
    echo 错误: API Key 不能为空
    pause
    exit /b 1
)

REM 设置用户环境变量（永久生效）
setx MIMO_API_KEY "%API_KEY%"
echo.
echo 环境变量 MIMO_API_KEY 已设置（永久生效）
echo 请重新打开终端使环境变量生效
echo.
echo ========================================
echo   使用方法:
echo   %~dp0use.bat 图片.png
echo   %~dp0use.bat 文档.pdf -p "总结内容"
echo ========================================
pause
