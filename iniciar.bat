@echo off
rem =====================================================================
rem  InfraTicket 2.0 - inicializacao local (Windows 10/11)
rem  1. Verifica o Python  2. Prepara o ambiente e as dependencias
rem  3. Cria o banco na primeira execucao e abre o navegador
rem  O sistema fica disponivel SOMENTE neste computador (127.0.0.1).
rem =====================================================================
setlocal
chcp 65001 >nul
cd /d "%~dp0"
title InfraTicket 2.0 - Service Desk local
echo.
echo  ==== InfraTicket 2.0 ====
echo.

rem ---- Localiza o Python (3.10 ou superior) ----
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (where python >nul 2>nul && set "PY=python")
if not defined PY goto semPython
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if errorlevel 1 goto semPython

rem ---- Ambiente virtual e dependencias ----
if not exist ".venv\Scripts\python.exe" (
  echo [1/3] Criando ambiente virtual Python (somente na primeira vez^)...
  %PY% -m venv .venv
  if errorlevel 1 goto falha
)
set "VPY=%~dp0.venv\Scripts\python.exe"
"%VPY%" -c "import fastapi, uvicorn, sqlalchemy, pydantic, argon2, multipart, openpyxl, reportlab" >nul 2>nul
if errorlevel 1 (
  echo [2/3] Instalando dependencias...
  if exist "pacotes\" (
    echo        Usando a pasta "pacotes" ^(instalacao offline^).
    "%VPY%" -m pip install --no-index --find-links pacotes -r requirements.txt
  ) else (
    echo        E necessario acesso a internet SOMENTE nesta primeira instalacao.
    "%VPY%" -m pip install --disable-pip-version-check -r requirements.txt
  )
  if errorlevel 1 goto falha
) else (
  echo [2/3] Dependencias verificadas.
)

echo [3/3] Iniciando o InfraTicket. O navegador abrira automaticamente.
echo.
cd backend
"%VPY%" -m app
set "CODIGO=%errorlevel%"
cd ..
echo.
echo O InfraTicket foi encerrado. Seus dados continuam salvos na pasta "dados".
pause
exit /b %CODIGO%

:semPython
echo.
echo [ERRO] Python 3.10 ou superior nao foi encontrado.
echo        Instale pelo site https://www.python.org/downloads/
echo        e marque a opcao "Add python.exe to PATH" durante a instalacao.
echo.
pause
exit /b 1

:falha
echo.
echo [ERRO] Nao foi possivel preparar o ambiente. Verifique a mensagem acima.
echo        Sem internet? Gere a pasta "pacotes" em outro computador com
echo        preparar_instalacao_offline.bat e copie-a para esta pasta.
echo.
pause
exit /b 1
