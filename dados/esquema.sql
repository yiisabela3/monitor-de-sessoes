CREATE TABLE IF NOT EXISTS sessoes (
    maquina TEXT NOT NULL,
    sessao TEXT NOT NULL,
    usuario TEXT NOT NULL,
    login_em TEXT NOT NULL,
    logout_em TEXT,
    PRIMARY KEY (maquina, sessao),
    CHECK (logout_em IS NULL OR logout_em >= login_em)
);

CREATE VIEW IF NOT EXISTS eventos AS
    SELECT login_em AS horario, maquina, sessao, usuario, 'login' AS acao
    FROM sessoes
    UNION ALL
    SELECT logout_em, maquina, sessao, usuario, 'logout'
    FROM sessoes
    WHERE logout_em IS NOT NULL;

CREATE INDEX IF NOT EXISTS sessoes_usuario_maquina
    ON sessoes (usuario, maquina, login_em);

CREATE TABLE IF NOT EXISTS falhas_login (
    horario TEXT NOT NULL,
    maquina TEXT NOT NULL,
    usuario TEXT NOT NULL,
    referencia TEXT NOT NULL,
    PRIMARY KEY (maquina, usuario, horario, referencia)
);

CREATE VIEW IF NOT EXISTS atividade AS
    SELECT horario, maquina, sessao, usuario, acao FROM eventos
    UNION ALL
    SELECT horario, maquina, referencia, usuario, 'falha_login' FROM falhas_login;
