# Monitor de sessões

Projeto de estudo em Python e SQL para acompanhar logins e logouts por usuário e máquina. O painel mostra sessões abertas, alertas de segurança, histórico com filtros e lacunas entre os logs de dois sistemas. O banco incluído contém apenas dados fictícios.

![Painel com alertas, comparação de logs e histórico](docs/painel.png)

## Como rodar

Você precisa de Python 3.10 ou superior. O projeto usa apenas a biblioteca padrão, incluindo `sqlite3`.

No terminal, dentro da pasta do projeto, execute:

```sh
python monitor.py
```

Abra [http://127.0.0.1:3000](http://127.0.0.1:3000). Se o comando `python` não estiver disponível, use `python3` ou, no Windows, `py`. Pressione **Ctrl+C** no terminal para parar o servidor.

O banco de demonstração vem pronto em [dados/demo.sqlite3](dados/demo.sqlite3). Para gerá-lo a partir do CSV, execute `python monitor.py gerar-demo`. Repetir a importação de eventos idênticos não abre nem fecha sessões adicionais.

## O que conferir no painel

- A demonstração tem **5 máquinas, 6 usuários com sessão aberta, 8 sessões abertas e 10 encerradas**.
- A Ana aparece em `lab-01` com duas sessões abertas e também em `lab-03`. O logout da `S01` encerrou somente aquela sessão.
- A máquina `lab-02` está sem sessões abertas. Ela ainda aparece na lista porque tem histórico.
- Filtre por **ana**, **lab-01** e **Logout** para ver o encerramento da sessão `S01`.

## Alertas de segurança

| Regra | O que gera um alerta |
| --- | --- |
| Falhas de login repetidas | Cinco ou mais falhas para a mesma conta e máquina em uma janela de dez minutos. |
| Sessões simultâneas | Sessões da mesma conta se sobrepõem em duas máquinas diferentes. |
| Login fora do horário | Entrada antes das 07h ou a partir das 20h, em UTC−03:00. |
| Sessão aberta por muito tempo | O último evento importado ocorreu pelo menos oito horas depois de um login sem logout registrado. |

Esses alertas orientam a investigação. Confirme o contexto, como turnos, manutenção e conexões autorizadas. Sessões antigas também podem indicar coleta incompleta. Os limites podem ser ajustados nas constantes em [alertas.py](alertas.py).

O servidor escuta apenas no computador local por padrão. Para disponibilizar um painel com registros reais pela rede, use autenticação, controle de acesso e HTTPS. O projeto ignora novos CSVs e bancos na configuração do Git, com exceção dos arquivos fictícios incluídos. Guarde arquivos de origem com registros reais fora do repositório.

## Como o SQL entra no projeto

[dados/esquema.sql](dados/esquema.sql) cria a tabela `sessoes`. O par `(maquina, sessao)` identifica uma sessão. O código em [banco.py](banco.py) usa `INSERT` para registrar o login e `UPDATE` para preencher o horário de logout. A visão SQL `atividade` reúne logins, logouts e tentativas malsucedidas para o histórico.

Esta consulta lista cada usuário com sessão aberta em cada máquina, mesmo quando ele tem várias sessões na mesma máquina:

```sql
SELECT DISTINCT maquina, usuario
FROM sessoes
WHERE logout_em IS NULL
ORDER BY maquina, usuario;
```

[painel.py](painel.py) executa as consultas do painel e [monitor.py](monitor.py) disponibiliza a página no navegador. A aplicação usa SQLite.

## Comparar logs de dois sistemas

O painel de demonstração compara a [origem](dados/eventos_demo.csv) com o [monitor](dados/eventos_monitor_demo.csv). São **31 eventos em ambos**, **2 ausentes no monitor** e **1 ausente na origem**. Um dos exemplos é o logout da Ana na sessão `S01`, que só aparece na origem.

Para comparar outros CSVs pelo terminal, execute:

```sh
python monitor.py comparar origem.csv monitor.csv
```

Para mostrar a mesma comparação junto ao histórico de um banco já existente, execute:

```sh
python monitor.py --banco meus_eventos.sqlite3 servir --comparar origem.csv monitor.csv
```

Exporte o mesmo intervalo e os mesmos tipos de evento nos dois sistemas. A comparação usa o horário original do evento, convertido para UTC, além da máquina, do usuário, da ação e da referência. Preserve esses campos nos dois CSVs. Registros idênticos repetidos contam uma única vez. Se os arquivos forem atualizados, reinicie o painel para recalcular a comparação.

## Importar outro CSV

Use o mesmo formato do [CSV fictício](dados/eventos_demo.csv):

```csv
data,maquina,usuario,acao,sessao
2026-12-07T09:00:00-03:00,lab-01,ana,login,S01
2026-12-07T09:30:00-03:00,lab-01,ana,logout,S01
2026-12-07T09:32:00-03:00,lab-01,ana,falha_login,F01
```

```sh
python monitor.py --banco meus_eventos.sqlite3 importar meus_eventos.csv
python monitor.py --banco meus_eventos.sqlite3 servir
```

Use datas ISO 8601 com fuso horário. O banco guarda horários em UTC e o painel exibe UTC−03:00. Use um identificador diferente para cada nova sessão da mesma máquina. Importe o login antes do logout ou coloque os dois no mesmo arquivo. Se houver um evento conflitante ou um logout sem login correspondente, a importação reverte as alterações do arquivo inteiro.

Para `falha_login`, a coluna `sessao` pode conter o identificador do evento na origem, como `F01`. Ela pode ficar vazia. Quando o mesmo usuário tem várias tentativas na mesma máquina com o mesmo horário registrado, use identificadores distintos para preservar cada tentativa e evitar contagem dupla na reimportação. Para correlacionar uma conta entre máquinas, use o mesmo nome de usuário em todos os registros daquela conta.

O painel mostra o estado calculado a partir dos CSVs importados. A coleta automática dos logs de Windows ou Linux é uma etapa separada. Mantenha arquivos com logs reais fora do repositório.

## Colocar no GitHub

Para subir este código a um repositório seu, crie um repositório vazio no GitHub. Na pasta extraída do ZIP, execute os comandos abaixo e troque `SEU_USUARIO` pelo seu login:

```sh
git init -b main
git add .
git commit -m "Cria monitor de sessões com Python e SQLite"
git remote add origin https://github.com/SEU_USUARIO/monitor-de-sessoes.git
git push -u origin main
```

Se você já clonou o projeto pelo GitHub, o Git e o remoto já estão configurados. Para ver o painel interativo, execute o Python localmente. A imagem deste README permite ver o painel direto no GitHub.
