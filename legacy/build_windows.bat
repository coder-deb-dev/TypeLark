@echo off
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" (
    set "PY=.venv\Scripts\python.exe"
) else (
    set "PY=python"
)

echo Building NotchType for Windows...
"%PY%" -m PyInstaller --noconfirm --clean --onefile --windowed --noconsole --name NotchType --icon NotchType.ico --add-data "NotchType.png;." --hidden-import=pynput.keyboard._win32 --hidden-import=pynput.mouse._win32 main.py

if errorlevel 1 (
    echo Build failed.
    exit /b 1
)

echo.
echo Build complete: dist\NotchType.exe
endlocal
