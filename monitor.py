import argparse
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from banco import BANCO_DEMO, CSV_DEMO, importar_csv
from conciliacao import CSV_MONITOR_DEMO, comparar_logs
from painel import PASTA_WEB, renderizar_painel


def servir(banco, host, porta, pacote=None, logs=None):
    demonstracao = banco == BANCO_DEMO
    if logs is None and demonstracao:
        logs = (CSV_DEMO, CSV_MONITOR_DEMO)
    comparacao = comparar_logs(*logs) if logs is not None else None

    class PedidoPainel(BaseHTTPRequestHandler):
        def log_request(self, code="-", size="-"):
            caminho = self.path.partition("?")[0]
            self.log_message('"%s %s %s" %s %s', self.command, caminho, self.request_version, code, size)

        def do_GET(self):
            url = urlsplit(self.path)
            if url.path == "/":
                pagina = renderizar_painel(
                    banco, parse_qs(url.query), demonstracao, pacote is not None, comparacao
                )
                self.responder(pagina, "text/html; charset=utf-8")
            elif url.path == "/estilo.css":
                self.responder(
                    (PASTA_WEB / "estilo.css").read_bytes(), "text/css; charset=utf-8"
                )
            elif url.path == "/arquivos/demo.sqlite3" and demonstracao:
                self.responder(BANCO_DEMO.read_bytes(), "application/vnd.sqlite3", "demo.sqlite3")
            elif url.path == "/arquivos/monitor-de-sessoes.zip" and pacote is not None:
                self.responder(pacote.read_bytes(), "application/zip", "monitor-de-sessoes.zip")
            else:
                self.send_error(404)

        def responder(self, conteudo, tipo, nome_download=None):
            self.send_response(200)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(conteudo)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            if nome_download:
                self.send_header("Content-Disposition", 'attachment; filename="' + nome_download + '"')
            self.end_headers()
            self.wfile.write(conteudo)

    with ThreadingHTTPServer((host, porta), PedidoPainel) as servidor:
        print(f"Painel disponível em http://{host}:{servidor.server_port}", flush=True)
        try:
            servidor.serve_forever()
        except KeyboardInterrupt:
            pass


def main():
    parser = argparse.ArgumentParser(description="Monitore sessões de usuários com SQLite.")
    parser.add_argument("--banco", type=Path, help="Caminho de um banco SQLite próprio")
    subcomandos = parser.add_subparsers(dest="comando")
    web = subcomandos.add_parser("servir", help="Abre o painel web")
    web.add_argument("--host", default="127.0.0.1")
    web.add_argument("--porta", type=int, default=3000)
    web.add_argument("--pacote", type=Path, help="ZIP do código para download pelo painel")
    web.add_argument(
        "--comparar", type=Path, nargs=2, metavar=("ORIGEM", "MONITOR"),
        help="Mostra no painel a comparação entre dois CSVs",
    )
    importar = subcomandos.add_parser("importar", help="Importa um CSV de logins e logouts")
    importar.add_argument("csv", type=Path)
    comparar = subcomandos.add_parser("comparar", help="Identifica lacunas entre dois CSVs")
    comparar.add_argument("origem", type=Path)
    comparar.add_argument("monitor", type=Path)
    subcomandos.add_parser("gerar-demo", help="Gera o banco usando o CSV fictício incluído")
    args = parser.parse_args()

    banco = args.banco.resolve() if args.banco else BANCO_DEMO
    try:
        if args.comando == "importar":
            if banco == BANCO_DEMO:
                parser.error("Para importar, indique outro caminho com --banco antes de importar.")
            lidos, gravados = importar_csv(args.csv, banco)
            print(f"{lidos} eventos lidos, {gravados} gravados em {banco}.")
        elif args.comando == "gerar-demo":
            lidos, gravados = importar_csv(CSV_DEMO, banco)
            print(f"{lidos} eventos fictícios lidos, {gravados} gravados em {banco}.")
        elif args.comando == "comparar":
            comparacao = comparar_logs(args.origem, args.monitor)
            print(f"Em ambos: {comparacao.em_ambos}")
            for rotulo, eventos in (
                ("Ausentes no monitor", comparacao.so_na_origem),
                ("Ausentes na origem", comparacao.so_no_monitor),
            ):
                print(f"{rotulo}: {len(eventos)}")
                for evento in eventos:
                    print(
                        f"  {evento.horario} | {evento.maquina} | {evento.usuario} | "
                        f"{evento.acao} | {evento.sessao or '—'}"
                    )
        else:
            if banco == BANCO_DEMO and not banco.exists():
                importar_csv(CSV_DEMO, banco)
            if not banco.is_file():
                parser.error("Banco inexistente. Importe um CSV antes de abrir o painel.")
            pacote = getattr(args, "pacote", None)
            if pacote is not None and not pacote.is_file():
                parser.error("O pacote ZIP informado não existe.")
            servir(
                banco, getattr(args, "host", "127.0.0.1"), getattr(args, "porta", 3000),
                pacote, getattr(args, "comparar", None),
            )
    except (OSError, ValueError, sqlite3.Error) as erro:
        parser.exit(1, f"Erro: {erro}\n")


if __name__ == "__main__":
    main()
