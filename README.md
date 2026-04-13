# Grand Tech Gala — Checkpoint 2: PL/SQL + Python no Oracle

Motor de Fila de Espera com **Cursores Explícitos PL/SQL** e interface web Flask.

---

## Estrutura do Projeto

```
grand_tech_gala/
├── app.py              # Aplicação Flask (rotas e API)
├── db.py               # Conexão Oracle (python-oracledb)
├── plsql_engine.py     # Blocos PL/SQL anônimos com Cursores Explícitos
├── schema.sql          # DDL + dados de exemplo
├── requirements.txt
├── .env.example        # Template de variáveis de ambiente
└── templates/
    ├── base.html           # Layout base
    └── grand_tech_gala.html# Página do desafio
```

---

## Requisitos

- Python 3.11+
- Oracle Database (local via XE, cloud via ADB, ou Docker)
- Oracle Instant Client *(apenas se usar modo `thick` do oracledb)*

---

## Instalação

```bash
# 1. Clone e acesse o projeto
git clone <repo>
cd grand_tech_gala

# 2. Ambiente virtual
python -m venv .venv
source .venv/bin/activate        # Linux/macOS
# .venv\Scripts\activate         # Windows

# 3. Dependências
pip install -r requirements.txt

# 4. Configurar variáveis de ambiente
cp .env.example .env
# Edite .env com suas credenciais Oracle
```

---

## Configuração do Banco de Dados

```bash
# Execute o schema no SQL*Plus, SQLcl ou SQL Developer:
sqlplus usuario/senha@localhost:1521/XEPDB1 @schema.sql

# Ou via SQLcl:
sql usuario/senha@localhost:1521/XEPDB1 @schema.sql
```

---

## Executar

```bash
python app.py
# Acesse: http://localhost:5000
```

---

## Rotas da API

| Método | Rota | Descrição |
|--------|------|-----------|
| GET  | `/desafio/grand-tech-gala/<id>` | Página do desafio |
| POST | `/api/executar` | Executa bloco PL/SQL |
| GET  | `/api/inscricoes/<id>` | Lista inscrições (JSON) |

**POST /api/executar — Body:**
```json
{
  "evento_id": 1,
  "vagas": 3
}
```

**Resposta:**
```json
{
  "sucesso": true,
  "promovidos": 3,
  "na_fila": 7,
  "mensagem": "3 inscrição(ões) promovida(s) com sucesso...",
  "inscricoes": [...],
  "historico": [...]
}
```

---

## Como o Cursor Explícito Funciona

```sql
DECLARE
    CURSOR c_waitlist IS
        SELECT i.ID, u.NOME, u.PRIORIDADE, i.DATA_INSCRICAO, ...
        FROM INSCRICOES i
        JOIN USUARIOS u ON u.ID = i.USUARIO_ID
        WHERE i.EVENTO_ID = :p_evento_id AND i.STATUS = 'WAITLIST'
        ORDER BY u.PRIORIDADE DESC, i.DATA_INSCRICAO ASC
        FOR UPDATE OF i.STATUS NOWAIT;   -- bloqueio pessimista
BEGIN
    OPEN c_waitlist;     -- ① Abre
    LOOP
        FETCH c_waitlist INTO v_rec;   -- ② Busca um a um
        EXIT WHEN c_waitlist%NOTFOUND OR v_promovidos >= :p_vagas;

        UPDATE INSCRICOES SET STATUS = 'CONFIRMADO'
        WHERE CURRENT OF c_waitlist;   -- UPDATE posicional

        INSERT INTO HISTORICO_STATUS ...;  -- Log por promoção

        v_promovidos := v_promovidos + 1;
    END LOOP;
    CLOSE c_waitlist;    -- ③ Fecha
    COMMIT;
EXCEPTION
    WHEN OTHERS THEN
        IF c_waitlist%ISOPEN THEN CLOSE c_waitlist; END IF;
        ROLLBACK; RAISE;
END;
```

**Por que Cursor Explícito e não Implícito?**
- Controle granular de `OPEN` / `FETCH` / `CLOSE`
- `FOR UPDATE NOWAIT` → bloqueio pessimista para concorrência
- `WHERE CURRENT OF` → UPDATE posicional seguro sem re-buscar ID
- `%ISOPEN` no handler de exceção → garante fechamento correto

---

## Lógica de Negócio: Ordem de Prioridade

| Prioridade | Tipo     | Ordem |
|-----------|----------|-------|
| 3         | Platinum | 1º    |
| 2         | VIP      | 2º    |
| 1         | Normal   | 3º    |

Dentro do mesmo nível de prioridade, desempate por `DATA_INSCRICAO ASC`
(quem entrou primeiro na fila é promovido primeiro).

---

## Critérios Atendidos

| Critério | Peso | Implementado |
|----------|------|-------------|
| Originalidade da Interface (Flask + dark UI) | 20% | ✓ |
| Cursor Explícito com OPEN/FETCH/CLOSE + FOR UPDATE + WHERE CURRENT OF | 40% | ✓ |
| Tratamento de exceções + COMMIT/ROLLBACK | 20% | ✓ |
| Lógica de prioridade + auditoria dupla (HISTORICO_STATUS + LOG_AUDITORIA) | 20% | ✓ |
