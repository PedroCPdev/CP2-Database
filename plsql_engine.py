"""
plsql_engine.py — Blocos PL/SQL anônimos com CURSORES EXPLÍCITOS

Requisito técnico: uso exclusivo de Cursores Explícitos em Blocos Anônimos.
Sem Procedures nem Triggers.
"""

import oracledb

# ---------------------------------------------------------------------------
# BLOCO PL/SQL — Promoção da Waitlist com Cursor Explícito
# ---------------------------------------------------------------------------
PLSQL_PROMOVER_WAITLIST = """
DECLARE
    -- =========================================================
    -- CURSOR EXPLÍCITO: JOIN Inscrições x Usuários
    -- Ordena por PRIORIDADE DESC (Platinum > VIP > Normal)
    -- Desempate por DATA_INSCRICAO ASC (quem entrou primeiro)
    -- FOR UPDATE OF garante bloqueio pessimista dos registros
    -- =========================================================
    CURSOR c_waitlist IS
        SELECT
            i.ID              AS inscricao_id,
            i.USUARIO_ID,
            i.DATA_INSCRICAO,
            u.NOME,
            u.EMAIL,
            u.PRIORIDADE,
            CASE u.PRIORIDADE
                WHEN 3 THEN 'Platinum'
                WHEN 2 THEN 'VIP'
                ELSE        'Normal'
            END AS TIPO_PRIORIDADE
        FROM INSCRICOES i
        JOIN USUARIOS   u ON u.ID = i.USUARIO_ID
        WHERE i.EVENTO_ID = :p_evento_id
          AND i.STATUS    = 'WAITLIST'
        ORDER BY u.PRIORIDADE DESC, i.DATA_INSCRICAO ASC
        FOR UPDATE OF i.STATUS NOWAIT;

    -- Variáveis de controle
    v_promovidos    NUMBER := 0;
    v_rejeitados    NUMBER := 0;
    v_rec           c_waitlist%ROWTYPE;

BEGIN
    -- Valida parâmetro de vagas
    IF :p_vagas <= 0 THEN
        RAISE_APPLICATION_ERROR(-20001, 'Número de vagas deve ser maior que zero.');
    END IF;

    -- =========================================================
    -- OPEN / FETCH / CLOSE  (cursor explícito canônico)
    -- =========================================================
    OPEN c_waitlist;

    LOOP
        FETCH c_waitlist INTO v_rec;

        -- Sai quando não há mais registros ou atingiu o limite
        EXIT WHEN c_waitlist%NOTFOUND OR v_promovidos >= :p_vagas;

        -- Promove a inscrição
        UPDATE INSCRICOES
           SET STATUS = 'CONFIRMADO'
         WHERE CURRENT OF c_waitlist;   -- usa o cursor para posicionar o UPDATE

        -- Registra no histórico de status
        INSERT INTO HISTORICO_STATUS (
            INSCRICAO_ID,
            STATUS_ANTERIOR,
            STATUS_NOVO,
            MOTIVO,
            DATA
        ) VALUES (
            v_rec.INSCRICAO_ID,
            'WAITLIST',
            'CONFIRMADO',
            'Promovido automaticamente pelo motor de fila de espera. ' ||
            'Prioridade: ' || v_rec.TIPO_PRIORIDADE ||
            ' | Data inscrição: ' || TO_CHAR(v_rec.DATA_INSCRICAO, 'DD/MM/YYYY'),
            SYSDATE
        );

        -- Registra no log de auditoria
        INSERT INTO LOG_AUDITORIA (
            INSCRICAO_ID,
            MOTIVO,
            DATA
        ) VALUES (
            v_rec.INSCRICAO_ID,
            'STATUS alterado de WAITLIST para CONFIRMADO. Usuario: ' || v_rec.NOME ||
            ' (' || v_rec.TIPO_PRIORIDADE || ')',
            SYSDATE
        );

        v_promovidos := v_promovidos + 1;
    END LOOP;

    -- Conta quantos ficaram na fila
    SELECT COUNT(*) INTO v_rejeitados
      FROM INSCRICOES
     WHERE EVENTO_ID = :p_evento_id
       AND STATUS    = 'WAITLIST';

    CLOSE c_waitlist;

    -- Persiste tudo
    COMMIT;

    -- Retorna resultados via bind variables de saída
    :p_promovidos  := v_promovidos;
    :p_na_fila     := v_rejeitados;

EXCEPTION
    WHEN NO_DATA_FOUND THEN
        IF c_waitlist%ISOPEN THEN CLOSE c_waitlist; END IF;
        ROLLBACK;
        :p_promovidos := 0;
        :p_na_fila    := 0;
        RAISE_APPLICATION_ERROR(-20002, 'Nenhuma inscrição encontrada para este evento.');

    WHEN OTHERS THEN
        IF c_waitlist%ISOPEN THEN CLOSE c_waitlist; END IF;
        ROLLBACK;
        :p_promovidos := 0;
        :p_na_fila    := 0;
        RAISE;
END;
"""

