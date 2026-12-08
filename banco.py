import csv
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


PASTA_DADOS = Path(__file__).resolve().parent / "dados"
BANCO_DEMO = PASTA_DADOS / "demo.sqlite3"
CSV_DEMO = PASTA_DADOS / "eventos_demo.csv"
COLUNAS_CSV = ("data", "maquina", "usuario", "acao", "sessao")


def ler_eventos(caminho):
    """Valida o CSV e devolve os eventos em ordem cronológica."""
    eventos = []
    with caminho.open(encoding="utf-8-sig", newline="") as arquivo:
        linhas = csv.DictReader(arquivo)
        if (
            len(linhas.fieldnames or []) != len(COLUNAS_CSV)
            or set(linhas.fieldnames or []) != set(COLUNAS_CSV)
        ):
            raise ValueError("O CSV deve ter as colunas " + ", ".join(COLUNAS_CSV))

        for linha in linhas:
            if None in linha or any(linha[campo] is None for campo in COLUNAS_CSV):
                raise ValueError(f"Linha {linhas.line_num} com campos ausentes ou extras.")

            horario, maquina, usuario, acao, sessao = (
                linha[campo].strip() for campo in COLUNAS_CSV
            )
            acao = acao.lower()
            if (
                not all((maquina, usuario))
                or acao not in ("login", "logout", "falha_login")
                or (not sessao and acao != "falha_login")
            ):
                raise ValueError(f"Linha {linhas.line_num} com dados de sessão inválidos.")

            try:
                data = datetime.fromisoformat(horario.replace("Z", "+00:00"))
            except ValueError:
                raise ValueError(f"Data inválida na linha {linhas.line_num}.") from None
            if data.tzinfo is None:
                raise ValueError(f"Informe o fuso horário na linha {linhas.line_num}.")

            utc = data.astimezone(timezone.utc).isoformat(timespec="microseconds")
            eventos.append((utc, acao, maquina, sessao, usuario))

    # A ordem coloca o login antes do logout quando os horários são iguais.
    return sorted(eventos)


def importar_csv(caminho_csv, caminho_banco):
    eventos = ler_eventos(caminho_csv)
    esquema = (PASTA_DADOS / "esquema.sql").read_text(encoding="utf-8")
    alterados = 0
    with closing(sqlite3.connect(caminho_banco)) as banco:
        banco.executescript(esquema)
        with banco:
            banco.execute("BEGIN IMMEDIATE")
            for horario, acao, maquina, sessao, usuario in eventos:
                if acao == "falha_login":
                    insercao = banco.execute(
                        """
                        INSERT INTO falhas_login (maquina, usuario, horario, referencia)
                        VALUES (?, ?, ?, ?)
                        ON CONFLICT (maquina, usuario, horario, referencia) DO NOTHING
                        """,
                        (maquina, usuario, horario, sessao),
                    )
                    alterados += insercao.rowcount
                    continue

                atual = banco.execute(
                    """
                    SELECT usuario, login_em, logout_em
                    FROM sessoes WHERE maquina = ? AND sessao = ?
                    """,
                    (maquina, sessao),
                ).fetchone()

                if acao == "login":
                    if atual is None:
                        banco.execute(
                            """
                            INSERT INTO sessoes (maquina, sessao, usuario, login_em)
                            VALUES (?, ?, ?, ?)
                            """,
                            (maquina, sessao, usuario, horario),
                        )
                        alterados += 1
                    elif atual[:2] != (usuario, horario):
                        raise ValueError(f"Login conflitante em {maquina}, sessão {sessao}.")
                    continue

                if atual is None or atual[0] != usuario or horario < atual[1]:
                    raise ValueError(
                        f"Logout sem login correspondente em {maquina}, sessão {sessao}."
                    )
                if atual[2] is None:
                    banco.execute(
                        """
                        UPDATE sessoes SET logout_em = ?
                        WHERE maquina = ? AND sessao = ?
                        """,
                        (horario, maquina, sessao),
                    )
                    alterados += 1
                elif atual[2] != horario:
                    raise ValueError(f"Logout conflitante em {maquina}, sessão {sessao}.")

    return len(eventos), alterados
