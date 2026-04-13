"""
db.py — Gerenciamento de conexão com Oracle Database via python-oracledb
"""
import os
from pathlib import Path
import oracledb
from dotenv import load_dotenv

load_dotenv()

def get_connection() -> oracledb.Connection:
    """
    Retorna uma conexão com o Oracle Database.
    Usa variáveis de ambiente definidas no .env
    """
    user     = os.getenv("ORACLE_USER")
    password = os.getenv("ORACLE_PASSWORD")
    dsn      = os.getenv("ORACLE_DSN")

    if not all([user, password, dsn]):
        raise EnvironmentError(
            f"Variáveis de ambiente ORACLE_USER, ORACLE_PASSWORD e ORACLE_DSN "
            f"não encontradas. Verifique o arquivo .env em: {_ENV_PATH}"
        )

    conn = oracledb.connect(user=user, password=password, dsn=dsn)
    return conn
