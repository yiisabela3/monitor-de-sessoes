import sqlite3
from contextlib import closing
from datetime import datetime
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import urlencode

from alertas import FUSO_PAINEL, buscar_alertas


PASTA_WEB = Path(__file__).resolve().parent / "web"
MODELO = Template((PASTA_WEB / "index.html").read_text(encoding="utf-8"))
EVENTOS_POR_PAGINA = 8
ROTULOS_ACAO = {"login": "Login", "logout": "Logout", "falha_login": "Falha de login"}


def consultar_painel(caminho_banco, filtros):
    maquina = filtros.get("maquina", [""])[0]
    usuario = filtros.get("usuario", [""])[0].strip()
    acao = filtros.get("acao", [""])[0]
    if acao not in ROTULOS_ACAO:
        acao = ""
    try:
        pagina = max(1, int(filtros.get("pagina", ["1"])[0]))
    except ValueError:
        pagina = 1

    # Somente cláusulas fixas entram no SQL. Os filtros são parâmetros.
    clausulas = []
    valores = []
    if maquina:
        clausulas.append("maquina = ?")
        valores.append(maquina)
    if usuario:
        clausulas.append("instr(lower(usuario), lower(?)) > 0")
        valores.append(usuario)
    if acao:
        clausulas.append("acao = ?")
        valores.append(acao)
    onde = " WHERE " + " AND ".join(clausulas) if clausulas else ""

    endereco = caminho_banco.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(endereco, uri=True)) as banco:
        banco.row_factory = sqlite3.Row
        banco.execute("BEGIN")
        atividade = banco.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'view' AND name = 'atividade'"
        ).fetchone()
        fonte = "atividade" if atividade else "eventos"
        totais = banco.execute(
            """
            SELECT COUNT(DISTINCT CASE WHEN logout_em IS NULL THEN usuario END) AS usuarios,
                   COUNT(CASE WHEN logout_em IS NULL THEN 1 END) AS abertas,
                   COUNT(logout_em) AS encerradas
            FROM sessoes
            """
        ).fetchone()
        maquinas = {
            linha["maquina"]: []
            for linha in banco.execute(f"SELECT DISTINCT maquina FROM {fonte} ORDER BY maquina")
        }
        for linha in banco.execute(
            """
            SELECT maquina, usuario, COUNT(*) AS quantidade
            FROM sessoes WHERE logout_em IS NULL
            GROUP BY maquina, usuario ORDER BY maquina, usuario
            """
        ):
            maquinas[linha["maquina"]].append((linha["usuario"], linha["quantidade"]))

        total = banco.execute(f"SELECT COUNT(*) FROM {fonte}" + onde, valores).fetchone()[0]
        paginas = max(1, (total + EVENTOS_POR_PAGINA - 1) // EVENTOS_POR_PAGINA)
        pagina = min(pagina, paginas)
        eventos = banco.execute(
            f"SELECT horario, maquina, sessao, usuario, acao FROM {fonte}"
            + onde
            + " ORDER BY horario DESC, acao DESC, maquina, sessao LIMIT ? OFFSET ?",
            [*valores, EVENTOS_POR_PAGINA, (pagina - 1) * EVENTOS_POR_PAGINA],
        ).fetchall()
        alertas, referencia = buscar_alertas(banco, fonte)

    return totais, maquinas, eventos, total, pagina, paginas, maquina, usuario, acao, alertas, referencia


def item_maquina(nome, usuarios):
    quantidade = sum(abertas for _, abertas in usuarios)
    estado = "ocupada" if quantidade else "livre"
    pessoas = ", ".join(
        escape(usuario) + (f" ({abertas})" if abertas > 1 else "")
        for usuario, abertas in usuarios
    )
    rotulo = "1 sessão" if quantidade == 1 else f"{quantidade} sessões"
    return (
        f'<li class="maquina {estado}">'
        '<span class="icone-maquina" aria-hidden="true"></span>'
        f'<div><strong>{escape(nome)}</strong>'
        f'<p>{pessoas or "Nenhuma sessão aberta"}</p></div>'
        f'<span class="contagem-maquina">{rotulo}</span></li>'
    )


def linha_evento(evento, lacuna=None):
    horario = datetime.fromisoformat(evento["horario"]).astimezone(FUSO_PAINEL)
    acao = evento["acao"]
    coluna_lacuna = f'<td>{escape(lacuna)}</td>' if lacuna else ""
    return (
        "<tr>"
        f'<td><time datetime="{horario.isoformat()}"><strong>{horario:%H:%M:%S}</strong>'
        f'<span>{horario:%d/%m/%Y}</span></time></td>'
        f'<td>{escape(evento["usuario"])}</td>'
        f'<td><strong>{escape(evento["maquina"])}</strong>'
        f'<span>{escape(evento["sessao"] or "—")}</span></td>'
        f'<td><span class="evento {acao}">{ROTULOS_ACAO[acao]}</span></td>'
        f"{coluna_lacuna}"
        "</tr>"
    )


def renderizar_lacunas(comparacao):
    if comparacao is None:
        return '<p class="lacunas-status">Use a opção <code>--comparar</code> ao abrir o painel.</p>'

    diferencas = (
        ("Ausentes no monitor", "Ausente no monitor", comparacao.so_na_origem),
        ("Ausentes na origem", "Ausente na origem", comparacao.so_no_monitor),
    )
    contagens = (("Em ambos", comparacao.em_ambos),) + tuple(
        (plural, len(eventos)) for plural, _, eventos in diferencas
    )
    resumo = '<dl class="resumo-lacunas">' + "".join(
        f'<div class="contagem-lacunas"><dt>{rotulo}</dt><dd>{total}</dd></div>'
        for rotulo, total in contagens
    ) + "</dl>"
    linhas = "".join(
        linha_evento(evento._asdict(), singular)
        for _, singular, eventos in diferencas
        for evento in eventos
    )
    if not linhas:
        estado = (
            "Os eventos coincidem nos dois arquivos." if comparacao.em_ambos
            else "Os dois arquivos estão vazios."
        )
        return resumo + f'<p class="lacunas-status">{estado}</p>'

    return resumo + (
        '<div class="tabela-rolagem" tabindex="0" role="region" aria-label="Eventos com lacunas">'
        '<table><thead><tr>'
        '<th scope="col">Horário</th><th scope="col">Usuário</th>'
        '<th scope="col">Máquina / referência</th><th scope="col">Evento</th>'
        '<th scope="col">Lacuna</th></tr></thead>'
        f'<tbody>{linhas}</tbody></table></div>'
    )


def item_alerta(alerta):
    horario = alerta.horario.astimezone(FUSO_PAINEL)
    classe = "alta" if alerta.prioridade_alta else "revisar"
    prioridade = "Prioridade alta" if alerta.prioridade_alta else "Revisar"
    return (
        '<li class="alerta">'
        f'<span class="prioridade {classe}">{prioridade}</span>'
        f'<h3>{escape(alerta.titulo)}</h3>'
        f'<p>{escape(alerta.usuario)} · {escape(alerta.maquina)}</p>'
        f'<p>{escape(alerta.motivo)}</p>'
        f'<time datetime="{horario.isoformat()}">{horario:%d/%m/%Y às %H:%M}</time>'
        '</li>'
    )


def opcoes(itens, selecionado):
    return "".join(
        f'<option value="{escape(valor)}"{" selected" if selecionado == valor else ""}>'
        f"{escape(rotulo)}</option>"
        for valor, rotulo in itens
    )


def renderizar_painel(caminho_banco, filtros, demonstracao, pacote_disponivel, comparacao=None):
    (
        totais, maquinas, eventos, total, pagina, paginas, maquina, usuario, acao, alertas, referencia
    ) = consultar_painel(caminho_banco, filtros)

    def link_pagina(numero):
        parametros = urlencode(
            {"maquina": maquina, "usuario": usuario, "acao": acao, "pagina": numero}
        )
        return f"/?{escape(parametros)}#historico"

    intervalo = "0 eventos"
    if total:
        inicio = (pagina - 1) * EVENTOS_POR_PAGINA + 1
        fim = inicio + len(eventos) - 1
        intervalo = f"{inicio}–{fim} de {total}"

    return MODELO.substitute(
        origem="Dados de demonstração" if demonstracao else "Banco local",
        download_banco=(
            '<a href="/arquivos/demo.sqlite3">Banco SQLite ↓</a>' if demonstracao else ""
        ),
        download_codigo=(
            '<a href="/arquivos/monitor-de-sessoes.zip">Código-fonte ↓</a>'
            if pacote_disponivel else ""
        ),
        total_maquinas=len(maquinas),
        total_usuarios=totais["usuarios"],
        total_abertas=totais["abertas"],
        total_encerradas=totais["encerradas"],
        total_alertas="1 alerta" if len(alertas) == 1 else f"{len(alertas)} alertas",
        referencia=(
            f"Último evento em {referencia.astimezone(FUSO_PAINEL):%d/%m/%Y às %H:%M} (UTC−03:00)."
            if referencia else "Importe eventos para começar a análise."
        ),
        alertas="".join(item_alerta(alerta) for alerta in alertas)
        or '<li class="lista-vazia">Nenhum alerta pelas regras configuradas.</li>',
        lacunas=renderizar_lacunas(comparacao),
        maquinas="".join(item_maquina(nome, usuarios) for nome, usuarios in maquinas.items())
        or '<li class="lista-vazia">Nenhuma máquina cadastrada.</li>',
        opcoes_maquinas=opcoes(
            [("", "Todas as máquinas"), *((nome, nome) for nome in maquinas)], maquina
        ),
        opcoes_acoes=opcoes([("", "Todos os eventos"), *ROTULOS_ACAO.items()], acao),
        filtro_usuario=escape(usuario),
        linhas="".join(linha_evento(evento) for evento in eventos)
        or '<tr><td colspan="4" class="tabela-vazia">Nenhum evento encontrado.</td></tr>',
        intervalo=intervalo,
        anterior=(
            f'<a href="{link_pagina(pagina - 1)}">Anterior</a>'
            if pagina > 1 else '<span aria-disabled="true">Anterior</span>'
        ),
        proxima=(
            f'<a href="{link_pagina(pagina + 1)}">Próxima</a>'
            if pagina < paginas else '<span aria-disabled="true">Próxima</span>'
        ),
    ).encode("utf-8")
