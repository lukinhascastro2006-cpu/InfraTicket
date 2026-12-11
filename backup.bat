@echo off
rem Gera um backup manual (banco + anexos) em dados\backups.
rem Para restaurar pela linha de comando:  backup.bat restaurar caminho\arquivo.zip
setlocal
chcp 65001 >nul
cd /d "%~dp0"

rem ---- Localiza o Python (3.10 ou superior) ----
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (where python >nul 2>nul && set "PY=python")
if not defined PY goto semPython
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if errorlevel 1 goto semPython

if not exist ".venv\Scripts\python.exe" (
  echo Execute o iniciar.bat pelo menos uma vez antes.
  pause
  exit /b 1
)
cd backend
if /i "%~1"=="restaurar" (
  echo ATENCAO: feche o InfraTicket antes de restaurar.
  "%~dp0.venv\Scripts\python.exe" -m app.cli restaurar "%~f2"
) else (
  "%~dp0.venv\Scripts\python.exe" -m app.cli backup
)
cd ..
pause
exit /b 0

:semPython
echo.
echo [ERRO] Python 3.10 ou superior nao foi encontrado.
echo        Instale pelo site https://www.python.org/downloads/
echo        e marque a opcao "Add python.exe to PATH" durante a instalacao.
echo.
pause
exit /b 1
