from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from itertools import groupby


FUSO_PAINEL = timezone(timedelta(hours=-3))
INICIO_TURNO = 7
FIM_TURNO = 20
LIMITE_SESSAO_HORAS = 8
LIMITE_FALHAS = 5
JANELA_FALHAS_MINUTOS = 10


@dataclass
class Alerta:
    titulo: str
    usuario: str
    maquina: str
    horario: datetime
    motivo: str
    prioridade_alta: bool = False


def buscar_alertas(banco, fonte):
    # fonte é um nome fixo escolhido pelo painel, com suporte para bancos anteriores.
    ultimo_evento = banco.execute(f"SELECT MAX(horario) FROM {fonte}").fetchone()[0]
    if ultimo_evento is None:
        return [], None

    referencia = datetime.fromisoformat(ultimo_evento)
    limite_sessao = timedelta(hours=LIMITE_SESSAO_HORAS)
    alertas = []
    for sessao in banco.execute("SELECT maquina, usuario, sessao, login_em, logout_em FROM sessoes"):
        inicio = datetime.fromisoformat(sessao["login_em"])
        hora_local = inicio.astimezone(FUSO_PAINEL).hour
        if not INICIO_TURNO <= hora_local < FIM_TURNO:
            alertas.append(Alerta(
                "Login fora do horário", sessao["usuario"], sessao["maquina"], inicio,
                f"Entrada fora do período de {INICIO_TURNO:02d}h a {FIM_TURNO:02d}h.",
            ))
        if sessao["logout_em"] is None and referencia - inicio >= limite_sessao:
            horas = (referencia - inicio) // timedelta(hours=1)
            alertas.append(Alerta(
                "Sessão aberta por muito tempo", sessao["usuario"], sessao["maquina"],
                referencia, f"Sessão {sessao['sessao']} com {horas}h ou mais sem logout registrado.",
            ))

    sobreposicoes = banco.execute(
        """
        SELECT a.usuario, a.maquina AS primeira, b.maquina AS segunda,
               MAX(MAX(a.login_em, b.login_em)) AS horario
        FROM sessoes a
        JOIN sessoes b ON a.usuario = b.usuario AND a.maquina < b.maquina
        WHERE (a.logout_em IS NULL OR a.login_em < a.logout_em)
          AND (b.logout_em IS NULL OR b.login_em < b.logout_em)
          AND (a.logout_em IS NULL OR b.login_em < a.logout_em)
          AND (b.logout_em IS NULL OR a.login_em < b.logout_em)
        GROUP BY a.usuario, a.maquina, b.maquina
        """
    )
    for par in sobreposicoes:
        alertas.append(Alerta(
            "Sessões simultâneas", par["usuario"], f"{par['primeira']} e {par['segunda']}",
            datetime.fromisoformat(par["horario"]), "A mesma conta teve sessões sobrepostas.",
        ))

    tentativas = banco.execute(
        f"""
        SELECT maquina, usuario, horario FROM {fonte}
        WHERE acao = 'falha_login'
        ORDER BY maquina, usuario, horario
        """
    )
    janela_falhas = timedelta(minutes=JANELA_FALHAS_MINUTOS)
    for (maquina, usuario), grupo in groupby(tentativas, lambda linha: (linha["maquina"], linha["usuario"])):
        ultimas = deque()
        alerta = None
        for tentativa in grupo:
            horario = datetime.fromisoformat(tentativa["horario"])
            while ultimas and horario - ultimas[0] > janela_falhas:
                ultimas.popleft()
            ultimas.append(horario)
            if len(ultimas) >= LIMITE_FALHAS:
                alerta = Alerta(
                    "Falhas de login repetidas", usuario, maquina, horario,
                    f"{len(ultimas)} tentativas malsucedidas em até {JANELA_FALHAS_MINUTOS} min.",
                    prioridade_alta=True,
                )
        if alerta is not None:
            alertas.append(alerta)

    alertas.sort(key=lambda alerta: (alerta.prioridade_alta, alerta.horario), reverse=True)
    return alertas, referencia
