from __future__ import annotations

import shutil
import subprocess
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIR = ROOT / "frontend"
FRONTEND_DIST = FRONTEND_DIR / "dist"
BUILD_DIR = ROOT / "build" / "windows"
PACKAGE_NAME = "房价整理工作台-Windows"
PACKAGE_DIR = BUILD_DIR / PACKAGE_NAME
ZIP_PATH = ROOT / "dist" / f"{PACKAGE_NAME}.zip"


LAUNCHER_BAT = """@echo off
chcp 65001 >nul
setlocal

set "APP_DIR=%~dp0"
cd /d "%APP_DIR%"

set "PYTHON_CMD="
where py >nul 2>nul
if not errorlevel 1 set "PYTHON_CMD=py -3"

if "%PYTHON_CMD%"=="" (
  where python >nul 2>nul
  if not errorlevel 1 set "PYTHON_CMD=python"
)

if "%PYTHON_CMD%"=="" (
  echo.
  echo 没有找到 Python。请先安装 Python 3.10 或更新版本：
  echo https://www.python.org/downloads/windows/
  echo 安装时请勾选 Add python.exe to PATH。
  echo.
  pause
  exit /b 1
)

%PYTHON_CMD% -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 (
  echo.
  echo Python 版本太旧。请安装 Python 3.10 或更新版本。
  echo https://www.python.org/downloads/windows/
  echo.
  pause
  exit /b 1
)

if not exist ".venv\\Scripts\\python.exe" (
  echo 正在创建首次运行环境...
  %PYTHON_CMD% -m venv .venv
  if errorlevel 1 goto :error
)

set "VENV_PY=%APP_DIR%.venv\\Scripts\\python.exe"
set "STAMP=%APP_DIR%.venv\\.house-price-tool-installed"

if not exist "%STAMP%" (
  echo 正在安装依赖，首次运行可能需要几分钟...
  "%VENV_PY%" -m pip install --upgrade pip setuptools wheel
  if errorlevel 1 goto :error
  "%VENV_PY%" -m pip install ".[gui]"
  if errorlevel 1 goto :error
  echo installed>"%STAMP%"
)

set "HOUSE_PRICE_TOOL_FRONTEND_DIST=%APP_DIR%frontend\\dist"
set "HOUSE_PRICE_TOOL_OUTPUT_DIR=%APP_DIR%outputs"
if not exist "outputs" mkdir "outputs"

echo 正在启动房价整理工作台...
"%VENV_PY%" -m house_price_tool.web_main
if errorlevel 1 goto :error
exit /b 0

:error
echo.
echo 启动失败。请把这个窗口里的错误截图发给工具提供者。
echo.
pause
exit /b 1
"""


README_WINDOWS = """# 房价整理工作台 Windows 使用说明

## 第一次使用

1. 解压整个文件夹，不要只双击压缩包里的文件。
2. 双击 `启动房价整理工作台.bat`。
3. 第一次启动会自动创建 `.venv` 并安装依赖，可能需要几分钟。

## 电脑需要先安装

- Windows 10/11
- Python 3.10 或更新版本

如果双击后提示没有 Python，请安装：
https://www.python.org/downloads/windows/

安装 Python 时请勾选 `Add python.exe to PATH`。

## 输出文件

工具生成的整理表和分析表默认放在本文件夹的 `outputs` 目录里。

## 注意

- 运行时不要删除 `.venv`、`src`、`frontend`、`pyproject.toml`。
- 如果 Excel/WPS 正打开输出文件，生成分析时可能会失败；关闭文件后重试。
- 这个包不是 Windows exe，而是 Windows 可运行压缩包。
"""


def _run(command: list[str], cwd: Path) -> None:
    subprocess.run(command, cwd=cwd, check=True)


def _build_frontend() -> None:
    if not (FRONTEND_DIR / "node_modules").exists():
        _run(["npm", "ci"], FRONTEND_DIR)
    _run(["npm", "run", "build"], FRONTEND_DIR)


def _copytree(src: Path, dst: Path) -> None:
    shutil.copytree(src, dst, dirs_exist_ok=True)


def _prepare_package() -> None:
    if PACKAGE_DIR.exists():
        shutil.rmtree(PACKAGE_DIR)
    PACKAGE_DIR.mkdir(parents=True)

    _copytree(ROOT / "src", PACKAGE_DIR / "src")
    _copytree(FRONTEND_DIST, PACKAGE_DIR / "frontend" / "dist")
    _copytree(ROOT / "assets", PACKAGE_DIR / "assets")

    for name in ("pyproject.toml", "README.md", "LICENSE"):
        shutil.copy2(ROOT / name, PACKAGE_DIR / name)

    (PACKAGE_DIR / "启动房价整理工作台.bat").write_text(LAUNCHER_BAT, encoding="utf-8")
    (PACKAGE_DIR / "README-Windows.md").write_text(README_WINDOWS, encoding="utf-8")
    (PACKAGE_DIR / "outputs").mkdir(exist_ok=True)


def _zip_package() -> None:
    ZIP_PATH.parent.mkdir(exist_ok=True)
    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(PACKAGE_DIR.rglob("*")):
            archive.write(path, path.relative_to(BUILD_DIR))


def main() -> None:
    _build_frontend()
    _prepare_package()
    _zip_package()
    print(f"Windows package: {ZIP_PATH}")


if __name__ == "__main__":
    main()