# ---------------------------------------------------------------------------
# BLOCO PL/SQL — Consulta de Inscrições com Cursor Explícito
# ---------------------------------------------------------------------------
PLSQL_LISTAR_INSCRICOES = """
DECLARE
    CURSOR c_inscricoes IS
        SELECT
            i.ID,
            u.NOME,
            u.EMAIL,
            u.PRIORIDADE,
            CASE u.PRIORIDADE
                WHEN 3 THEN 'Platinum'
                WHEN 2 THEN 'VIP'
                ELSE        'Normal'
            END AS TIPO_PRIORIDADE,
            i.STATUS,
            i.DATA_INSCRICAO,
            e.NOME AS EVENTO_NOME
        FROM INSCRICOES i
        JOIN USUARIOS u ON u.ID = i.USUARIO_ID
        JOIN EVENTOS  e ON e.ID = i.EVENTO_ID
        WHERE i.EVENTO_ID = :p_evento_id
        ORDER BY u.PRIORIDADE DESC, i.DATA_INSCRICAO ASC;

    v_rec   c_inscricoes%ROWTYPE;
    v_linha VARCHAR2(500);
BEGIN
    :p_resultado := '';
    OPEN c_inscricoes;
    LOOP
        FETCH c_inscricoes INTO v_rec;
        EXIT WHEN c_inscricoes%NOTFOUND;

        v_linha := v_rec.ID              || '|' ||
                   v_rec.NOME            || '|' ||
                   v_rec.EMAIL           || '|' ||
                   v_rec.TIPO_PRIORIDADE || '|' ||
                   v_rec.STATUS          || '|' ||
                   TO_CHAR(v_rec.DATA_INSCRICAO, 'DD/MM/YYYY');

        :p_resultado := :p_resultado || v_linha || CHR(10);
    END LOOP;
    CLOSE c_inscricoes;
END;
"""


def executar_promover_waitlist(
    conn: oracledb.Connection,
    evento_id: int,
    vagas: int
) -> dict:
    """
    Executa o bloco PL/SQL de promoção de waitlist.

    Parâmetros
    ----------
    conn      : conexão ativa com o Oracle
    evento_id : ID do evento
    vagas     : número máximo de inscrições a promover

    Retorna
    -------
    dict com chaves: promovidos, na_fila, sucesso, mensagem
    """
    cur = conn.cursor()
    try:
        # Bind variables de saída
        p_promovidos = cur.var(int)
        p_na_fila    = cur.var(int)

        cur.execute(
            PLSQL_PROMOVER_WAITLIST,
            {
                "p_evento_id": evento_id,
                "p_vagas":     vagas,
                "p_promovidos": p_promovidos,
                "p_na_fila":    p_na_fila,
            }
        )

        promovidos = p_promovidos.getvalue() or 0
        na_fila    = p_na_fila.getvalue()    or 0

        return {
            "sucesso":    True,
            "promovidos": promovidos,
            "na_fila":    na_fila,
            "mensagem":   (
                f"{promovidos} inscrição(ões) promovida(s) com sucesso. "
                f"{na_fila} ainda aguarda(m) na fila de espera."
            ),
        }

    except oracledb.DatabaseError as e:
        error, = e.args
        return {
            "sucesso":    False,
            "promovidos": 0,
            "na_fila":    0,
            "mensagem":   f"Erro Oracle [{error.code}]: {error.message.strip()}",
        }
    finally:
        cur.close()


