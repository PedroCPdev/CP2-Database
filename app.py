"""
app.py — Grand Tech Gala: Motor de Fila de Espera
Flask + Oracle DB + PL/SQL com Cursores Explícitos
"""
import os
from flask import Flask, render_template, request, jsonify, redirect, url_for
from dotenv import load_dotenv

import db
import plsql_engine

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-key-insecure")


# ── Utilitário ──────────────────────────────────────────────────────────────

def get_conn():
    return db.get_connection()


# ── Rotas ───────────────────────────────────────────────────────────────────

@app.route("/")
def portal():
    return redirect(url_for("grand_tech_gala"))


@app.route("/desafio/grand-tech-gala")
@app.route("/desafio/grand-tech-gala/<int:evento_id>")
def grand_tech_gala(evento_id: int = 1):
    """Página do desafio Grand Tech Gala."""
    try:
        conn         = get_conn()
        inscricoes   = plsql_engine.listar_inscricoes(conn, evento_id)
        historico    = plsql_engine.listar_historico(conn, evento_id)
        eventos      = plsql_engine.listar_eventos(conn)
        conn.close()
        evento_atual = next((e for e in eventos if e["id"] == evento_id), None)
    except Exception as e:
        inscricoes, historico, eventos, evento_atual = [], [], [], None
        app.logger.error(f"Erro ao carregar página: {e}")

    return render_template(
        "grand_tech_gala.html",
        evento_id    = evento_id,
        inscricoes   = inscricoes,
        historico    = historico,
        evento_atual = evento_atual,
    )


@app.route("/api/executar", methods=["POST"])
def api_executar():
    """
    Endpoint AJAX: executa o bloco PL/SQL de promoção de waitlist.
    Retorna JSON com o resultado da operação.
    """
    data = request.get_json(force=True)

    try:
        evento_id = int(data.get("evento_id", 1))
        vagas     = int(data.get("vagas", 1))
    except (TypeError, ValueError):
        return jsonify({"sucesso": False, "mensagem": "Parâmetros inválidos."}), 400

    if vagas < 1:
        return jsonify({"sucesso": False, "mensagem": "Número de vagas deve ser ≥ 1."}), 400

    try:
        conn       = get_conn()
        resultado  = plsql_engine.executar_promover_waitlist(conn, evento_id, vagas)

        # Recarrega listas atualizadas para enviar ao frontend
        resultado["inscricoes"] = plsql_engine.listar_inscricoes(conn, evento_id)
        resultado["historico"]  = plsql_engine.listar_historico(conn, evento_id)
        conn.close()
    except Exception as e:
        app.logger.error(f"Erro na execução PL/SQL: {e}")
        return jsonify({
            "sucesso":  False,
            "mensagem": f"Erro interno: {str(e)}",
        }), 500

    return jsonify(resultado)


@app.route("/api/inscricoes/<int:evento_id>")
def api_inscricoes(evento_id: int):
    """Retorna as inscrições de um evento em JSON."""
    try:
        conn       = get_conn()
        inscricoes = plsql_engine.listar_inscricoes(conn, evento_id)
        conn.close()
        return jsonify(inscricoes)
    except Exception as e:
        return jsonify({"erro": str(e)}), 500





@app.route("/api/resetar", methods=["POST"])
def api_resetar():
    """Reseta todas as inscrições do evento para WAITLIST e limpa o histórico."""
    data = request.get_json(force=True)
    try:
        evento_id = int(data.get("evento_id", 1))
    except (TypeError, ValueError):
        return jsonify({"sucesso": False, "mensagem": "Parâmetro inválido."}), 400

    try:
        conn = get_conn()
        resultado = plsql_engine.resetar_inscricoes(conn, evento_id)
        resultado["inscricoes"] = plsql_engine.listar_inscricoes(conn, evento_id)
        resultado["historico"]  = plsql_engine.listar_historico(conn, evento_id)
        conn.close()
    except Exception as e:
        app.logger.error(f"Erro no reset: {e}")
        return jsonify({"sucesso": False, "mensagem": f"Erro interno: {str(e)}"}), 500

    return jsonify(resultado)


@app.route("/api/cancelar", methods=["POST"])
def api_cancelar():
    """Cancela uma inscrição específica."""
    data = request.get_json(force=True)
    try:
        inscricao_id = int(data.get("inscricao_id"))
        evento_id    = int(data.get("evento_id", 1))
    except (TypeError, ValueError):
        return jsonify({"sucesso": False, "mensagem": "Parâmetro inválido."}), 400

    try:
        conn = get_conn()
        resultado = plsql_engine.cancelar_inscricao(conn, inscricao_id)
        resultado["inscricoes"] = plsql_engine.listar_inscricoes(conn, evento_id)
        resultado["historico"]  = plsql_engine.listar_historico(conn, evento_id)
        conn.close()
    except Exception as e:
        app.logger.error(f"Erro ao cancelar: {e}")
        return jsonify({"sucesso": False, "mensagem": f"Erro interno: {str(e)}"}), 500

    return jsonify(resultado)

if __name__ == "__main__":
    debug = os.getenv("FLASK_DEBUG", "True").lower() == "true"
    app.run(debug=debug, port=5000)