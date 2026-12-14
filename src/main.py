import os
import requests
import json
from dotenv import load_dotenv
import sqlite3

"""
Estruturação de um projeto Python com ambiente virtual, gerenciamento seguro de credenciais por variáveis de ambiente e integração com API REST utilizando requisições HTTP para autenticação.
"""


# carrega as variáveis do arquivo .env
load_dotenv()

clientId = os.getenv("clientId")
clientSecret = os.getenv("clientSecret")

# verifica se as credenciais foram carregadas
if not clientId or not clientSecret:
    raise ValueError("credenciais da Pluggy não encontradas no .env")

# lê o arquivo de configuração dos bancos
with open("./config/bancos.json", "r", encoding="utf-8") as arquivo:
    config = json.load(arquivo)

bancos = config["bancos"]

print("Bancos encontrados:", len(bancos))



# url da API de autenticação da Pluggy
url = "https://api.pluggy.ai/auth"

# dicionário com as credenciais
payload = {
    "clientId": clientId,
    "clientSecret": clientSecret
}

# tentativa de enviar requisição de dados que a api vai buscar comunicar
try:
    # envia a requisição POST para a url com os dados do payload
    response = requests.post(url, json=payload, timeout=30)

    # verifica se a resposta indica algum erro HTTP
    response.raise_for_status()

    # converte a resposta JSON em um dicionário
    data = response.json()

    # recupera a API Key
    api_key = data.get("apiKey")

    if not api_key:
        raise ValueError("a resposta não contém uma API Key.")

    print("autenticação realizada.")
    print("API Key recebida:", bool(api_key))

    # === CONECTAR AO BANCO DE DADOS ===

    conexao = sqlite3.connect("database/financas.db")   # abre uma conexão com o banco. se o arquivo ainda não existir, ele será criado.

    cursor = conexao.cursor()   # cria o cursor, que é o objeto que utilizamos para executar comandos SQL.

    print("conexão com o banco de dados realizada.")

    # === criar tabela de transações ===

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS transacoes (
            id TEXT PRIMARY KEY,
            banco TEXT,
            conta TEXT,
            account_id TEXT,
            account_type TEXT,
            descricao TEXT,
            valor REAL,
            data TEXT,
            categoria TEXT,
            tipo TEXT,
            status TEXT
        )
    """)

    conexao.commit()

    print("Tabela de transações criada ou já existente!")



    # ==== consultar a conta de todos os bancos ====
    headers = {
            "X-API-KEY": api_key
        }
    
    url_accounts = "https://api.pluggy.ai/accounts"
    
    todas_contas = []

    for banco in bancos:   

        params = {
            "itemId": banco["itemid"]
        }

        accounts_response = requests.get(
        url_accounts,
        headers=headers,
        params=params,
        timeout=30
        )

        accounts_response.raise_for_status()

        accounts_data = accounts_response.json()
        contas = accounts_data.get("results", [])

        for conta in contas:
            todas_contas.append({
                "banco": banco["banco"],
                "accountId": conta.get("id"),
                "accountName": conta.get("name"),
                "accountType": conta.get("type")
            })

    # === consulta transações de cada conta ===
    url_transactions = "https://api.pluggy.ai/v2/transactions"
    todas_transacoes = []

    for conta in todas_contas:
        params = {
            "accountId": conta["accountId"]
        }

        # ? - entender melhor
        transactions_response = requests.get(   # cria variável chamada transactions_response que faz uma solicitação (request.get, solicitação GET da biblioteca requests)
            url_transactions,   # endereço da API que queremos acessar
            headers=headers,    # diz para o python qual endpoint (tipo /auth, /accounts...) queremos usar; usa o headers que foi definido lá em cima (api key que recebemos), ou seja autoriza a entrada na url
            params=params,  # parâmetros da consulta
            timeout=30  # limite de tempo para consulta
        )

        while True:
            transactions_response.raise_for_status() # ?

            transactions_data = transactions_response.json()
            transacoes = transactions_data.get("results", [])

            for transacao in transacoes:
                todas_transacoes.append({
                    "banco": conta["banco"],
                    "conta": conta["accountName"],
                    "accountId": conta["accountId"],
                    "accountType": conta["accountType"],                    
                    "transacao": transacao
                })

            # verifica se existe uma próxima página
            next_page = transactions_data.get("next")
            if not next_page:
                break

            transactions_response = requests.get(
                url_transactions + next_page,
                headers=headers,
                timeout=30
            )
    print("\n=== RESULTADO DA COLETA ===")
    print("Total de contas:", len(todas_contas))
    print("Total de transações:", len(todas_transacoes))

    # === inserir transações no banco de dados ===

    for item in todas_transacoes:
        transacao = item["transacao"]

        cursor.execute("""
            INSERT OR IGNORE INTO transacoes (
                id,
                banco,
                conta,
                account_id,
                account_type,
                descricao,
                valor,
                data,
                categoria,
                tipo,
                status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            transacao.get("id"),
            item["banco"],
            item["conta"],
            item["accountId"],
            item["accountType"],
            transacao.get("description"),
            transacao.get("amount"),
            transacao.get("date"),
            transacao.get("category"),
            transacao.get("type"),
            transacao.get("status")
        ))

    conexao.commit()

    print("Transações salvas no banco de dados!")

    cursor.execute("""
        SELECT account_type, COUNT(*)
        FROM transacoes
        GROUP BY account_type
    """)

    print("\n=== DISTRIBUIÇÃO POR TIPO DE CONTA ===")

    for resultado in cursor.fetchall():
        print(resultado)

    cursor.execute("""
        SELECT COUNT(*)
        FROM transacoes
        WHERE account_type IS NULL
    """)

    print("Transações sem tipo:", cursor.fetchone()[0])

    # === conferir registros armazenados ===

    cursor.execute("SELECT COUNT(*) FROM transacoes")

    total_salvo = cursor.fetchone()[0]

    print("Total de transações no banco:", total_salvo)

    # === resumo financeiro ===

    cursor.execute("""
        SELECT
            SUM(CASE WHEN valor > 0 THEN valor ELSE 0 END),
            SUM(CASE WHEN valor < 0 THEN valor ELSE 0 END)
        FROM transacoes
        WHERE status = 'POSTED'
    """)

    resultado = cursor.fetchone()

    total_entradas = resultado[0] or 0
    total_saidas = abs(resultado[1] or 0)

    saldo_movimentacoes = total_entradas - total_saidas

    print("\n=== RESUMO FINANCEIRO ===")
    print(f"Total de entradas: R$ {total_entradas:.2f}")
    print(f"Total de saídas: R$ {total_saidas:.2f}")
    print(f"Saldo das movimentações: R$ {saldo_movimentacoes:.2f}")

    # === valores por categoria ===

    cursor.execute("""
        SELECT
            categoria,
            COUNT(*),
            SUM(valor)
        FROM transacoes
        WHERE status = 'POSTED'
        GROUP BY categoria
        ORDER BY ABS(SUM(valor)) DESC
    """)

    categorias = cursor.fetchall()

    print("\n=== MOVIMENTAÇÕES POR CATEGORIA ===")

    for categoria in categorias:
        print(categoria)

    # === investigar valores por categoria e tipo ===

    cursor.execute("""
        SELECT
            categoria,
            tipo,
            COUNT(*),
            SUM(valor)
        FROM transacoes
        WHERE status = 'POSTED'
        GROUP BY categoria, tipo
        ORDER BY categoria, tipo
    """)

    resultados = cursor.fetchall()

    print("\n=== CATEGORIAS POR TIPO DE TRANSAÇÃO ===")

    for resultado in resultados:
        print(resultado)

    cursor.execute("""
        SELECT
            banco,
            conta,
            tipo,
            COUNT(*),
            SUM(valor),
            MIN(valor),
            MAX(valor)
        FROM transacoes
        WHERE status = 'POSTED'
        GROUP BY banco, conta, tipo
        ORDER BY banco, conta, tipo
    """)

    resultados = cursor.fetchall()

    print("\n=== MOVIMENTAÇÕES POR CONTA ===")

    for resultado in resultados:
        print(resultado)

    conexao.close()


except requests.exceptions.HTTPError as error:
    print("Erro HTTP:", error.response.status_code)
    print("Detalhes:", error.response.text)

except requests.exceptions.RequestException as error:
    print("Erro na comunicação com a Pluggy:", error)
