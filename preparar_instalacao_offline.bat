@echo off
rem Baixa as dependencias para a pasta "pacotes" (execute em um computador COM internet).
rem Depois copie a pasta InfraTicket inteira para o computador sem internet.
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

echo Baixando as dependencias para a pasta "pacotes"...
%PY% -m pip download -r requirements.txt -d pacotes
if errorlevel 1 (
  echo [ERRO] Falha no download.
  pause
  exit /b 1
)
echo.
echo Pronto. Copie a pasta InfraTicket (com "pacotes") para o outro computador
echo e execute iniciar.bat. Use a MESMA versao do Python nos dois computadores.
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
