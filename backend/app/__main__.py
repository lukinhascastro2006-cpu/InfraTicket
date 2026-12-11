"""
Inicialização local: `python -m app` (dentro da pasta backend).

  python -m app                 → inicia o servidor e abre o navegador
  python -m app --sem-navegador → inicia sem abrir o navegador
"""
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

import uvicorn

from . import config

URL = f"http://{config.HOST}:{config.PORTA}"


def porta_ocupada() -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex((config.HOST, config.PORTA)) == 0


def ja_e_infraticket() -> bool:
    try:
        with urllib.request.urlopen(URL + "/api/saude", timeout=2) as r:
            return b"InfraTicket" in r.read()
    except Exception:  # noqa: BLE001
        return False


def abrir_navegador_quando_pronto():
    for _ in range(60):
        if ja_e_infraticket():
            webbrowser.open(URL + "/login/login.html")
            return
        time.sleep(0.5)


def principal():
    if porta_ocupada():
        if ja_e_infraticket():
            print(f"[InfraTicket] O sistema já está em execução. Abrindo {URL}")
            webbrowser.open(URL + "/login/login.html")
            return
        print(f"[ERRO] A porta {config.PORTA} está sendo usada por outro programa.")
        print("       Feche o outro programa ou defina outra porta: set INFRATICKET_PORTA=8010")
        sys.exit(1)

    print("=" * 62)
    print(f"  InfraTicket {config.VERSAO} — Service Desk local")
    print(f"  Endereço: {URL}")
    print(f"  Dados:    {config.DADOS}")
    print("  Acesso restrito a este computador (127.0.0.1).")
    print("  Para ENCERRAR, feche esta janela ou pressione Ctrl+C.")
    print("=" * 62)
    if "--sem-navegador" not in sys.argv:
        threading.Thread(target=abrir_navegador_quando_pronto, daemon=True).start()
    # host=127.0.0.1 → o sistema NÃO fica acessível por outros computadores da rede
    uvicorn.run("app.main:app", host=config.HOST, port=config.PORTA, log_level="warning")
    print("[InfraTicket] Servidor encerrado. Os dados permanecem salvos em", config.DADOS)


if __name__ == "__main__":
    principal()
