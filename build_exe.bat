@echo off
REM Builds dist\SQE\SQE.exe.  Run from the project folder with the venv active (see docs\GUIDE.md).
cd /d "%~dp0"
python -m pip install -r requirements-build.txt || goto :err
python tools\make_version_info.py build\sqe_version.txt || goto :err
REM --noupx: a packed exe looks like malware to virus scanners.
python -m PyInstaller --noconfirm --clean --windowed --noupx --name SQE --icon "sqe\data\sqe.ico" ^
  --version-file "build\sqe_version.txt" ^
  --add-data "sqe\data;sqe\data" --collect-all dcs --collect-submodules sqe run_sqe.py || goto :err
if exist LICENSE copy /y LICENSE dist\SQE\LICENSE.txt >nul
if exist THIRD_PARTY_NOTICES.md copy /y THIRD_PARTY_NOTICES.md dist\SQE\ >nul
copy /y README.md dist\SQE\ >nul
if exist docs xcopy /e /i /y docs dist\SQE\docs >nul
echo.
echo Built: dist\SQE\SQE.exe   (copy the whole dist\SQE folder, not just the .exe)
exit /b 0
:err
echo Build failed. See docs\GUIDE.md, section "Troubleshooting".
exit /b 1