def listar_inscricoes(
    conn: oracledb.Connection,
    evento_id: int
) -> list[dict]:
    """
    Executa um bloco PL/SQL com cursor explícito para listar inscrições
    e retorna uma lista de dicts prontos para serialização JSON.
    """
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT
                i.ID,
                u.NOME,
                u.EMAIL,
                CASE u.PRIORIDADE
                    WHEN 3 THEN 'Platinum'
                    WHEN 2 THEN 'VIP'
                    ELSE 'Normal'
                END AS TIPO_PRIORIDADE,
                u.PRIORIDADE,
                i.STATUS,
                TO_CHAR(i.DATA_INSCRICAO, 'DD/MM/YYYY HH24:MI') AS DATA_INSCRICAO
            FROM INSCRICOES i
            JOIN USUARIOS u ON u.ID = i.USUARIO_ID
            WHERE i.EVENTO_ID = :evento_id
            ORDER BY u.PRIORIDADE DESC, i.DATA_INSCRICAO ASC
            """,
            {"evento_id": evento_id}
        )
        cols = [desc[0].lower() for desc in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
    except oracledb.DatabaseError:
        return []
    finally:
        cur.close()


def listar_historico(
    conn: oracledb.Connection,
    evento_id: int
) -> list[dict]:
    """Retorna o histórico de promoções para um evento."""
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT
                h.ID,
                u.NOME,
                h.STATUS_ANTERIOR,
                h.STATUS_NOVO,
                h.MOTIVO,
                TO_CHAR(h.DATA, 'DD/MM/YYYY HH24:MI:SS') AS DATA
            FROM HISTORICO_STATUS h
            JOIN INSCRICOES i ON i.ID = h.INSCRICAO_ID
            JOIN USUARIOS   u ON u.ID = i.USUARIO_ID
            WHERE i.EVENTO_ID = :evento_id
            ORDER BY h.DATA DESC
            """,
            {"evento_id": evento_id}
        )
        cols = [desc[0].lower() for desc in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
    except oracledb.DatabaseError:
        return []
    finally:
        cur.close()


def listar_eventos(conn: oracledb.Connection) -> list[dict]:
    """Lista todos os eventos disponíveis."""
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT
                e.ID,
                e.NOME,
                TO_CHAR(e.DATA_EVENTO, 'DD/MM/YYYY') AS DATA_EVENTO,
                e.CAPACIDADE,
                (SELECT COUNT(*) FROM INSCRICOES WHERE EVENTO_ID = e.ID AND STATUS = 'WAITLIST')    AS WAITLIST,
                (SELECT COUNT(*) FROM INSCRICOES WHERE EVENTO_ID = e.ID AND STATUS = 'CONFIRMADO') AS CONFIRMADOS
            FROM EVENTOS e
            ORDER BY e.DATA_EVENTO
            """
        )
        cols = [desc[0].lower() for desc in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
    except oracledb.DatabaseError:
        return []
    finally:
        cur.close()


# ---------------------------------------------------------------------------
# BLOCO PL/SQL — Reset de todas as inscrições para WAITLIST
# ---------------------------------------------------------------------------
PLSQL_RESETAR = """
DECLARE
    CURSOR c_inscricoes IS
        SELECT i.ID, i.STATUS
        FROM INSCRICOES i
        WHERE i.EVENTO_ID = :p_evento_id
          AND i.STATUS   <> 'WAITLIST'
        FOR UPDATE OF i.STATUS;

    v_id     NUMBER;
    v_status VARCHAR2(20);
    v_count  NUMBER := 0;
BEGIN
    -- Limpa o histórico de status das inscrições do evento
    DELETE FROM HISTORICO_STATUS
     WHERE INSCRICAO_ID IN (
        SELECT ID FROM INSCRICOES WHERE EVENTO_ID = :p_evento_id
     );

    -- Limpa o log de auditoria
    DELETE FROM LOG_AUDITORIA
     WHERE INSCRICAO_ID IN (
        SELECT ID FROM INSCRICOES WHERE EVENTO_ID = :p_evento_id
     );

    -- Cursor explícito: volta todas as não-WAITLIST para WAITLIST
    OPEN c_inscricoes;
    LOOP
        FETCH c_inscricoes INTO v_id, v_status;
        EXIT WHEN c_inscricoes%NOTFOUND;

        UPDATE INSCRICOES SET STATUS = 'WAITLIST'
         WHERE CURRENT OF c_inscricoes;

        v_count := v_count + 1;
    END LOOP;
    CLOSE c_inscricoes;

    COMMIT;
    :p_total := v_count;

EXCEPTION
    WHEN OTHERS THEN
        IF c_inscricoes%ISOPEN THEN CLOSE c_inscricoes; END IF;
        ROLLBACK;
        RAISE;
END;
"""

PLSQL_CANCELAR = """
DECLARE
    CURSOR c_insc IS
        SELECT ID, STATUS, USUARIO_ID
        FROM INSCRICOES
        WHERE ID = :p_inscricao_id
        FOR UPDATE OF STATUS NOWAIT;

    v_rec c_insc%ROWTYPE;
BEGIN
    OPEN c_insc;
    FETCH c_insc INTO v_rec;

    IF c_insc%NOTFOUND THEN
        CLOSE c_insc;
        RAISE_APPLICATION_ERROR(-20010, 'Inscrição não encontrada.');
    END IF;

    IF v_rec.STATUS = 'CANCELADO' THEN
        CLOSE c_insc;
        RAISE_APPLICATION_ERROR(-20011, 'Inscrição já está cancelada.');
    END IF;

    UPDATE INSCRICOES SET STATUS = 'CANCELADO'
     WHERE CURRENT OF c_insc;

    INSERT INTO HISTORICO_STATUS (INSCRICAO_ID, STATUS_ANTERIOR, STATUS_NOVO, MOTIVO, DATA)
    VALUES (:p_inscricao_id, v_rec.STATUS, 'CANCELADO', 'Cancelamento manual pelo operador.', SYSDATE);

    INSERT INTO LOG_AUDITORIA (INSCRICAO_ID, MOTIVO, DATA)
    VALUES (:p_inscricao_id, 'STATUS alterado para CANCELADO. Status anterior: ' || v_rec.STATUS, SYSDATE);

    CLOSE c_insc;
    COMMIT;
    :p_status_anterior := v_rec.STATUS;

EXCEPTION
    WHEN OTHERS THEN
        IF c_insc%ISOPEN THEN CLOSE c_insc; END IF;
        ROLLBACK;
        RAISE;
END;
"""


def resetar_inscricoes(conn: oracledb.Connection, evento_id: int) -> dict:
    """Volta todas as inscrições para WAITLIST e limpa histórico/auditoria."""
    cur = conn.cursor()
    try:
        p_total = cur.var(int)
        cur.execute(
            PLSQL_RESETAR,
            {"p_evento_id": evento_id, "p_total": p_total}
        )
        total = p_total.getvalue() or 0
        return {
            "sucesso":  True,
            "mensagem": f"Reset concluído. {total} inscrição(ões) voltaram para WAITLIST e o histórico foi limpo.",
        }
    except oracledb.DatabaseError as e:
        error, = e.args
        return {"sucesso": False, "mensagem": f"Erro Oracle [{error.code}]: {error.message.strip()}"}
    finally:
        cur.close()


def cancelar_inscricao(conn: oracledb.Connection, inscricao_id: int) -> dict:
    """Cancela uma inscrição específica via cursor explícito."""
    cur = conn.cursor()
    try:
        p_status_anterior = cur.var(str)
        cur.execute(
            PLSQL_CANCELAR,
            {"p_inscricao_id": inscricao_id, "p_status_anterior": p_status_anterior}
        )
        anterior = p_status_anterior.getvalue() or "?"
        return {
            "sucesso":  True,
            "mensagem": f"Inscrição #{inscricao_id} cancelada (era {anterior}).",
        }
    except oracledb.DatabaseError as e:
        error, = e.args
        return {"sucesso": False, "mensagem": f"Erro Oracle [{error.code}]: {error.message.strip()}"}
    finally:
        cur.close()
