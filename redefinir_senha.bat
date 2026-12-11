@echo off
rem Recuperacao de acesso local: gera uma senha temporaria para um usuario.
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
echo.
set /p LOGIN="Login do usuario (ex.: marina): "
if "%LOGIN%"=="" exit /b 1
cd backend
"%~dp0.venv\Scripts\python.exe" -m app.cli redefinir-senha "%LOGIN%"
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
