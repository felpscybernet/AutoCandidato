"""Funil de candidaturas: cada currículo enviado vira uma candidatura com status e linha do tempo (SQLite)."""
import os
import re
import shutil
import sqlite3
import threading
from contextlib import closing, contextmanager
from datetime import datetime, timedelta

from .utils import (FORMATO_DATA_LOG, converter_data, empresa_pelo_email, formatar_telefone, linha_unica, print_log,
                    remover_acentos)

DB_FILE = "candidaturas.db"
PREFIXO_WHATSAPP = "whatsapp:"  # Currículo enviado pelo WhatsApp: destinatario = "whatsapp:61900004333"
ENVIANDO_WHATSAPP = "Enviando pelo WhatsApp"  # Vaga recebida que está na fila do WhatsApp
AGENDADA_WHATSAPP = "Agendada"  # Espera o horário, o limite por hora/dia ou o fim de uma pausa e sai sozinha

ENVIADO, RESPONDEU, ENTREVISTA, OFERTA, RECUSADO, NAO_ENTREGUE = "Enviado", "Respondeu", "Entrevista", "Oferta", "Recusado", "Não entregue"
SEM_RETORNO = "Sem retorno"  # 30 dias sem resposta: sai do que está andando, mas a resposta que chegar ainda é reconhecida
STATUS = [ENVIADO, RESPONDEU, ENTREVISTA, OFERTA, RECUSADO, NAO_ENTREGUE, SEM_RETORNO]
STATUS_ABERTOS = (ENVIADO, RESPONDEU, ENTREVISTA, SEM_RETORNO)  # Ainda podem receber respostas
STATUS_FINAIS = (OFERTA, RECUSADO, NAO_ENTREGUE)
_ETAPA = {ENVIADO: 0, SEM_RETORNO: 0, RESPONDEU: 1, ENTREVISTA: 2, OFERTA: 3}

SCHEMA = """
CREATE TABLE IF NOT EXISTS candidaturas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    criado_em TEXT NOT NULL,
    atualizado_em TEXT NOT NULL,
    destinatario TEXT NOT NULL,
    remetente TEXT NOT NULL DEFAULT '',
    perfil TEXT NOT NULL DEFAULT '',
    empresa TEXT NOT NULL DEFAULT '',
    vaga TEXT NOT NULL DEFAULT '',
    assunto TEXT NOT NULL DEFAULT '',
    modelo TEXT NOT NULL DEFAULT '',
    origem TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Enviado',
    message_id TEXT NOT NULL DEFAULT '',
    compatibilidade INTEGER,
    texto_vaga TEXT NOT NULL DEFAULT '',
    notas TEXT NOT NULL DEFAULT '',
    followups_enviados INTEGER NOT NULL DEFAULT 0,
    followup_desativado INTEGER NOT NULL DEFAULT 0,
    ultimo_contato_em TEXT,
    resposta_em TEXT,
    resposta_resumo TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_candidaturas_destinatario ON candidaturas(destinatario);
CREATE INDEX IF NOT EXISTS idx_candidaturas_status ON candidaturas(status);

CREATE TABLE IF NOT EXISTS eventos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidatura_id INTEGER NOT NULL REFERENCES candidaturas(id) ON DELETE CASCADE,
    data TEXT NOT NULL,
    tipo TEXT NOT NULL,
    descricao TEXT NOT NULL DEFAULT '',
    message_id TEXT
);
-- Cada e-mail (Message-ID) só é processado uma vez
CREATE UNIQUE INDEX IF NOT EXISTS idx_eventos_message_id ON eventos(message_id) WHERE message_id IS NOT NULL AND message_id <> '';

CREATE TABLE IF NOT EXISTS meta (chave TEXT PRIMARY KEY, valor TEXT);

CREATE TABLE IF NOT EXISTS cache_curriculos (
    caminho TEXT PRIMARY KEY,
    mtime REAL NOT NULL,
    tamanho INTEGER NOT NULL,
    texto TEXT NOT NULL
);

-- Vagas recebidas pelo WhatsApp e o que o app decidiu fazer com cada uma
CREATE TABLE IF NOT EXISTS vagas_recebidas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recebida_em TEXT NOT NULL,
    data_mensagem TEXT,
    origem TEXT NOT NULL DEFAULT '',
    message_id TEXT NOT NULL DEFAULT '',
    cargo TEXT NOT NULL DEFAULT '',
    empresa TEXT NOT NULL DEFAULT '',
    local TEXT NOT NULL DEFAULT '',
    email TEXT NOT NULL DEFAULT '',
    whatsapp TEXT NOT NULL DEFAULT '',
    assunto_pedido TEXT NOT NULL DEFAULT '',
    texto TEXT NOT NULL DEFAULT '',
    compatibilidade INTEGER,
    decisao TEXT NOT NULL,
    motivo TEXT NOT NULL DEFAULT '',
    candidatura_id INTEGER REFERENCES candidaturas(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_vagas_recebidas_data ON vagas_recebidas(recebida_em);

-- Mensagens do WhatsApp já processadas (nunca processa a mesma mensagem duas vezes)
CREATE TABLE IF NOT EXISTS mensagens_whatsapp (message_id TEXT PRIMARY KEY, processada_em TEXT NOT NULL);

-- Entrevistas marcadas (por você ou sugeridas a partir de uma resposta, para você confirmar)
CREATE TABLE IF NOT EXISTS entrevistas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidatura_id INTEGER NOT NULL REFERENCES candidaturas(id) ON DELETE CASCADE,
    data_hora TEXT NOT NULL,
    local TEXT NOT NULL DEFAULT '',
    modalidade TEXT NOT NULL DEFAULT 'Presencial',
    observacoes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Agendada',
    lembrete_enviado INTEGER NOT NULL DEFAULT 0,
    criado_em TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_entrevistas_data ON entrevistas(data_hora);

-- Respostas da IA guardadas (a mesma pergunta não gasta a cota de novo)
CREATE TABLE IF NOT EXISTS cache_ia (chave TEXT PRIMARY KEY, criado_em TEXT NOT NULL, resposta TEXT NOT NULL);

-- Pausas dos envios pelo WhatsApp (aviso de conta em risco ou envios falhando seguidos) e quando você retomou
CREATE TABLE IF NOT EXISTS alertas_whatsapp (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    criado_em TEXT NOT NULL,
    tipo TEXT NOT NULL,
    motivo TEXT NOT NULL DEFAULT '',
    pausa_ate TEXT NOT NULL,
    retomado_em TEXT
);

-- Próximas ações que você marcou como feitas ou adiou
CREATE TABLE IF NOT EXISTS acoes_feitas (chave TEXT PRIMARY KEY, feito_em TEXT NOT NULL, adiar_ate TEXT NOT NULL DEFAULT '');

-- Registro do que foi enviado em cada candidatura. Só recebe linhas novas: nada aqui é alterado nem apagado
CREATE TABLE IF NOT EXISTS registro_envios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidatura_id INTEGER NOT NULL,
    enviado_em TEXT NOT NULL,
    canal TEXT NOT NULL,
    destino TEXT NOT NULL,
    assunto TEXT NOT NULL DEFAULT '',
    mensagem TEXT NOT NULL DEFAULT '',
    curriculo TEXT NOT NULL DEFAULT '',
    curriculo_sha256 TEXT NOT NULL DEFAULT '',
    anuncio TEXT NOT NULL DEFAULT '',
    anuncio_imagem TEXT NOT NULL DEFAULT '',
    anuncio_link TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_registro_envios_candidatura ON registro_envios(candidatura_id);
CREATE TRIGGER IF NOT EXISTS registro_envios_nao_muda BEFORE UPDATE ON registro_envios BEGIN SELECT RAISE(ABORT, 'o registro de envios não muda'); END;
CREATE TRIGGER IF NOT EXISTS registro_envios_nao_some BEFORE DELETE ON registro_envios BEGIN SELECT RAISE(ABORT, 'o registro de envios não muda'); END;

-- Posts do LinkedIn: um rascunho por dia. Quem publica é você
CREATE TABLE IF NOT EXISTS posts_linkedin (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dia TEXT NOT NULL,
    criado_em TEXT NOT NULL,
    noticia_titulo TEXT NOT NULL DEFAULT '',
    noticia_link TEXT NOT NULL DEFAULT '',
    noticia_resumo TEXT NOT NULL DEFAULT '',
    fonte TEXT NOT NULL DEFAULT '',
    tema TEXT NOT NULL DEFAULT '',
    texto TEXT NOT NULL DEFAULT '',
    avisos TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Rascunho',
    publicado_em TEXT NOT NULL DEFAULT '',
    urn TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_posts_linkedin_dia ON posts_linkedin(dia);

-- Etapas de cada processo seletivo, além do status geral da candidatura
CREATE TABLE IF NOT EXISTS etapas_processo (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidatura_id INTEGER NOT NULL REFERENCES candidaturas(id) ON DELETE CASCADE,
    ordem INTEGER NOT NULL DEFAULT 0,
    nome TEXT NOT NULL,
    situacao TEXT NOT NULL DEFAULT 'Pendente',
    data_prevista TEXT NOT NULL DEFAULT '',
    concluida_em TEXT NOT NULL DEFAULT '',
    observacoes TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_etapas_candidatura ON etapas_processo(candidatura_id);

-- O que aconteceu em cada entrevista, nas suas palavras. Nunca vai para o recrutador
CREATE TABLE IF NOT EXISTS diario_entrevistas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidatura_id INTEGER NOT NULL REFERENCES candidaturas(id) ON DELETE CASCADE,
    entrevista_id INTEGER,
    criado_em TEXT NOT NULL,
    entrevistador TEXT NOT NULL DEFAULT '',
    perguntas TEXT NOT NULL DEFAULT '',
    dificuldades TEXT NOT NULL DEFAULT '',
    salario TEXT NOT NULL DEFAULT '',
    jornada TEXT NOT NULL DEFAULT '',
    beneficios TEXT NOT NULL DEFAULT '',
    atividades TEXT NOT NULL DEFAULT '',
    retorno_ate TEXT NOT NULL DEFAULT '',
    notas TEXT NOT NULL DEFAULT '',
    resumo TEXT NOT NULL DEFAULT ''
);

-- Propostas recebidas, para comparar lado a lado
CREATE TABLE IF NOT EXISTS propostas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidatura_id INTEGER REFERENCES candidaturas(id) ON DELETE SET NULL,
    criado_em TEXT NOT NULL,
    empresa TEXT NOT NULL DEFAULT '',
    cargo TEXT NOT NULL DEFAULT '',
    salario_bruto REAL,
    beneficios TEXT NOT NULL DEFAULT '',
    jornada TEXT NOT NULL DEFAULT '',
    escala TEXT NOT NULL DEFAULT '',
    modalidade TEXT NOT NULL DEFAULT '',
    endereco TEXT NOT NULL DEFAULT '',
    contrato TEXT NOT NULL DEFAULT '',
    experiencia TEXT NOT NULL DEFAULT '',
    responder_ate TEXT NOT NULL DEFAULT '',
    observacoes TEXT NOT NULL DEFAULT ''
);

-- Cada vez que uma vaga foi lida de novo: o que estava antes e o que a IA leu
CREATE TABLE IF NOT EXISTS analises_vaga (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vaga_id INTEGER NOT NULL,
    criado_em TEXT NOT NULL,
    antes TEXT NOT NULL DEFAULT '',
    depois TEXT NOT NULL DEFAULT '',
    provedor TEXT NOT NULL DEFAULT '',
    versao_prompt TEXT NOT NULL DEFAULT ''
);

-- Versões dos prompts: nasce uma linha quando o texto muda no código
CREATE TABLE IF NOT EXISTS versoes_prompt (versao TEXT PRIMARY KEY, tarefa TEXT NOT NULL, criado_em TEXT NOT NULL, texto TEXT NOT NULL DEFAULT '');

-- Leituras da IA que você conferiu, campo por campo
CREATE TABLE IF NOT EXISTS avaliacoes_ia (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    vaga_id INTEGER NOT NULL,
    criado_em TEXT NOT NULL,
    modelo TEXT NOT NULL DEFAULT '',
    notas TEXT NOT NULL DEFAULT '{}'
);

-- Documentos que as empresas costumam pedir: só o endereço e a impressão digital do arquivo
CREATE TABLE IF NOT EXISTS documentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    criado_em TEXT NOT NULL,
    nome TEXT NOT NULL,
    categoria TEXT NOT NULL,
    caminho TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    tamanho INTEGER NOT NULL DEFAULT 0,
    atualizado_em TEXT NOT NULL DEFAULT ''
);

-- Robô de respostas: a resposta que a IA escreveu para cada mensagem nova de um recrutador (enviada sozinha, esperando você...)
CREATE TABLE IF NOT EXISTS respostas_robo (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidatura_id INTEGER NOT NULL REFERENCES candidaturas(id) ON DELETE CASCADE,
    criado_em TEXT NOT NULL,
    canal TEXT NOT NULL,
    recebida_id TEXT NOT NULL UNIQUE,
    recebida_em TEXT NOT NULL DEFAULT '',
    de TEXT NOT NULL DEFAULT '',
    assunto TEXT NOT NULL DEFAULT '',
    referencias TEXT NOT NULL DEFAULT '',
    mensagem TEXT NOT NULL DEFAULT '',
    quem_escreveu TEXT NOT NULL DEFAULT '',
    categoria TEXT NOT NULL DEFAULT '',
    resumo TEXT NOT NULL DEFAULT '',
    resposta TEXT NOT NULL DEFAULT '',
    anexar_curriculo INTEGER NOT NULL DEFAULT 0,
    precisa_de_voce TEXT NOT NULL DEFAULT '',
    situacao TEXT NOT NULL,
    motivo TEXT NOT NULL DEFAULT '',
    sozinha INTEGER NOT NULL DEFAULT 0,
    enviar_depois_de TEXT NOT NULL DEFAULT '',
    enviada_em TEXT NOT NULL DEFAULT '',
    enviada_id TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_respostas_robo_candidatura ON respostas_robo(candidatura_id);

-- Diário da busca: as suas anotações, fora de qualquer candidatura
CREATE TABLE IF NOT EXISTS anotacoes_busca (id INTEGER PRIMARY KEY AUTOINCREMENT, criado_em TEXT NOT NULL, texto TEXT NOT NULL);

-- Contatos de uma candidatura além do destino do envio: o telefone da assinatura do recrutador e o número ou e-mail que você confirmou
CREATE TABLE IF NOT EXISTS contatos_candidatura (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidatura_id INTEGER NOT NULL REFERENCES candidaturas(id) ON DELETE CASCADE,
    tipo TEXT NOT NULL,
    valor TEXT NOT NULL,
    origem TEXT NOT NULL DEFAULT '',
    criado_em TEXT NOT NULL,
    UNIQUE (candidatura_id, tipo, valor)
);
-- Conversas e e-mails de quem não recebeu currículo, mas parece recrutador: esperam você dizer de qual vaga são
CREATE TABLE IF NOT EXISTS possiveis_recrutadores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    criado_em TEXT NOT NULL,
    canal TEXT NOT NULL,
    contato TEXT NOT NULL,
    numero TEXT NOT NULL DEFAULT '',
    previa TEXT NOT NULL DEFAULT '',
    candidatura_id INTEGER REFERENCES candidaturas(id) ON DELETE SET NULL,
    pontos INTEGER NOT NULL DEFAULT 0,
    motivo TEXT NOT NULL DEFAULT '',
    decisao TEXT NOT NULL DEFAULT '',
    decidido_em TEXT NOT NULL DEFAULT '',
    UNIQUE (canal, contato)
);
-- Mensagens em que o app não soube dizer quem escreveu: não viram resposta nem acionam o robô até você decidir
CREATE TABLE IF NOT EXISTS mensagens_incertas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    criado_em TEXT NOT NULL,
    candidatura_id INTEGER NOT NULL REFERENCES candidaturas(id) ON DELETE CASCADE,
    message_id TEXT NOT NULL UNIQUE,
    numero TEXT NOT NULL DEFAULT '',
    texto TEXT NOT NULL DEFAULT '',
    recebida_em TEXT NOT NULL DEFAULT '',
    remetente TEXT NOT NULL DEFAULT '',
    sinais TEXT NOT NULL DEFAULT '',
    decisao TEXT NOT NULL DEFAULT '',
    decidido_em TEXT NOT NULL DEFAULT ''
);
-- Mensagens com botões que o app mandou para o seu Telegram (resposta do robô, vaga duvidosa e o pedido de texto novo)
CREATE TABLE IF NOT EXISTS telegram_mensagens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    criado_em TEXT NOT NULL,
    tipo TEXT NOT NULL,
    ref_id INTEGER NOT NULL,
    mensagem_id INTEGER NOT NULL,
    situacao TEXT NOT NULL DEFAULT '',
    lembrar_em TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_telegram_mensagem ON telegram_mensagens(mensagem_id);
-- A sua rede (conexões do LinkedIn e quem você cadastrou), os pedidos de indicação e os apelidos de empresa. Ficam só no seu PC.
CREATE TABLE IF NOT EXISTS contatos_rede (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    criado_em TEXT NOT NULL,
    nome TEXT NOT NULL,
    empresa TEXT NOT NULL,
    empresa_chave TEXT NOT NULL,
    cargo TEXT NOT NULL DEFAULT '',
    origem TEXT NOT NULL DEFAULT '',
    conectado_em TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    observacao TEXT NOT NULL DEFAULT '',
    UNIQUE (nome, empresa_chave)
);
CREATE TABLE IF NOT EXISTS pedidos_indicacao (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    criado_em TEXT NOT NULL,
    contato_id INTEGER NOT NULL REFERENCES contatos_rede(id) ON DELETE CASCADE,
    empresa TEXT NOT NULL DEFAULT '',
    vaga TEXT NOT NULL DEFAULT '',
    tipo TEXT NOT NULL DEFAULT '',
    ref_id INTEGER,
    resultado TEXT NOT NULL DEFAULT 'pediu',
    resolvido_em TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS apelidos_empresa (
    apelido TEXT PRIMARY KEY,
    empresa TEXT NOT NULL
);
-- Mensagens de volta para quem manda as vagas (faltou o contato, resumo de domingo, boa notícia): rascunhos que você aprova
-- Experimentos A/B das mensagens: as duas versões e qual saiu em cada envio
CREATE TABLE IF NOT EXISTS experimentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    criado_em TEXT NOT NULL,
    variavel TEXT NOT NULL,
    categoria TEXT NOT NULL DEFAULT '',
    texto_a TEXT NOT NULL,
    texto_b TEXT NOT NULL,
    estado TEXT NOT NULL DEFAULT 'ativo',
    vencedor TEXT NOT NULL DEFAULT '',
    semente INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS experimento_envios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    experimento_id INTEGER NOT NULL REFERENCES experimentos(id) ON DELETE CASCADE,
    candidatura_id INTEGER REFERENCES candidaturas(id) ON DELETE SET NULL,
    versao TEXT NOT NULL,
    enviado_em TEXT NOT NULL
);

-- Perguntas dos formulários de inscrição e as respostas que você aprovou (modo inscrição)
CREATE TABLE IF NOT EXISTS perguntas_formulario (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    criado_em TEXT NOT NULL,
    pergunta_normalizada TEXT NOT NULL,
    pergunta TEXT NOT NULL,
    resposta TEXT NOT NULL,
    categoria TEXT NOT NULL DEFAULT '',
    usos INTEGER NOT NULL DEFAULT 0
);

-- Os seus projetos, para mostrar os que combinam com cada vaga
CREATE TABLE IF NOT EXISTS projetos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    criado_em TEXT NOT NULL,
    nome TEXT NOT NULL,
    tecnologias TEXT NOT NULL DEFAULT '',
    descricao TEXT NOT NULL DEFAULT '',
    link TEXT NOT NULL DEFAULT '',
    evidencias TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS mensagens_retorno (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    criado_em TEXT NOT NULL,
    tipo TEXT NOT NULL,
    chave TEXT NOT NULL UNIQUE,
    texto TEXT NOT NULL,
    situacao TEXT NOT NULL DEFAULT '',
    resolvida_em TEXT NOT NULL DEFAULT ''
);
"""

# Versão da estrutura do banco (PRAGMA user_version). Colunas novas entram por migração, sem perder o histórico.
VERSAO_ESQUEMA = 20  # 2: tipo de vaga, inscrição por link ou presencial, preparação; 3: agenda e proteção do WhatsApp;
#                     4: tentativas de envio; 5: prioridade, confiança da IA, vaga duvidosa e motivo da recusa;
#                     6: prazo, urgência e condições da vaga, nome do contato no WhatsApp e próximas ações;
#                     7: imagem do anúncio e registro do que foi enviado; 8: posts do LinkedIn, etapas, diário e propostas;
#                     9: como a vaga foi lida, currículo escolhido e documentos; 10: robô de respostas;
#                     11: anotações do diário da busca; 12: contatos das candidaturas, possíveis recrutadores e mensagens sem autor certo;
#                     13: mensagens com botões no Telegram; 14: retorno prometido pelo recrutador e mensagens de volta para quem manda as vagas;
#                     15: a sua rede de contatos, pedidos de indicação e apelidos de empresa; 16: contato suspenso a pedido do recrutador;
#                     17: comprovante da inscrição e origem do contato da vaga; 18: temperatura da resposta, notas da entrevista e projetos;
#                     19: perguntas dos formulários de inscrição (modo inscrição); 20: experimentos A/B das mensagens
COLUNAS_NOVAS = {
    "candidaturas": {"categoria": "TEXT NOT NULL DEFAULT ''", "preparacao": "TEXT NOT NULL DEFAULT ''",
                     "motivo_recusa": "TEXT NOT NULL DEFAULT ''", "contato_whatsapp": "TEXT NOT NULL DEFAULT ''",
                     "retorno_prometido": "TEXT NOT NULL DEFAULT ''", "contato_suspenso": "TEXT NOT NULL DEFAULT ''",
                     "comprovante": "TEXT NOT NULL DEFAULT ''", "temperatura": "INTEGER"},
    "diario_entrevistas": {"nota_comunicacao": "INTEGER", "nota_tecnico": "INTEGER", "nota_fit": "INTEGER", "nota_interesse": "INTEGER"},
    "vagas_recebidas": {"categoria": "TEXT NOT NULL DEFAULT ''", "link": "TEXT NOT NULL DEFAULT ''",
                        "endereco": "TEXT NOT NULL DEFAULT ''", "horario": "TEXT NOT NULL DEFAULT ''",
                        "enviar_depois_de": "TEXT NOT NULL DEFAULT ''", "tentativas_envio": "INTEGER NOT NULL DEFAULT 0",
                        "prioridade": "INTEGER", "fatores_prioridade": "TEXT NOT NULL DEFAULT ''",
                        "confianca": "TEXT NOT NULL DEFAULT ''", "duvida": "TEXT NOT NULL DEFAULT ''",
                        "prazo": "TEXT NOT NULL DEFAULT ''", "prazo_texto": "TEXT NOT NULL DEFAULT ''",
                        "urgente": "INTEGER NOT NULL DEFAULT 0", "condicoes": "TEXT NOT NULL DEFAULT ''",
                        "anuncio_imagem": "TEXT NOT NULL DEFAULT ''", "leitura": "TEXT NOT NULL DEFAULT ''", "curriculo_escolhido": "TEXT NOT NULL DEFAULT ''",
                        "contato_origem": "TEXT NOT NULL DEFAULT ''"},
}
BUSCA_CANDIDATURA, BUSCA_VAGA = "Candidatura", "Vaga"
PREFIXO_LINK = "link:"  # Inscrição feita pelo link do anúncio: destinatario = "link:https://..."
PREFIXO_PRESENCIAL = "presencial:"  # Currículo entregue pessoalmente
ENTREVISTA_A_CONFIRMAR, ENTREVISTA_AGENDADA = "A confirmar", "Agendada"
ENTREVISTA_REALIZADA, ENTREVISTA_CANCELADA = "Realizada", "Cancelada"

CAMPOS_EDITAVEIS = {"contato_whatsapp", "empresa", "vaga", "notas", "compatibilidade", "followup_desativado", "texto_vaga", "resposta_resumo",
                    "categoria", "preparacao", "motivo_recusa", "contato_suspenso", "comprovante", "temperatura"}

_caminho_db = DB_FILE
_lock_escrita = threading.RLock()  # Várias threads (GUI, caixa de entrada, follow-up) gravam no banco


def agora():
    return datetime.now().strftime(FORMATO_DATA_LOG)

def inicializar(caminho=DB_FILE):
    """Cria/abre o banco de dados (chamado uma vez ao iniciar o app ou nos testes)."""
    global _caminho_db
    _caminho_db = caminho
    with _conexao(escrita=True) as con:
        con.executescript(SCHEMA)
    with _conexao() as con:
        con.execute("PRAGMA journal_mode=WAL")  # Leituras não bloqueiam as gravações
    _migrar()

def _migrar():
    """Leva um banco de uma versão anterior à atual. Antes, guarda uma cópia (candidaturas.db.antes-vN.bak)."""
    with _conexao() as con:
        versao = con.execute("PRAGMA user_version").fetchone()[0]
        tem_dados = con.execute("SELECT EXISTS(SELECT 1 FROM candidaturas) OR EXISTS(SELECT 1 FROM vagas_recebidas)").fetchone()[0]
    if versao >= VERSAO_ESQUEMA:
        return
    if tem_dados:
        copia = f"{_caminho_db}.antes-v{VERSAO_ESQUEMA}.bak"
        with closing(sqlite3.connect(_caminho_db)) as origem, closing(sqlite3.connect(copia)) as destino:
            origem.backup(destino)  # Cópia consistente mesmo em modo WAL
        print_log(f"Banco de dados atualizado para a versão {VERSAO_ESQUEMA} (cópia de segurança: {os.path.basename(copia)}).")
    with _conexao(escrita=True) as con:
        for tabela, colunas in COLUNAS_NOVAS.items():
            existentes = {linha["name"] for linha in con.execute(f"PRAGMA table_info({tabela})")}
            for coluna, definicao in colunas.items():
                if coluna not in existentes:
                    con.execute(f"ALTER TABLE {tabela} ADD COLUMN {coluna} {definicao}")
        if versao < 8:  # A 3.3.0 marcava como lida a conversa aberta antes de as mensagens carregarem: agora ela é lida de verdade
            con.execute("DELETE FROM mensagens_whatsapp WHERE message_id LIKE 'previa:%' AND processada_em >= '2026-10-31 18:57:00'")
        if versao < 10:
            _desfazer_respostas_que_eram_suas(con)
        con.execute(f"PRAGMA user_version = {VERSAO_ESQUEMA}")

MINUTOS_DA_RESPOSTA_FALSA = 10
_RESUMO_DO_PROPRIO_CANDIDATO = re.compile(r"pelo WhatsApp — (?:O|A) candidat[oa] ")

def _desfazer_respostas_que_eram_suas(con):
    """Em 03/11/2026 o WhatsApp Web mostrou a legenda do currículo sem nenhum sinal de 'enviada por mim', e o app leu o seu próprio
    texto como resposta do recrutador em 9 conversas (a IA resumiu como 'O candidato enviou seu currículo...'). Essas candidaturas
    voltam para Enviado, desde que a resposta falsa tenha chegado até 10 minutos depois do envio e seja a única da candidatura."""
    linhas = con.execute("""SELECT e.id, e.candidatura_id, e.data, e.descricao, c.criado_em FROM eventos e JOIN candidaturas c ON c.id = e.candidatura_id
                            WHERE e.tipo = 'resposta' AND c.destinatario LIKE ? AND c.status = ?""", (PREFIXO_WHATSAPP + "%", RESPONDEU)).fetchall()
    respostas = {}
    for linha in con.execute("SELECT candidatura_id, COUNT(*) FROM eventos WHERE tipo = 'resposta' GROUP BY candidatura_id"):
        respostas[linha[0]] = linha[1]
    desfeitas = 0
    for linha in linhas:
        envio, chegada = converter_data(linha["criado_em"]), converter_data(linha["data"])
        if (not _RESUMO_DO_PROPRIO_CANDIDATO.search(linha["descricao"]) or not envio or not chegada or respostas.get(linha["candidatura_id"]) != 1
                or not timedelta(0) <= chegada - envio <= timedelta(minutes=MINUTOS_DA_RESPOSTA_FALSA)):
            continue
        con.execute("UPDATE eventos SET tipo = 'resposta_desfeita', descricao = ? WHERE id = ?",
                    ("Não era resposta: era a sua própria mensagem com o currículo (desfeito na versão 4.5.0). " + linha["descricao"], linha["id"]))
        con.execute("UPDATE candidaturas SET status = ?, resposta_em = NULL, resposta_resumo = '', atualizado_em = ? WHERE id = ?",
                    (ENVIADO, agora(), linha["candidatura_id"]))
        _evento(con, linha["candidatura_id"], "status", f"{RESPONDEU} → {ENVIADO} (automático): a 'resposta' era a sua própria mensagem com o currículo")
        desfeitas += 1
    if desfeitas:
        print_log(f"{desfeitas} candidatura(s) voltaram para '{ENVIADO}': a 'resposta' registrada era a sua própria mensagem com o currículo.")

@contextmanager
def _conexao(escrita=False):
    """Abre uma conexão por operação (sqlite3 não permite compartilhar conexões entre threads)."""
    if escrita:
        _lock_escrita.acquire()
    con = sqlite3.connect(_caminho_db, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()
        if escrita:
            _lock_escrita.release()

def _como_dict(linha):
    return dict(linha) if linha is not None else None

def _evento(con, candidatura_id, tipo, descricao="", message_id=None, data=None):
    con.execute("INSERT INTO eventos (candidatura_id, data, tipo, descricao, message_id) VALUES (?, ?, ?, ?, ?)",
                (candidatura_id, data or agora(), tipo, descricao, message_id or None))


# --- Criação e consulta ---
def registrar_candidatura(destinatario, assunto="", modelo="", perfil="", remetente="", message_id="", empresa="",
                          vaga="", origem="", compatibilidade=None, texto_vaga="", data=None, followup_desativado=False,
                          categoria=""):
    """Registra um currículo enviado e retorna o id da candidatura."""
    data = data or agora()
    destinatario = (destinatario or "").strip().lower()
    with _conexao(escrita=True) as con:
        cursor = con.execute(
            """INSERT INTO candidaturas (criado_em, atualizado_em, destinatario, remetente, perfil, empresa, vaga, assunto,
                   modelo, origem, status, message_id, compatibilidade, texto_vaga, followup_desativado, ultimo_contato_em,
                   categoria)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (data, data, destinatario, (remetente or "").lower(), perfil, linha_unica(empresa) or empresa_pelo_email(destinatario),
             linha_unica(vaga), linha_unica(assunto), modelo, origem, ENVIADO, message_id or "", compatibilidade,
             (texto_vaga or "")[:8000], int(bool(followup_desativado)), data, categoria or ""))
        candidatura_id = cursor.lastrowid
        _evento(con, candidatura_id, "envio", f"Currículo enviado (modelo: {modelo or 'N/A'})", message_id, data)
    return candidatura_id

def obter(candidatura_id):
    with _conexao() as con:
        return _como_dict(con.execute("SELECT * FROM candidaturas WHERE id = ?", (candidatura_id,)).fetchone())

def listar(status=None, busca=""):
    """Lista candidaturas (mais recentes primeiro), opcionalmente filtrando por status e texto."""
    condicoes, parametros = [], []
    if status:
        condicoes.append("status = ?")
        parametros.append(status)
    if busca:
        condicoes.append("(destinatario LIKE ? OR empresa LIKE ? OR vaga LIKE ? OR assunto LIKE ? OR notas LIKE ?)")
        parametros += [f"%{busca.strip()}%"] * 5
    sql = "SELECT * FROM candidaturas" + (" WHERE " + " AND ".join(condicoes) if condicoes else "") + " ORDER BY criado_em DESC, id DESC"
    with _conexao() as con:
        return [dict(l) for l in con.execute(sql, parametros).fetchall()]

def abertas(desde=None):
    """Candidaturas que ainda podem receber resposta, enviadas a partir de 'desde' (datetime)."""
    sql = f"SELECT * FROM candidaturas WHERE status IN ({','.join('?' * len(STATUS_ABERTOS))})"
    parametros = list(STATUS_ABERTOS)
    if desde:
        sql += " AND criado_em >= ?"
        parametros.append(desde.strftime(FORMATO_DATA_LOG))
    with _conexao() as con:
        return [dict(l) for l in con.execute(sql + " ORDER BY criado_em DESC", parametros).fetchall()]

def candidaturas_whatsapp(desde=None):
    """Candidaturas enviadas pelo WhatsApp que ainda podem receber resposta (para reconhecer a conversa do recrutador)."""
    return [c for c in abertas(desde) if c["destinatario"].startswith(PREFIXO_WHATSAPP)]

def candidaturas_do_destino(destino):
    """Todas as candidaturas para um e-mail ou número, da mais recente para a mais antiga."""
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM candidaturas WHERE destinatario = ? ORDER BY criado_em DESC, id DESC",
                                             ((destino or "").strip().lower(),))]

def com_resposta_desde(desde):
    """Candidaturas em que o recrutador respondeu desde `desde` (texto do banco) e a conversa continua, com a data da última resposta."""
    with _conexao() as con:
        return [dict(l) for l in con.execute(
            "SELECT c.*, MAX(e.data) AS ultima_resposta FROM candidaturas c JOIN eventos e ON e.candidatura_id = c.id WHERE e.tipo = 'resposta' "
            "AND c.status IN (?, ?, ?) GROUP BY c.id HAVING ultima_resposta >= ? ORDER BY ultima_resposta DESC", (RESPONDEU, ENTREVISTA, OFERTA, desde))]

def ultima_para_destinatario(email):
    with _conexao() as con:
        return _como_dict(con.execute("SELECT * FROM candidaturas WHERE destinatario = ? ORDER BY criado_em DESC, id DESC LIMIT 1",
                                      ((email or "").strip().lower(),)).fetchone())

def descrever_destinatario(destinatario):
    """Como mostrar o destino na tela: o e-mail, 'WhatsApp (61) 90000-4333', 'Link (gupy.io)' ou 'Presencial'."""
    destinatario = destinatario or ""
    if destinatario.startswith(PREFIXO_WHATSAPP):
        return "WhatsApp " + formatar_telefone(destinatario[len(PREFIXO_WHATSAPP):])
    if destinatario.startswith(PREFIXO_LINK):
        return f"Link ({dominio_do_link(destinatario[len(PREFIXO_LINK):])})"
    if destinatario.startswith(PREFIXO_PRESENCIAL):
        return "Presencial"
    return destinatario

def canal_por_email(destinatario):
    """Só as candidaturas por e-mail têm follow-up e respostas pela caixa de entrada."""
    return not (destinatario or "").startswith((PREFIXO_WHATSAPP, PREFIXO_LINK, PREFIXO_PRESENCIAL))

def dominio_do_link(url):
    """'https://www.empresa.gupy.io/jobs/123' -> 'empresa.gupy.io'."""
    dominio = re.sub(r"^[a-z][a-z0-9+.-]*://", "", (url or "").strip(), flags=re.I).split("/")[0].split("?")[0]
    return dominio.lower().removeprefix("www.")

def eventos(candidatura_id):
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM eventos WHERE candidatura_id = ? ORDER BY data, id", (candidatura_id,)).fetchall()]

def message_ids_enviados(ids_candidaturas):
    """Message-IDs dos e-mails que enviamos (candidatura + follow-ups), em ordem: {id: [ids...]}."""
    resultado = {cid: [] for cid in ids_candidaturas}
    if not ids_candidaturas:
        return resultado
    with _conexao() as con:
        linhas = con.execute(f"""SELECT candidatura_id, message_id FROM eventos
                                 WHERE tipo IN ('envio', 'followup', 'robo') AND message_id IS NOT NULL AND message_id <> ''
                                   AND candidatura_id IN ({','.join('?' * len(ids_candidaturas))}) ORDER BY data, id""",
                             list(ids_candidaturas)).fetchall()
    for linha in linhas:
        resultado[linha["candidatura_id"]].append(linha["message_id"])
    return resultado

def message_id_processado(message_id):
    with _conexao() as con:
        return con.execute("SELECT 1 FROM eventos WHERE message_id = ?", (message_id,)).fetchone() is not None


# --- Alterações ---
def atualizar(candidatura_id, **campos):
    """Atualiza campos editáveis (empresa, vaga, notas...)."""
    campos = {k: v for k, v in campos.items() if k in CAMPOS_EDITAVEIS}
    if not campos:
        return
    atribuicoes = ", ".join(f"{k} = ?" for k in campos)
    with _conexao(escrita=True) as con:
        con.execute(f"UPDATE candidaturas SET {atribuicoes}, atualizado_em = ? WHERE id = ?",
                    [*campos.values(), agora(), candidatura_id])

def pode_atualizar_automaticamente(status_atual, novo_status):
    """Detecções automáticas nunca fazem o funil andar para trás nem sobrescrevem um status final."""
    if status_atual in STATUS_FINAIS:
        return False
    if novo_status in STATUS_FINAIS:
        return True
    return _ETAPA.get(novo_status, -1) > _ETAPA.get(status_atual, -1)

def alterar_status(candidatura_id, novo_status, automatico=False, descricao=""):
    """Muda o status e registra na linha do tempo. Retorna True se houve mudança."""
    if novo_status not in STATUS:
        raise ValueError(f"Status inválido: {novo_status}")
    with _conexao(escrita=True) as con:
        linha = con.execute("SELECT status FROM candidaturas WHERE id = ?", (candidatura_id,)).fetchone()
        if linha is None:
            return False
        atual = linha["status"]
        if atual == novo_status or (automatico and not pode_atualizar_automaticamente(atual, novo_status)):
            return False
        con.execute("UPDATE candidaturas SET status = ?, atualizado_em = ? WHERE id = ?", (novo_status, agora(), candidatura_id))
        origem = "automático" if automatico else "manual"
        _evento(con, candidatura_id, "status", f"{atual} → {novo_status} ({origem})" + (f": {descricao}" if descricao else ""))
    return True

def marcar_sem_retorno(candidatura_id, descricao):
    """'Enviado' parado há muito tempo vira 'Sem retorno' (automático). Só sai de 'Enviado'; a resposta que chegar depois a leva adiante."""
    with _conexao(escrita=True) as con:
        mudou = con.execute("UPDATE candidaturas SET status = ?, atualizado_em = ? WHERE id = ? AND status = ?",
                            (SEM_RETORNO, agora(), candidatura_id, ENVIADO)).rowcount
        if mudou:
            _evento(con, candidatura_id, "status", f"{ENVIADO} → {SEM_RETORNO} (automático): {descricao}")
    return bool(mudou)

def registrar_evento_unico(candidatura_id, tipo, descricao, message_id, data=None):
    """Registra um evento ligado a um e-mail. Retorna False se esse e-mail já foi processado."""
    with _conexao(escrita=True) as con:
        try:
            _evento(con, candidatura_id, tipo, descricao, message_id, data)
        except sqlite3.IntegrityError:
            return False
    return True

def registrar_resposta(candidatura_id, message_id, data, remetente, assunto, novo_status, resumo="",
                       detectada_em="na caixa de entrada", motivo_recusa=""):
    """Registra uma resposta do recrutador (uma única vez por mensagem) e avança o status."""
    descricao = f"Resposta de {remetente}: {assunto}" + (f" — {resumo}" if resumo else "")
    if not registrar_evento_unico(candidatura_id, "resposta", descricao, message_id, data):
        return False
    with _conexao(escrita=True) as con:
        con.execute("""UPDATE candidaturas SET resposta_em = COALESCE(resposta_em, ?), resposta_resumo = ?, atualizado_em = ?,
                       motivo_recusa = CASE WHEN ? != '' THEN ? ELSE motivo_recusa END WHERE id = ?""",
                    (data, linha_unica(resumo or assunto)[:300], agora(), motivo_recusa, motivo_recusa, candidatura_id))
    alterar_status(candidatura_id, novo_status, automatico=True, descricao=f"detectado {detectada_em}")
    return True

def registrar_followup(candidatura_id, message_id, data=None):
    data = data or agora()
    with _conexao(escrita=True) as con:
        con.execute("""UPDATE candidaturas SET followups_enviados = followups_enviados + 1, ultimo_contato_em = ?, atualizado_em = ?
                       WHERE id = ?""", (data, data, candidatura_id))
        _evento(con, candidatura_id, "followup", "Follow-up enviado", message_id, data)

def adicionar_nota_evento(candidatura_id, descricao):
    with _conexao(escrita=True) as con:
        _evento(con, candidatura_id, "nota", descricao)

def excluir(candidatura_id):
    with _conexao(escrita=True) as con:
        con.execute("DELETE FROM candidaturas WHERE id = ?", (candidatura_id,))


# --- Indicadores do funil ---
def calcular_funil(contagem_por_status):
    """Converte {status: quantidade} nos indicadores do funil (função pura, fácil de testar)."""
    contagem = {s: int(contagem_por_status.get(s, 0)) for s in STATUS}
    total = sum(contagem.values())
    entregues = total - contagem[NAO_ENTREGUE]
    responderam = contagem[RESPONDEU] + contagem[ENTREVISTA] + contagem[OFERTA] + contagem[RECUSADO]
    entrevistas = contagem[ENTREVISTA] + contagem[OFERTA]
    porcentagem = lambda parte, todo: round(100 * parte / todo, 1) if todo else 0.0
    return {
        "por_status": contagem, "total": total, "entregues": entregues, "responderam": responderam,
        "entrevistas": entrevistas, "ofertas": contagem[OFERTA], "recusas": contagem[RECUSADO],
        "nao_entregues": contagem[NAO_ENTREGUE], "aguardando": contagem[ENVIADO], "sem_retorno": contagem[SEM_RETORNO],
        "taxa_resposta": porcentagem(responderam, entregues), "taxa_entrevista": porcentagem(entrevistas, entregues),
    }

def resumo_funil():
    with _conexao() as con:
        contagem = {l["status"]: l["qtd"] for l in con.execute("SELECT status, COUNT(*) AS qtd FROM candidaturas GROUP BY status")}
    return calcular_funil(contagem)


# --- Metadados e cache ---
def meta_obter(chave, padrao=None):
    with _conexao() as con:
        linha = con.execute("SELECT valor FROM meta WHERE chave = ?", (chave,)).fetchone()
    return linha["valor"] if linha else padrao

def meta_salvar(chave, valor):
    with _conexao(escrita=True) as con:
        con.execute("INSERT INTO meta (chave, valor) VALUES (?, ?) ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor", (chave, str(valor)))

def cache_curriculo_obter(caminho, mtime, tamanho):
    with _conexao() as con:
        linha = con.execute("SELECT texto FROM cache_curriculos WHERE caminho = ? AND mtime = ? AND tamanho = ?",
                            (caminho, mtime, tamanho)).fetchone()
    return linha["texto"] if linha else None

def cache_curriculo_salvar(caminho, mtime, tamanho, texto):
    with _conexao(escrita=True) as con:
        con.execute("""INSERT INTO cache_curriculos (caminho, mtime, tamanho, texto) VALUES (?, ?, ?, ?)
                       ON CONFLICT(caminho) DO UPDATE SET mtime = excluded.mtime, tamanho = excluded.tamanho, texto = excluded.texto""",
                    (caminho, mtime, tamanho, texto))


# --- Importação do histórico antigo ---
def importar_historico(registros_log):
    """Na primeira execução, cria candidaturas a partir do log de envios (uma por destinatário).
    As importadas não recebem follow-up automático (são antigas e não têm Message-ID)."""
    if meta_obter("historico_importado"):
        return 0
    ultimos = {}
    for registro in registros_log:
        if registro.get("status") == "Sucesso" and registro.get("destinatario"):
            ultimos[registro["destinatario"].strip().lower()] = registro  # O último envio prevalece
    for destinatario, registro in ultimos.items():
        assunto = registro.get("assunto", "")
        if len(assunto) > 150:  # Logs antigos tinham o corpo do e-mail no lugar do assunto
            assunto = assunto[:80] + "…"
        registrar_candidatura(destinatario, assunto=assunto, modelo=registro.get("modelo", ""), perfil=registro.get("perfil", ""),
                              origem="Importado do histórico", data=registro.get("data_hora") or agora(), followup_desativado=True)
    meta_salvar("historico_importado", agora())
    if ultimos:
        print_log(f"{len(ultimos)} candidaturas importadas do histórico de envios.")
    return len(ultimos)


# --- Vagas recebidas pelo WhatsApp ---
CAMPOS_VAGA_RECEBIDA = ("data_mensagem", "origem", "message_id", "cargo", "empresa", "local", "email", "whatsapp",
                        "assunto_pedido", "texto", "compatibilidade", "decisao", "motivo", "candidatura_id",
                        "categoria", "link", "endereco", "horario", "enviar_depois_de", "prioridade", "fatores_prioridade",
                        "confianca", "duvida", "prazo", "prazo_texto", "urgente", "condicoes", "anuncio_imagem", "leitura", "curriculo_escolhido",
                        "contato_origem")

def mensagem_whatsapp_processada(message_id):
    with _conexao() as con:
        return con.execute("SELECT 1 FROM mensagens_whatsapp WHERE message_id = ?", (message_id,)).fetchone() is not None

def marcar_mensagem_whatsapp(message_id):
    """Marca a mensagem como processada. Retorna False se ela já estava marcada."""
    with _conexao(escrita=True) as con:
        try:
            con.execute("INSERT INTO mensagens_whatsapp (message_id, processada_em) VALUES (?, ?)", (message_id, agora()))
        except sqlite3.IntegrityError:
            return False
    return True

def _data_texto(valor):
    """datetime -> texto do banco ('2026-10-30 07:00:00'); texto ou vazio ficam como estão."""
    return valor.strftime(FORMATO_DATA_LOG) if isinstance(valor, datetime) else (valor or "")

def registrar_vaga_recebida(**campos):
    dados = {k: campos.get(k) for k in CAMPOS_VAGA_RECEBIDA}
    dados["decisao"] = dados["decisao"] or "Recebida"
    dados["enviar_depois_de"] = _data_texto(dados["enviar_depois_de"])
    dados["urgente"] = int(bool(dados["urgente"]))
    for campo in ("condicoes", "leitura", "curriculo_escolhido"):
        dados[campo] = dados[campo] or ""
    for chave in ("origem", "message_id", "cargo", "empresa", "local", "email", "whatsapp", "assunto_pedido", "texto", "motivo",
                  "categoria", "link", "endereco", "horario", "fatores_prioridade", "confianca", "duvida", "prazo", "prazo_texto", "anuncio_imagem",
                  "contato_origem"):
        dados[chave] = linha_unica(dados[chave]) if chave not in ("texto",) else (dados[chave] or "")[:8000]
    colunas = ", ".join(("recebida_em",) + CAMPOS_VAGA_RECEBIDA)
    with _conexao(escrita=True) as con:
        cursor = con.execute(f"INSERT INTO vagas_recebidas ({colunas}) VALUES ({', '.join('?' * (len(CAMPOS_VAGA_RECEBIDA) + 1))})",
                             [agora()] + [dados[k] for k in CAMPOS_VAGA_RECEBIDA])
        return cursor.lastrowid

def atualizar_vaga_recebida(vaga_id, **campos):
    campos = {k: (_data_texto(v) if k == "enviar_depois_de" else v) for k, v in campos.items() if k in CAMPOS_VAGA_RECEBIDA}
    if not campos:
        return
    with _conexao(escrita=True) as con:
        con.execute(f"UPDATE vagas_recebidas SET {', '.join(f'{k} = ?' for k in campos)} WHERE id = ?", [*campos.values(), vaga_id])

def vaga_recebida_com_link(link):
    with _conexao() as con:
        return con.execute("SELECT 1 FROM vagas_recebidas WHERE link = ? LIMIT 1", (link,)).fetchone() is not None

def vagas_recentes(dias=30, limite=300):
    """Vagas recebidas nos últimos dias, da mais nova para a mais antiga (para achar anúncios parecidos)."""
    desde = (datetime.now() - timedelta(days=dias)).strftime(FORMATO_DATA_LOG)
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM vagas_recebidas WHERE recebida_em >= ? ORDER BY recebida_em DESC, id DESC LIMIT ?",
                                             (desde, limite))]

def somar_tentativa_de_envio(vaga_id):
    with _conexao(escrita=True) as con:
        con.execute("UPDATE vagas_recebidas SET tentativas_envio = tentativas_envio + 1 WHERE id = ?", (vaga_id,))

def obter_vaga_recebida(vaga_id):
    with _conexao() as con:
        return _como_dict(con.execute("SELECT * FROM vagas_recebidas WHERE id = ?", (vaga_id,)).fetchone())

def listar_vagas_recebidas(limite=300):
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM vagas_recebidas ORDER BY recebida_em DESC, id DESC LIMIT ?", (limite,))]

def envios_automaticos_hoje():
    """Quantos currículos o modo automático do WhatsApp já enviou hoje (para respeitar o limite diário)."""
    hoje = datetime.now().strftime("%Y-%m-%d")
    with _conexao() as con:
        return con.execute("SELECT COUNT(*) FROM vagas_recebidas WHERE decisao = 'Enviada' AND recebida_em >= ?", (hoje,)).fetchone()[0]

def whatsapp_enviados_desde(inicio):
    """Datas das mensagens mandadas pelo WhatsApp (currículos e follow-ups) a partir de `inicio` (datetime), da mais
    antiga à mais nova."""
    desde = inicio.strftime(FORMATO_DATA_LOG)
    with _conexao() as con:
        return sorted([l[0] for l in con.execute("SELECT criado_em FROM candidaturas WHERE destinatario LIKE ? AND criado_em >= ?",
                                                 (PREFIXO_WHATSAPP + "%", desde))] +
                      [l[0] for l in con.execute("SELECT e.data FROM eventos e JOIN candidaturas c ON c.id = e.candidatura_id "
                                                 "WHERE e.tipo = 'followup' AND c.destinatario LIKE ? AND e.data >= ?",
                                                 (PREFIXO_WHATSAPP + "%", desde))])

def whatsapp_em_andamento():
    """Vagas na fila do WhatsApp Web agora (o envio ainda não terminou)."""
    with _conexao() as con:
        return con.execute("SELECT COUNT(*) FROM vagas_recebidas WHERE decisao = ?", (ENVIANDO_WHATSAPP,)).fetchone()[0]

def envios_whatsapp_hoje():
    """Currículos enviados hoje pelo WhatsApp, contando os que ainda estão na fila (limite diário próprio)."""
    hoje = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    return len(whatsapp_enviados_desde(hoje)) + whatsapp_em_andamento()

def vagas_agendadas(ate=None):
    """Vagas agendadas (só as que já podem sair, se `ate` for informado): as de maior prioridade primeiro, depois as mais antigas."""
    sql, parametros = "SELECT * FROM vagas_recebidas WHERE decisao = ?", [AGENDADA_WHATSAPP]
    if ate:
        sql += " AND enviar_depois_de <= ?"
        parametros.append(ate.strftime(FORMATO_DATA_LOG))
    with _conexao() as con:
        return [dict(l) for l in con.execute(sql + " ORDER BY prioridade DESC, recebida_em, id", parametros)]

def vagas_com_decisao(decisao):
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM vagas_recebidas WHERE decisao = ? ORDER BY recebida_em, id",
                                             (decisao,))]


# --- Registro do que foi enviado ---
def registrar_envio(candidatura_id, canal, destino, assunto="", mensagem="", curriculo="", curriculo_sha256="", anuncio="", anuncio_imagem="", anuncio_link=""):
    with _conexao(escrita=True) as con:
        con.execute("INSERT INTO registro_envios (candidatura_id, enviado_em, canal, destino, assunto, mensagem, curriculo, curriculo_sha256, anuncio, "
                    "anuncio_imagem, anuncio_link) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (candidatura_id, agora(), canal, destino or "", assunto or "", mensagem or "", curriculo or "", curriculo_sha256 or "", anuncio or "",
                     anuncio_imagem or "", anuncio_link or ""))

def envios_da_candidatura(candidatura_id):
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM registro_envios WHERE candidatura_id = ? ORDER BY id", (candidatura_id,))]


# --- Próximas ações ---
# --- Processo seletivo ---
def _salvar(tabela, registro_id, campos, criado_em=False):
    """Grava uma linha nova ou atualiza a que existe. Retorna o id."""
    with _conexao(escrita=True) as con:
        if registro_id:
            con.execute(f"UPDATE {tabela} SET {', '.join(f'{c} = ?' for c in campos)} WHERE id = ?", (*campos.values(), registro_id))
            return registro_id
        campos = {"criado_em": agora(), **campos} if criado_em else campos
        return con.execute(f"INSERT INTO {tabela} ({', '.join(campos)}) VALUES ({', '.join('?' * len(campos))})", tuple(campos.values())).lastrowid

def etapa_salvar(etapa_id, **campos):
    return _salvar("etapas_processo", etapa_id, campos)

def etapa_obter(etapa_id):
    with _conexao() as con:
        return _como_dict(con.execute("SELECT * FROM etapas_processo WHERE id = ?", (etapa_id,)).fetchone())

def etapa_excluir(etapa_id):
    with _conexao(escrita=True) as con:
        con.execute("DELETE FROM etapas_processo WHERE id = ?", (etapa_id,))

def etapas_da_candidatura(candidatura_id):
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM etapas_processo WHERE candidatura_id = ? ORDER BY ordem, id", (candidatura_id,))]

def etapas_com_data(ate):
    """Etapas marcadas até o dia informado, com o nome da vaga."""
    with _conexao() as con:
        return [dict(l) for l in con.execute("""SELECT e.*, c.vaga, c.empresa FROM etapas_processo e JOIN candidaturas c ON c.id = e.candidatura_id
                                                WHERE e.data_prevista != '' AND e.data_prevista <= ? ORDER BY e.data_prevista""", (ate,))]

def diario_salvar(diario_id, **campos):
    return _salvar("diario_entrevistas", diario_id, campos, criado_em=True)

def diario_obter(diario_id):
    with _conexao() as con:
        return _como_dict(con.execute("SELECT * FROM diario_entrevistas WHERE id = ?", (diario_id,)).fetchone())

def diarios_da_candidatura(candidatura_id):
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM diario_entrevistas WHERE candidatura_id = ? ORDER BY id DESC", (candidatura_id,))]

def diarios_recentes(limite=200):
    with _conexao() as con:
        return [dict(l) for l in con.execute("""SELECT d.*, c.vaga, c.empresa, c.status FROM diario_entrevistas d JOIN candidaturas c ON c.id = d.candidatura_id
                                                ORDER BY d.id DESC LIMIT ?""", (limite,))]

def proposta_salvar(proposta_id, **campos):
    return _salvar("propostas", proposta_id, campos, criado_em=True)

def propostas_listar():
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM propostas ORDER BY id DESC")]

def proposta_excluir(proposta_id):
    with _conexao(escrita=True) as con:
        con.execute("DELETE FROM propostas WHERE id = ?", (proposta_id,))


def documento_salvar(documento_id, **campos):
    return _salvar("documentos", documento_id, campos, criado_em=True)

def documento_obter(documento_id):
    with _conexao() as con:
        return _como_dict(con.execute("SELECT * FROM documentos WHERE id = ?", (documento_id,)).fetchone())

# --- Contatos das candidaturas, possíveis recrutadores e mensagens sem autor certo ---
def contato_salvar(candidatura_id, tipo, valor, origem=""):
    """Guarda mais um contato da candidatura ('whatsapp' com DDD + número, ou 'email'). Retorna True se ele é novo."""
    with _conexao(escrita=True) as con:
        cursor = con.execute("INSERT OR IGNORE INTO contatos_candidatura (candidatura_id, tipo, valor, origem, criado_em) VALUES (?, ?, ?, ?, ?)",
                             (candidatura_id, tipo, (valor or "").strip().lower(), origem, agora()))
        return cursor.rowcount > 0

def contatos_guardados():
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM contatos_candidatura ORDER BY id")]

def contatos_da_candidatura(candidatura_id):
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM contatos_candidatura WHERE candidatura_id = ? ORDER BY id", (candidatura_id,))]

def possivel_recrutador_salvar(**campos):
    try:
        return _salvar("possiveis_recrutadores", None, campos, criado_em=True)
    except sqlite3.IntegrityError:  # Essa conversa já foi sugerida
        return None

def possivel_recrutador_obter(registro_id):
    with _conexao() as con:
        return _como_dict(con.execute("SELECT * FROM possiveis_recrutadores WHERE id = ?", (registro_id,)).fetchone())

def possivel_recrutador_do_contato(canal, contato):
    with _conexao() as con:
        return _como_dict(con.execute("SELECT * FROM possiveis_recrutadores WHERE canal = ? AND contato = ?", (canal, contato)).fetchone())

def possiveis_recrutadores_pendentes():
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM possiveis_recrutadores WHERE decisao = '' ORDER BY id DESC")]

def possivel_recrutador_decidir(registro_id, decisao, candidatura_id=None):
    with _conexao(escrita=True) as con:
        con.execute("UPDATE possiveis_recrutadores SET decisao = ?, candidatura_id = COALESCE(?, candidatura_id), decidido_em = ? WHERE id = ?",
                    (decisao, candidatura_id, agora(), registro_id))

def mensagem_incerta_salvar(candidatura_id, message_id, numero, texto, recebida_em, remetente, sinais):
    """Guarda a mensagem sem autor certo. Retorna o id, ou None se ela já estava guardada."""
    with _conexao(escrita=True) as con:
        cursor = con.execute("INSERT OR IGNORE INTO mensagens_incertas (criado_em, candidatura_id, message_id, numero, texto, recebida_em, remetente, sinais) "
                             "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (agora(), candidatura_id, message_id, numero or "", texto or "", recebida_em or "", remetente or "", sinais or ""))
        return cursor.lastrowid if cursor.rowcount else None

def mensagem_incerta_obter(registro_id):
    with _conexao() as con:
        return _como_dict(con.execute("SELECT m.*, c.vaga, c.empresa, c.destinatario FROM mensagens_incertas m JOIN candidaturas c ON c.id = m.candidatura_id "
                                      "WHERE m.id = ?", (registro_id,)).fetchone())

def mensagens_incertas_pendentes():
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT m.*, c.vaga, c.empresa, c.destinatario FROM mensagens_incertas m JOIN candidaturas c ON c.id = m.candidatura_id "
                                             "WHERE m.decisao = '' ORDER BY m.id DESC")]

def mensagem_incerta_decidir(registro_id, decisao):
    with _conexao(escrita=True) as con:
        con.execute("UPDATE mensagens_incertas SET decisao = ?, decidido_em = ? WHERE id = ?", (decisao, agora(), registro_id))

def contatos_urgentes_desde(desde):
    """Áudios e ligações perdidas de recrutadores (eventos 'contato_urgente') a partir de `desde` (datetime)."""
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT e.*, c.vaga, c.empresa, c.destinatario FROM eventos e JOIN candidaturas c ON c.id = e.candidatura_id "
                                             "WHERE e.tipo = 'contato_urgente' AND e.data >= ? ORDER BY e.data DESC", (_data_texto(desde),))]

# --- Retorno prometido pelo recrutador ---
def promessa_salvar(candidatura_id, prazo):
    """prazo: 'AAAA-MM-DD' ou '' (a nova resposta do recrutador cumpriu a promessa anterior)."""
    with _conexao(escrita=True) as con:
        con.execute("UPDATE candidaturas SET retorno_prometido = ? WHERE id = ?", (prazo or "", candidatura_id))

def promessas_em_aberto():
    """Candidaturas ainda abertas em que o recrutador prometeu retorno e não voltou a escrever."""
    with _conexao() as con:
        return [dict(l) for l in con.execute(f"SELECT * FROM candidaturas WHERE retorno_prometido != '' AND status IN ({', '.join('?' * len(STATUS_ABERTOS))}) "
                                             "ORDER BY retorno_prometido", tuple(STATUS_ABERTOS))]

# --- A sua rede ---
def rede_salvar(nome, empresa, empresa_chave, cargo="", origem="", conectado_em="", url="", observacao=""):
    with _conexao(escrita=True) as con:
        cursor = con.execute("INSERT OR IGNORE INTO contatos_rede (criado_em, nome, empresa, empresa_chave, cargo, origem, conectado_em, url, observacao) "
                             "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (agora(), nome, empresa, empresa_chave, cargo or "", origem or "", conectado_em or "", url or "", observacao or ""))
        return cursor.lastrowid if cursor.rowcount else None

def rede_listar():
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM contatos_rede ORDER BY empresa_chave, nome")]

def rede_obter(contato_id):
    with _conexao() as con:
        return _como_dict(con.execute("SELECT * FROM contatos_rede WHERE id = ?", (contato_id,)).fetchone())

def rede_total():
    with _conexao() as con:
        return con.execute("SELECT COUNT(*) FROM contatos_rede").fetchone()[0]

def rede_excluir(contato_id):
    with _conexao(escrita=True) as con:
        con.execute("DELETE FROM contatos_rede WHERE id = ?", (contato_id,))

def rede_pedido_salvar(contato_id, empresa, vaga, tipo="", ref_id=None):
    with _conexao(escrita=True) as con:
        return con.execute("INSERT INTO pedidos_indicacao (criado_em, contato_id, empresa, vaga, tipo, ref_id) VALUES (?, ?, ?, ?, ?, ?)",
                           (agora(), contato_id, empresa or "", vaga or "", tipo or "", ref_id)).lastrowid

def rede_pedido_resultado(pedido_id, resultado):
    with _conexao(escrita=True) as con:
        con.execute("UPDATE pedidos_indicacao SET resultado = ?, resolvido_em = ? WHERE id = ?", (resultado, agora(), pedido_id))

def rede_ultimo_pedido(contato_id):
    with _conexao() as con:
        return _como_dict(con.execute("SELECT * FROM pedidos_indicacao WHERE contato_id = ? ORDER BY id DESC LIMIT 1", (contato_id,)).fetchone())

def rede_pedidos(limite=100):
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT p.*, r.nome FROM pedidos_indicacao p JOIN contatos_rede r ON r.id = p.contato_id ORDER BY p.id DESC LIMIT ?", (limite,))]

def rede_apelidos():
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM apelidos_empresa ORDER BY apelido")]

def rede_apelido_salvar(apelido, empresa):
    with _conexao(escrita=True) as con:
        con.execute("INSERT INTO apelidos_empresa (apelido, empresa) VALUES (?, ?) ON CONFLICT(apelido) DO UPDATE SET empresa = excluded.empresa", (apelido, empresa))

# --- Mensagens de volta para quem manda as vagas ---
def retorno_salvar(tipo, chave, texto):
    """Guarda o rascunho. Retorna o id, ou None se a mesma mensagem (mesma chave) já existe."""
    with _conexao(escrita=True) as con:
        cursor = con.execute("INSERT OR IGNORE INTO mensagens_retorno (criado_em, tipo, chave, texto) VALUES (?, ?, ?, ?)", (agora(), tipo, chave, texto))
        return cursor.lastrowid if cursor.rowcount else None

def retorno_obter(registro_id):
    with _conexao() as con:
        return _como_dict(con.execute("SELECT * FROM mensagens_retorno WHERE id = ?", (registro_id,)).fetchone())

def retorno_atualizar(registro_id, **campos):
    return _salvar("mensagens_retorno", registro_id, campos)

def retornos_pendentes():
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM mensagens_retorno WHERE situacao = '' ORDER BY id")]

def retornos_hoje(tipo, momento=None):
    inicio = (momento or datetime.now()).strftime("%Y-%m-%d 00:00:00")
    with _conexao() as con:
        return con.execute("SELECT COUNT(*) FROM mensagens_retorno WHERE tipo = ? AND criado_em >= ?", (tipo, inicio)).fetchone()[0]

def vagas_recebidas_desde(desde):
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM vagas_recebidas WHERE recebida_em >= ? ORDER BY id", (desde,))]

def tem_candidatura():
    """True se algum currículo já saiu, por qualquer canal: a partir daí, os primeiros passos somem de O que fazer hoje."""
    with _conexao() as con:
        return bool(con.execute("SELECT EXISTS(SELECT 1 FROM candidaturas)").fetchone()[0])

def candidaturas_desde(desde):
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM candidaturas WHERE criado_em >= ? ORDER BY id", (desde,))]

# --- Telegram (botões no celular) ---
def telegram_salvar(tipo, ref_id, mensagem_id):
    with _conexao(escrita=True) as con:
        return con.execute("INSERT INTO telegram_mensagens (criado_em, tipo, ref_id, mensagem_id) VALUES (?, ?, ?, ?)",
                           (agora(), tipo, ref_id, mensagem_id)).lastrowid

def telegram_atualizar(registro_id, **campos):
    return _salvar("telegram_mensagens", registro_id, campos)

def telegram_da_mensagem(mensagem_id):
    with _conexao() as con:
        return _como_dict(con.execute("SELECT * FROM telegram_mensagens WHERE mensagem_id = ? ORDER BY id DESC LIMIT 1", (mensagem_id,)).fetchone())

def telegram_do_item(tipo, ref_id):
    """A última mensagem com botões desse item (resposta do robô ou vaga)."""
    with _conexao() as con:
        return _como_dict(con.execute("SELECT * FROM telegram_mensagens WHERE tipo = ? AND ref_id = ? ORDER BY id DESC LIMIT 1", (tipo, ref_id)).fetchone())

def telegram_oferta_aberta(tipo, ref_id, horas=12):
    """Uma mensagem desse item, mandada nas últimas horas, ainda está com os botões esperando você?"""
    desde = (datetime.now() - timedelta(hours=horas)).strftime(FORMATO_DATA_LOG)
    with _conexao() as con:
        return con.execute("SELECT EXISTS(SELECT 1 FROM telegram_mensagens WHERE tipo = ? AND ref_id = ? AND situacao = '' AND criado_em >= ?)",
                           (tipo, ref_id, desde)).fetchone()[0] == 1

def telegram_para_lembrar(ate):
    """As que você deixou para depois e cuja hora chegou."""
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM telegram_mensagens WHERE situacao = 'adiada' AND lembrar_em != '' AND lembrar_em <= ? ORDER BY id",
                                             (ate,))]

def telegram_ofertas_hoje(tipo, momento=None):
    inicio = (momento or datetime.now()).strftime("%Y-%m-%d 00:00:00")
    with _conexao() as con:
        return con.execute("SELECT COUNT(*) FROM telegram_mensagens WHERE tipo = ? AND criado_em >= ?", (tipo, inicio)).fetchone()[0]

# --- Diário da busca ---
def eventos_de_todas(limite=3000):
    """Os eventos de todas as candidaturas, do mais novo para o mais antigo, com o cargo e a empresa."""
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT e.*, c.vaga, c.empresa, c.destinatario FROM eventos e JOIN candidaturas c ON c.id = e.candidatura_id "
                                             "ORDER BY e.data DESC, e.id DESC LIMIT ?", (limite,))]

def entrevistas_listar(limite=3000):
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT e.*, c.vaga, c.empresa, c.destinatario FROM entrevistas e JOIN candidaturas c ON c.id = e.candidatura_id "
                                             "ORDER BY e.data_hora DESC LIMIT ?", (limite,))]

def anotacao_salvar(texto):
    return _salvar("anotacoes_busca", None, {"texto": texto}, criado_em=True)

def anotacoes_listar(limite=3000):
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM anotacoes_busca ORDER BY criado_em DESC, id DESC LIMIT ?", (limite,))]

def anotacao_excluir(anotacao_id):
    with _conexao(escrita=True) as con:
        con.execute("DELETE FROM anotacoes_busca WHERE id = ?", (anotacao_id,))

def documentos_listar():
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM documentos ORDER BY categoria, nome")]

def documento_excluir(documento_id):
    with _conexao(escrita=True) as con:
        con.execute("DELETE FROM documentos WHERE id = ?", (documento_id,))

def analise_salvar(vaga_id, antes, depois, provedor, versao_prompt):
    return _salvar("analises_vaga", None, dict(vaga_id=vaga_id, antes=antes, depois=depois, provedor=provedor, versao_prompt=versao_prompt), criado_em=True)

def analises_da_vaga(vaga_id):
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM analises_vaga WHERE vaga_id = ? ORDER BY id DESC", (vaga_id,))]

def prompt_registrar(versao, tarefa, texto):
    """Retorna 1 se a versão é nova."""
    with _conexao(escrita=True) as con:
        return con.execute("INSERT OR IGNORE INTO versoes_prompt (versao, tarefa, criado_em, texto) VALUES (?, ?, ?, ?)", (versao, tarefa, agora(), texto)).rowcount

def prompts_listar():
    """Da versão mais nova para a mais antiga."""
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT versao, tarefa, criado_em FROM versoes_prompt ORDER BY criado_em DESC, tarefa")]

def avaliacao_salvar(vaga_id, modelo, notas):
    return _salvar("avaliacoes_ia", None, dict(vaga_id=vaga_id, modelo=modelo, notas=notas), criado_em=True)

def avaliacoes_listar():
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM avaliacoes_ia ORDER BY id DESC")]

def avaliacoes_vagas():
    return {a["vaga_id"] for a in avaliacoes_listar()}

def compactar():
    """Devolve ao disco o espaço do que já foi apagado. Precisa de uma conexão fora de transação."""
    with _lock_escrita, closing(sqlite3.connect(_caminho_db, timeout=15, isolation_level=None)) as con:
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        con.execute("VACUUM")

def locais_das_candidaturas():
    """{id da candidatura: local da vaga}."""
    with _conexao() as con:
        return {l[0]: l[1] for l in con.execute("SELECT candidatura_id, local FROM vagas_recebidas WHERE candidatura_id IS NOT NULL AND local != ''")}

def datas_das_entrevistas():
    with _conexao() as con:
        return [l[0] for l in con.execute("SELECT criado_em FROM entrevistas")]


# --- Posts do LinkedIn ---
CAMPOS_POST = ("noticia_titulo", "noticia_link", "noticia_resumo", "fonte", "tema", "texto", "avisos", "status", "publicado_em", "urn")

def post_criar(dia, **campos):
    campos = {c: v for c, v in campos.items() if c in CAMPOS_POST}
    colunas = ", ".join(("dia", "criado_em", *campos))
    with _conexao(escrita=True) as con:
        return con.execute(f"INSERT INTO posts_linkedin ({colunas}) VALUES ({', '.join('?' * (len(campos) + 2))})", (dia, agora(), *campos.values())).lastrowid

def post_atualizar(post_id, **campos):
    campos = {c: v for c, v in campos.items() if c in CAMPOS_POST}
    with _conexao(escrita=True) as con:
        con.execute(f"UPDATE posts_linkedin SET {', '.join(f'{c} = ?' for c in campos)} WHERE id = ?", (*campos.values(), post_id))

def post_obter(post_id):
    with _conexao() as con:
        return _como_dict(con.execute("SELECT * FROM posts_linkedin WHERE id = ?", (post_id,)).fetchone())

def posts_recentes(limite=30):
    """Do dia mais adiante para o mais antigo."""
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM posts_linkedin ORDER BY dia DESC, id DESC LIMIT ?", (limite,))]

def post_do_dia(dia, ativos=True):
    """O post daquele dia. Com `ativos`, o descartado não conta."""
    with _conexao() as con:
        return _como_dict(con.execute(f"SELECT * FROM posts_linkedin WHERE dia = ? {"AND status != 'Descartado'" if ativos else ''} ORDER BY id DESC LIMIT 1", (dia,)).fetchone())

# --- Robô de respostas ---
def robo_salvar(resposta_id, **campos):
    return _salvar("respostas_robo", resposta_id, campos, criado_em=True)

def robo_obter(resposta_id):
    with _conexao() as con:
        return _como_dict(con.execute("SELECT * FROM respostas_robo WHERE id = ?", (resposta_id,)).fetchone())

def robo_da_mensagem(recebida_id):
    """A resposta do robô para essa mensagem do recrutador (Message-ID do e-mail ou id da mensagem do WhatsApp), se já existe."""
    with _conexao() as con:
        return _como_dict(con.execute("SELECT * FROM respostas_robo WHERE recebida_id = ?", (recebida_id,)).fetchone())

def robo_da_candidatura(candidatura_id):
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM respostas_robo WHERE candidatura_id = ? ORDER BY id", (candidatura_id,))]

def robo_sozinhas_na_conversa(candidatura_id):
    with _conexao() as con:
        return con.execute("SELECT COUNT(*) FROM respostas_robo WHERE candidatura_id = ? AND sozinha = 1", (candidatura_id,)).fetchone()[0]

def robo_sozinhas_hoje(momento=None):
    inicio = (momento or datetime.now()).strftime("%Y-%m-%d 00:00:00")
    with _conexao() as con:
        return con.execute("SELECT COUNT(*) FROM respostas_robo WHERE sozinha = 1 AND criado_em >= ?", (inicio,)).fetchone()[0]

def robo_agendadas(ate):
    """Respostas pelo WhatsApp que esperavam o horário de envio (ou o fim de uma pausa) e já podem sair."""
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM respostas_robo WHERE situacao = 'Agendada' AND enviar_depois_de <= ? ORDER BY id",
                                             (_data_texto(ate),))]

def robo_com_situacao(*situacoes):
    with _conexao() as con:
        return [dict(l) for l in con.execute(f"SELECT * FROM respostas_robo WHERE situacao IN ({', '.join('?' * len(situacoes))}) ORDER BY id", situacoes)]

def robo_abertas():
    """Ids das candidaturas com uma resposta do robô esperando você."""
    with _conexao() as con:
        return {l[0] for l in con.execute("SELECT DISTINCT candidatura_id FROM respostas_robo WHERE situacao IN ('Esperando você', 'Falhou') AND resposta != ''")}

def robo_listar(limite=300):
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT r.*, c.empresa, c.vaga, c.destinatario FROM respostas_robo r JOIN candidaturas c ON c.id = r.candidatura_id "
                                             "ORDER BY r.id DESC LIMIT ?", (limite,))]

def registrar_resposta_enviada(candidatura_id, descricao, message_id=None):
    """A resposta ao recrutador (do robô ou sua, pelo app) entra na linha do tempo e conta como o último contato."""
    with _conexao(escrita=True) as con:
        con.execute("UPDATE candidaturas SET ultimo_contato_em = ?, atualizado_em = ? WHERE id = ?", (agora(), agora(), candidatura_id))
        _evento(con, candidatura_id, "robo", descricao, message_id)

def marcar_acao(chave, adiar_ate=None):
    """A ação sai da lista de vez, ou até `adiar_ate` (datetime)."""
    with _conexao(escrita=True) as con:
        con.execute("INSERT OR REPLACE INTO acoes_feitas (chave, feito_em, adiar_ate) VALUES (?, ?, ?)", (chave, agora(), _data_texto(adiar_ate)))

def acoes_ocultas(momento):
    """As ações marcadas como feitas e as adiadas para depois de `momento`."""
    with _conexao() as con:
        return {l[0] for l in con.execute("SELECT chave FROM acoes_feitas WHERE adiar_ate = '' OR adiar_ate > ?",
                                          (momento.strftime(FORMATO_DATA_LOG),))}


# --- Entrevistas ---
def agendar_entrevista(candidatura_id, data_hora, local="", modalidade="Presencial", observacoes="",
                       status=ENTREVISTA_AGENDADA, entrevista_id=None):
    """Cria (ou altera) uma entrevista e registra na linha do tempo da candidatura. data_hora: datetime."""
    texto_data = data_hora.strftime("%Y-%m-%d %H:%M")
    with _conexao(escrita=True) as con:
        if entrevista_id:
            con.execute("UPDATE entrevistas SET data_hora = ?, local = ?, modalidade = ?, observacoes = ?, status = ?, "
                        "lembrete_enviado = 0 WHERE id = ?", (texto_data, linha_unica(local), modalidade, observacoes or "",
                                                              status, entrevista_id))
        else:
            entrevista_id = con.execute("INSERT INTO entrevistas (candidatura_id, data_hora, local, modalidade, observacoes, "
                                        "status, criado_em) VALUES (?, ?, ?, ?, ?, ?, ?)",
                                        (candidatura_id, texto_data, linha_unica(local), modalidade, observacoes or "", status,
                                         agora())).lastrowid
        descricao = f"Entrevista ({status.lower()}): {data_hora:%d/%m/%Y às %H:%M}" + (f" — {linha_unica(local)}" if local else "")
        _evento(con, candidatura_id, "entrevista", descricao)
    return entrevista_id

def alterar_status_entrevista(entrevista_id, status):
    with _conexao(escrita=True) as con:
        linha = con.execute("SELECT candidatura_id, data_hora FROM entrevistas WHERE id = ?", (entrevista_id,)).fetchone()
        if not linha:
            return
        con.execute("UPDATE entrevistas SET status = ? WHERE id = ?", (status, entrevista_id))
        _evento(con, linha["candidatura_id"], "entrevista", f"Entrevista de {linha['data_hora']}: {status.lower()}")

def entrevistas_da_candidatura(candidatura_id):
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM entrevistas WHERE candidatura_id = ? ORDER BY data_hora DESC, id DESC",
                                             (candidatura_id,))]

def proximas_entrevistas(a_partir_de=None, limite=10):
    """Entrevistas marcadas ou a confirmar que ainda vão acontecer (com a empresa e a vaga), da mais próxima à mais distante."""
    inicio = (a_partir_de or datetime.now()).strftime("%Y-%m-%d %H:%M")
    with _conexao() as con:
        return [dict(l) for l in con.execute(
            "SELECT e.*, c.empresa, c.vaga, c.destinatario FROM entrevistas e JOIN candidaturas c ON c.id = e.candidatura_id "
            "WHERE e.status IN (?, ?) AND e.data_hora >= ? ORDER BY e.data_hora LIMIT ?",
            (ENTREVISTA_AGENDADA, ENTREVISTA_A_CONFIRMAR, inicio, limite))]

def entrevistas_desde(inicio):
    """Todas as entrevistas a partir de `inicio` (datetime), com a empresa e a vaga."""
    with _conexao() as con:
        return [dict(l) for l in con.execute(
            "SELECT e.*, c.empresa, c.vaga, c.destinatario FROM entrevistas e JOIN candidaturas c ON c.id = e.candidatura_id "
            "WHERE e.data_hora >= ? ORDER BY e.data_hora", (inicio.strftime("%Y-%m-%d %H:%M"),))]

def entrevistas_para_lembrar(agora_, horas):
    """Entrevistas das próximas `horas` que ainda não foram lembradas."""
    inicio, fim = agora_.strftime("%Y-%m-%d %H:%M"), (agora_ + timedelta(hours=horas)).strftime("%Y-%m-%d %H:%M")
    with _conexao() as con:
        return [dict(l) for l in con.execute(
            "SELECT e.*, c.empresa, c.vaga, c.destinatario FROM entrevistas e JOIN candidaturas c ON c.id = e.candidatura_id "
            "WHERE e.status IN (?, ?) AND e.lembrete_enviado = 0 AND e.data_hora BETWEEN ? AND ? ORDER BY e.data_hora",
            (ENTREVISTA_AGENDADA, ENTREVISTA_A_CONFIRMAR, inicio, fim))]

def marcar_lembrete_enviado(entrevista_id):
    with _conexao(escrita=True) as con:
        con.execute("UPDATE entrevistas SET lembrete_enviado = 1 WHERE id = ?", (entrevista_id,))


# --- Proteção da conta do WhatsApp ---
def registrar_alerta_whatsapp(tipo, motivo, pausa_ate):
    """Registra uma pausa dos envios pelo WhatsApp até `pausa_ate` (datetime)."""
    with _conexao(escrita=True) as con:
        return con.execute("INSERT INTO alertas_whatsapp (criado_em, tipo, motivo, pausa_ate) VALUES (?, ?, ?, ?)",
                           (agora(), tipo, linha_unica(motivo)[:300], _data_texto(pausa_ate))).lastrowid

def alerta_whatsapp_ativo(momento=None):
    """A pausa que ainda vale (a que termina mais tarde), ou None."""
    with _conexao() as con:
        return _como_dict(con.execute("SELECT * FROM alertas_whatsapp WHERE retomado_em IS NULL AND pausa_ate > ? "
                                      "ORDER BY pausa_ate DESC, id DESC LIMIT 1",
                                      (_data_texto(momento or datetime.now()),)).fetchone())

def encerrar_alertas_whatsapp():
    """Você retomou os envios: as pausas em andamento terminam agora. Retorna quantas foram encerradas."""
    momento = agora()
    with _conexao(escrita=True) as con:
        return con.execute("UPDATE alertas_whatsapp SET retomado_em = ? WHERE retomado_em IS NULL AND pausa_ate > ?",
                           (momento, momento)).rowcount

def ultimo_aviso_encerrado(tipo, momento=None):
    """A pausa mais recente desse tipo que já terminou (pelo prazo ou porque você retomou), com 'fim' (datetime), ou None."""
    momento = momento or datetime.now()
    with _conexao() as con:
        linhas = [dict(l) for l in con.execute("SELECT * FROM alertas_whatsapp WHERE tipo = ? ORDER BY id DESC LIMIT 5", (tipo,))]
    for linha in linhas:
        fim = converter_data(linha["retomado_em"]) or converter_data(linha["pausa_ate"])
        if fim and fim <= momento:
            return dict(linha, fim=fim)
    return None

def listar_alertas_whatsapp(limite=20):
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM alertas_whatsapp ORDER BY criado_em DESC, id DESC LIMIT ?",
                                             (limite,))]


# --- Memória das respostas da IA ---
def cache_ia_obter(chave, validade_dias=30):
    limite = (datetime.now() - timedelta(days=validade_dias)).strftime(FORMATO_DATA_LOG)
    with _conexao() as con:
        linha = con.execute("SELECT resposta FROM cache_ia WHERE chave = ? AND criado_em >= ?", (chave, limite)).fetchone()
    return linha["resposta"] if linha else None

def cache_ia_salvar(chave, resposta):
    with _conexao(escrita=True) as con:
        con.execute("""INSERT INTO cache_ia (chave, criado_em, resposta) VALUES (?, ?, ?)
                       ON CONFLICT(chave) DO UPDATE SET criado_em = excluded.criado_em, resposta = excluded.resposta""",
                    (chave, agora(), resposta))


# --- Mesma vaga e histórico da empresa ---
_EMPRESAS_SEM_NOME = {"", "confidencial", "empresa confidencial", "nao informada", "nao informado"}

def _comparavel(texto):
    return " ".join(re.findall(r"\w+", remover_acentos(texto or "").lower()))

def candidatura_parecida(empresa, vaga, dias=21):
    """Candidatura recente para a mesma vaga na mesma empresa, por outro contato (o anúncio voltou com outro e-mail
    ou outro número). None se não houver (ou se a empresa não tem nome)."""
    empresa_n, vaga_n = _comparavel(empresa), _comparavel(vaga)
    if not vaga_n or empresa_n in _EMPRESAS_SEM_NOME:
        return None
    desde = (datetime.now() - timedelta(days=dias)).strftime(FORMATO_DATA_LOG)
    with _conexao() as con:
        recentes = [dict(l) for l in con.execute("SELECT * FROM candidaturas WHERE criado_em >= ? ORDER BY criado_em DESC", (desde,))]
    return next((c for c in recentes if _comparavel(c["empresa"]) == empresa_n and _comparavel(c["vaga"]) == vaga_n), None)

def buscar(termo, limite=100):
    """Candidaturas e vagas com o termo, sem ligar para acento nem maiúscula. Retorna [{tipo, id, titulo, situacao, data}]."""
    alvo = _comparavel(termo)
    if len(alvo) < 2:
        return []
    with _conexao() as con:
        candidaturas = [dict(l) for l in con.execute("SELECT * FROM candidaturas ORDER BY criado_em DESC")]
        recebidas = [dict(l) for l in con.execute("SELECT * FROM vagas_recebidas ORDER BY recebida_em DESC")]

    def tem(registro, campos):
        return alvo in _comparavel(" ".join(str(registro[campo] or "") for campo in campos))

    def titulo(*partes):
        return " – ".join(p for p in partes if p) or "Sem título"
    achados = [{"tipo": BUSCA_CANDIDATURA, "id": c["id"], "titulo": titulo(c["vaga"], c["empresa"]), "situacao": c["status"], "data": c["criado_em"][:10]}
               for c in candidaturas if tem(c, ("empresa", "vaga", "destinatario", "notas", "texto_vaga", "contato_whatsapp"))]
    achados += [{"tipo": BUSCA_VAGA, "id": v["id"], "titulo": titulo(v["cargo"], v["empresa"]), "situacao": v["decisao"], "data": v["recebida_em"][:10]}
                for v in recebidas if tem(v, ("cargo", "empresa", "local", "email", "whatsapp", "texto", "origem"))]
    return achados[:limite]

_RAZAO_SOCIAL = {"ltda", "eireli", "me", "epp", "sa", "cia", "grupo", "matriz", "filial"}

def _nome_da_empresa(texto):
    """O nome da empresa sem as palavras de razão social ('ADECCO - MATRIZ' e 'Adecco' dão 'adecco')."""
    nome = _comparavel(texto)
    if nome in _EMPRESAS_SEM_NOME:
        return ""
    return " ".join(p for p in _comparavel(re.sub(r"\bS\.?\s?A\b\.?", " sa ", texto or "")).split() if p not in _RAZAO_SOCIAL)

def mesma_empresa(a, b):
    """Cada site escreve a empresa de um jeito ('EVER TRADE' e 'EVER Trade Marketing'): é a mesma se os nomes, sem a razão social,
    forem iguais ou um for o começo do outro (com pelo menos 4 letras). Empresa sem nome nunca é a mesma."""
    a, b = _nome_da_empresa(a), _nome_da_empresa(b)
    if not a or not b:
        return False
    curto, longo = sorted((a, b), key=len)
    return curto == longo or (len(curto) >= 4 and longo.startswith(curto + " "))

def vaga_ja_na_tabela(empresa, cargo, dias=30):
    """A mesma vaga (empresa e cargo) já chegou de outro lugar nos últimos dias."""
    cargo_n = _comparavel(cargo)
    if not cargo_n or not _nome_da_empresa(empresa):
        return False
    # Os sites trazem umas 1.000 vagas em 30 dias: o limite padrão de 300 só via 11 dias (19 repetidas passaram em novembro/2026)
    return any(_comparavel(v["cargo"]) == cargo_n and mesma_empresa(v["empresa"], empresa) for v in vagas_recentes(dias, limite=5000))

def candidaturas_da_empresa(empresa, excluir_id=None):
    """Outras candidaturas na mesma empresa (da mais nova para a mais antiga)."""
    empresa_n = _comparavel(empresa)
    if empresa_n in _EMPRESAS_SEM_NOME:
        return []
    return [c for c in listar() if c["id"] != excluir_id and _comparavel(c["empresa"]) == empresa_n]


# --- Cópia de segurança, planilha e resumo ---
PASTA_BACKUPS = "backups"
BACKUPS_GUARDADOS = 14
# Mais uma cópia na pasta do Windows, quando os dados ficam em outro disco (09/12/2026: o NTFS achou o disco D: corrompido)
PASTA_BACKUPS_EXTRA = os.path.join(os.environ["LOCALAPPDATA"], "AutoCandidato", "backups") if os.environ.get("LOCALAPPDATA") else ""
BACKUPS_EXTRA_GUARDADOS = 7
DECISOES_TAREFA = ("Inscrição pelo link", "Presencial")  # Vagas que esperam você se inscrever ou ir pessoalmente
_CANAIS = {PREFIXO_WHATSAPP: "WhatsApp", PREFIXO_LINK: "Link de inscrição", PREFIXO_PRESENCIAL: "Presencial"}

def fazer_backup(pasta=None, manter=BACKUPS_GUARDADOS):
    """Cópia do banco (consistente mesmo com o app aberto) em backups/candidaturas_AAAA-MM-DD_HHMMSS.db. Guarda só as
    últimas `manter` cópias. Retorna o caminho da cópia."""
    pasta = pasta or os.path.join(os.path.dirname(os.path.abspath(_caminho_db)), PASTA_BACKUPS)
    os.makedirs(pasta, exist_ok=True)
    destino = os.path.join(pasta, f"candidaturas_{datetime.now():%Y-%m-%d_%H%M%S_%f}.db")
    with closing(sqlite3.connect(_caminho_db)) as origem, closing(sqlite3.connect(destino)) as copia:
        origem.backup(copia)
    copias = sorted(n for n in os.listdir(pasta) if n.startswith("candidaturas_") and n.endswith(".db"))
    for nome in (copias[:-manter] if manter else []):
        os.remove(os.path.join(pasta, nome))
    meta_salvar("ultimo_backup", agora())
    return destino

def listar_backups(pasta=None):
    """Cópias de segurança guardadas, da mais nova para a mais antiga. Sem `pasta`, junta as do outro disco que não estão na pasta
    backups: se o disco dos dados estragar e o app for instalado de novo, elas aparecem para restaurar."""
    pastas = [pasta] if pasta else [os.path.join(os.path.dirname(os.path.abspath(_caminho_db)), PASTA_BACKUPS), PASTA_BACKUPS_EXTRA]
    achadas = {}
    for p in pastas:
        if p and os.path.isdir(p):
            for nome in os.listdir(p):
                if nome.startswith("candidaturas_") and nome.endswith(".db"):
                    achadas.setdefault(nome, os.path.join(p, nome))  # A mesma cópia nas duas pastas aparece uma vez só
    return [achadas[nome] for nome in sorted(achadas, reverse=True)]

def _mesmo_disco(a, b):
    return os.path.splitdrive(os.path.abspath(a))[0].lower() == os.path.splitdrive(os.path.abspath(b))[0].lower()

def copiar_para_outro_disco(caminho, pasta=None, manter=BACKUPS_EXTRA_GUARDADOS):
    """Põe a cópia também na pasta do Windows (AppData), se ela fica em outro disco: assim um disco estragado não leva o banco e todas
    as cópias juntos. Guarda só as últimas `manter`. Retorna o caminho, ou None se não há outro disco."""
    pasta = pasta or PASTA_BACKUPS_EXTRA
    if not pasta or _mesmo_disco(pasta, caminho):
        return None
    os.makedirs(pasta, exist_ok=True)
    destino = os.path.join(pasta, os.path.basename(caminho))
    shutil.copy2(caminho, destino + ".tmp")
    os.replace(destino + ".tmp", destino)  # Uma queda de energia no meio não deixa uma cópia pela metade com o nome certo
    copias = sorted(n for n in os.listdir(pasta) if n.startswith("candidaturas_") and n.endswith(".db"))
    for nome in copias[:-manter]:
        os.remove(os.path.join(pasta, nome))
    return destino

def conferir_backup(caminho):
    """O que há de errado com a cópia, ou None se ela pode ser restaurada."""
    if not os.path.isfile(caminho):
        return "o arquivo não existe."
    try:
        with closing(sqlite3.connect(f"file:{os.path.abspath(caminho)}?mode=ro", uri=True)) as con:
            if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                return "o arquivo está corrompido."
            versao = con.execute("PRAGMA user_version").fetchone()[0]
            tabelas = {l[0] for l in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    except sqlite3.DatabaseError:
        return "o arquivo não é um banco do AutoCandidato."
    if not {"candidaturas", "vagas_recebidas"} <= tabelas:
        return "o arquivo não é um banco do AutoCandidato."
    if versao > VERSAO_ESQUEMA:
        return "a cópia é de uma versão mais nova do app."
    return None

def restaurar_backup(caminho):
    """Volta o banco para a cópia, guardando antes uma cópia do estado atual. Retorna o caminho dessa cópia preventiva."""
    problema = conferir_backup(caminho)
    if problema:
        raise ValueError(problema)
    preventiva = fazer_backup(manter=0)
    with closing(sqlite3.connect(caminho)) as origem, closing(sqlite3.connect(_caminho_db)) as destino:
        origem.backup(destino)
    _migrar()
    return preventiva

def backup_do_dia():
    """Uma cópia por dia (ao abrir o app e nas verificações periódicas). Retorna o caminho, ou None se já havia uma hoje."""
    ultimo = meta_obter("ultimo_backup") or ""
    if ultimo[:10] == datetime.now().strftime("%Y-%m-%d"):
        return None
    caminho = fazer_backup()
    print_log(f"Cópia de segurança do banco de candidaturas: {os.path.join(PASTA_BACKUPS, os.path.basename(caminho))}")
    try:
        extra = copiar_para_outro_disco(caminho)
        if extra:
            print_log(f"Cópia de segurança: outra igual no disco {os.path.splitdrive(extra)[0]} ({os.path.dirname(extra)}), para o caso de o disco dos dados estragar.")
    except OSError as e:
        print_log(f"Cópia de segurança: não deu para guardar a cópia no outro disco ({e}). A da pasta backups foi feita.")
    return caminho

def canal_da_candidatura(destinatario):
    return next((nome for prefixo, nome in _CANAIS.items() if (destinatario or "").startswith(prefixo)), "E-mail")

def _celula(valor):
    """Texto vindo de anúncios nunca vira fórmula no Excel (=, +, - ou @ no começo)."""
    texto = "" if valor is None else str(valor)
    return "'" + texto if texto[:1] in ("=", "+", "-", "@") else texto

def linhas_da_planilha():
    """As candidaturas em linhas, com o cabeçalho na primeira (para CSV, Excel e PDF)."""
    proximas = {}
    for e in proximas_entrevistas(limite=1000):
        proximas.setdefault(e["candidatura_id"], e["data_hora"])
    linhas = [["Enviada em", "Empresa", "Vaga", "Tipo", "Canal", "Contato", "Status", "Compatibilidade",
               "Follow-ups", "Resposta em", "Última resposta", "Motivo da recusa", "Próxima entrevista", "Origem", "Notas"]]
    for c in listar():
        linhas.append([c["criado_em"], c["empresa"], c["vaga"], c.get("categoria", ""), canal_da_candidatura(c["destinatario"]),
                       descrever_destinatario(c["destinatario"]), c["status"], c["compatibilidade"], c["followups_enviados"],
                       c["resposta_em"], c["resposta_resumo"], c.get("motivo_recusa", ""), proximas.get(c["id"], ""), c["origem"],
                       linha_unica(c["notas"])])
    return linhas

def exportar_csv(caminho):
    """Planilha das candidaturas para abrir no Excel (CSV com ';' e acentos certos). Retorna quantas linhas."""
    import csv
    linhas = linhas_da_planilha()
    with open(caminho, "w", encoding="utf-8-sig", newline="") as f:
        escritor = csv.writer(f, delimiter=";")
        escritor.writerow(linhas[0])
        for linha in linhas[1:]:
            escritor.writerow([_celula(v) for v in linha])
    return len(linhas) - 1

def empresas(desde=None):
    """Empresas com candidaturas: quantas, quantas responderam, entrevistas e a data da última (a mais recente primeiro). Com `desde`, só as candidaturas a partir dessa data."""
    grupos = {}
    with _conexao() as con:
        com_entrevista = {l[0] for l in con.execute("SELECT DISTINCT candidatura_id FROM entrevistas")}
    for c in listar():
        chave = _comparavel(c["empresa"])
        if chave in _EMPRESAS_SEM_NOME or (desde and c["criado_em"] < desde):
            continue
        grupo = grupos.setdefault(chave, {"empresa": c["empresa"], "candidaturas": 0, "respostas": 0, "entrevistas": 0, "ultima": ""})
        grupo["candidaturas"] += 1
        grupo["respostas"] += c["status"] in RESPONDIDAS
        grupo["entrevistas"] += c["status"] in (ENTREVISTA, OFERTA) or c["id"] in com_entrevista
        grupo["ultima"] = max(grupo["ultima"], c["criado_em"])
    return sorted(grupos.values(), key=lambda g: g["ultima"], reverse=True)

def resumo_do_periodo(dias=7, fim=None):
    """Números do período (padrão: os últimos 7 dias) para o resumo da semana."""
    fim = fim or datetime.now()
    inicio = (fim - timedelta(days=dias)).strftime(FORMATO_DATA_LOG)
    with _conexao() as con:
        enviadas = [dict(l) for l in con.execute("SELECT destinatario, categoria, status FROM candidaturas WHERE criado_em >= ?", (inicio,))]
        respostas = con.execute("SELECT COUNT(*) FROM eventos WHERE tipo = 'resposta' AND data >= ?", (inicio,)).fetchone()[0]
        recebidas = con.execute("SELECT COUNT(*) FROM vagas_recebidas WHERE recebida_em >= ?", (inicio,)).fetchone()[0]
        entrevistas = con.execute("SELECT COUNT(*) FROM entrevistas WHERE criado_em >= ?", (inicio,)).fetchone()[0]
        tarefas = con.execute(f"SELECT COUNT(*) FROM vagas_recebidas WHERE candidatura_id IS NULL AND decisao IN "
                              f"({','.join('?' * len(DECISOES_TAREFA))})", DECISOES_TAREFA).fetchone()[0]
    por_canal, por_tipo = {}, {}
    for c in enviadas:
        canal = canal_da_candidatura(c["destinatario"])
        por_canal[canal] = por_canal.get(canal, 0) + 1
        tipo = c["categoria"] or "sem tipo"
        por_tipo[tipo] = por_tipo.get(tipo, 0) + 1
    return {"dias": dias, "enviadas": len(enviadas), "por_canal": por_canal, "por_tipo": por_tipo, "respostas": respostas,
            "entrevistas": entrevistas, "recebidas": recebidas, "tarefas_pendentes": tarefas,
            "agendadas": len(vagas_agendadas()), "proximas": proximas_entrevistas(a_partir_de=fim, limite=5),
            "funil": resumo_funil()}

def texto_do_resumo(r):
    """O resumo em texto (para a janela, para copiar ou para o aviso no celular)."""
    lista = lambda contagem: ", ".join(f"{n} {nome}" for nome, n in sorted(contagem.items(), key=lambda i: -i[1]))
    linhas = [f"📈 Resumo dos últimos {r['dias']} dias", "",
              f"• {r['enviadas']} candidatura(s) enviada(s)" + (f": {lista(r['por_canal'])}" if r["por_canal"] else ""),
              f"• Por tipo de vaga: {lista(r['por_tipo'])}" if r["por_tipo"] else None,
              f"• {r['respostas']} resposta(s) de recrutadores e {r['entrevistas']} entrevista(s) marcada(s)",
              f"• {r['recebidas']} vaga(s) recebida(s) pelo WhatsApp",
              f"• {r['tarefas_pendentes']} tarefa(s) esperando você (inscrição pelo link ou ir pessoalmente)" if r["tarefas_pendentes"] else None,
              f"• {r['agendadas']} vaga(s) agendada(s) para o WhatsApp" if r["agendadas"] else None,
              "", f"No total: {r['funil']['total']} candidaturas, taxa de resposta de {r['funil']['taxa_resposta']:.0f}% "
                  f"e {r['funil']['entrevistas']} entrevista(s)."]
    if r["proximas"]:
        linhas += ["", "Próximas entrevistas:"] + [f"• {e['data_hora']} — {e.get('empresa') or e.get('vaga') or descrever_destinatario(e.get('destinatario'))}"
                                                   for e in r["proximas"]]
    return "\n".join(l for l in linhas if l is not None)


# --- Desempenho (gráficos) ---
RESPONDIDAS = (RESPONDEU, ENTREVISTA, OFERTA, RECUSADO)

def motivos_de_recusa():
    """{motivo: quantas recusas}, do mais comum para o menos comum."""
    with _conexao() as con:
        linhas = con.execute("""SELECT motivo_recusa, COUNT(*) FROM candidaturas WHERE status = ? AND motivo_recusa != ''
                                GROUP BY motivo_recusa ORDER BY 2 DESC, 1""", (RECUSADO,)).fetchall()
    return {motivo: quantas for motivo, quantas in linhas}

def desempenho(semanas=8, fim=None):
    """Números dos gráficos: candidaturas por semana e taxa de resposta por canal e por tipo de vaga. As importadas do
    histórico antigo ficam de fora das taxas (não tinham como ter a resposta acompanhada)."""
    fim = fim or datetime.now()
    segunda = (fim - timedelta(days=fim.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    todas = listar()
    datas = [(converter_data(c["criado_em"]), c) for c in todas]
    por_semana = []
    for i in reversed(range(semanas)):
        inicio = segunda - timedelta(weeks=i)
        por_semana.append((inicio, sum(1 for data, _ in datas if data and inicio <= data < inicio + timedelta(weeks=1))))

    def taxas(grupo):
        contagem = {}
        for c in todas:
            if c["status"] == NAO_ENTREGUE or c["origem"] == "Importado do histórico":
                continue
            total, respondidas = contagem.get(grupo(c), (0, 0))
            contagem[grupo(c)] = (total + 1, respondidas + (c["status"] in RESPONDIDAS))
        return sorted(((nome, total, respondidas) for nome, (total, respondidas) in contagem.items()), key=lambda g: (-g[1], g[0]))
    return {"por_semana": por_semana, "por_canal": taxas(lambda c: canal_da_candidatura(c["destinatario"])),
            "por_tipo": taxas(lambda c: c.get("categoria") or "Sem tipo")}


# --- Projetos (portfólio por vaga) ---
def projeto_salvar(projeto_id=None, **campos):
    return _salvar("projetos", projeto_id, campos, criado_em=True)

def projetos_listar():
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM projetos ORDER BY nome COLLATE NOCASE, id")]

def projeto_excluir(projeto_id):
    with _conexao(escrita=True) as con:
        con.execute("DELETE FROM projetos WHERE id = ?", (projeto_id,))

# --- Horário das respostas (melhor horário de cada recrutador) ---
def respostas_por_destinatario():
    """[{destinatario, data}] de cada resposta registrada."""
    with _conexao() as con:
        return [dict(l) for l in con.execute("""SELECT c.destinatario, e.data FROM eventos e JOIN candidaturas c ON c.id = e.candidatura_id
                                                WHERE e.tipo = 'resposta' ORDER BY e.data""")]

# --- Notas da entrevista (scorecard) ---
CRITERIOS_DA_ENTREVISTA = (("nota_comunicacao", "Comunicação"), ("nota_tecnico", "Parte técnica"), ("nota_fit", "Combinou com a vaga"),
                           ("nota_interesse", "Seu interesse"))

def medias_das_entrevistas(ultimas=10):
    """{critério: (média, quantas)} das últimas entrevistas com nota. Entrevista sem nota não conta (nem como zero)."""
    with _conexao() as con:
        linhas = [dict(l) for l in con.execute("SELECT * FROM diario_entrevistas ORDER BY criado_em DESC, id DESC LIMIT ?", (ultimas,))]
    medias = {}
    for campo, rotulo in CRITERIOS_DA_ENTREVISTA:
        notas = [l[campo] for l in linhas if l.get(campo)]
        if notas:
            medias[rotulo] = (round(sum(notas) / len(notas), 1), len(notas))
    return medias


def proposta_obter(proposta_id):
    with _conexao() as con:
        return _como_dict(con.execute("SELECT * FROM propostas WHERE id = ?", (proposta_id,)).fetchone())


# --- Perguntas dos formulários (modo inscrição) ---
def perguntas_formulario():
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM perguntas_formulario ORDER BY usos DESC, id DESC")]

def pergunta_formulario_salvar(pergunta_normalizada, pergunta, resposta, categoria=""):
    """A mesma pergunta (do mesmo tipo de vaga) fica com a resposta nova."""
    with _conexao(escrita=True) as con:
        linha = con.execute("SELECT id FROM perguntas_formulario WHERE pergunta_normalizada = ? AND categoria = ?", (pergunta_normalizada, categoria)).fetchone()
        if linha:
            con.execute("UPDATE perguntas_formulario SET resposta = ?, pergunta = ? WHERE id = ?", (resposta, pergunta, linha["id"]))
            return linha["id"]
        return con.execute("INSERT INTO perguntas_formulario (criado_em, pergunta_normalizada, pergunta, resposta, categoria) VALUES (?, ?, ?, ?, ?)",
                           (agora(), pergunta_normalizada, pergunta, resposta, categoria)).lastrowid

def pergunta_formulario_usada(pergunta_id):
    with _conexao(escrita=True) as con:
        con.execute("UPDATE perguntas_formulario SET usos = usos + 1 WHERE id = ?", (pergunta_id,))

# --- Envio à prova de queda e busca rápida ---
def meta_com_prefixo(prefixo):
    """[(chave, valor)] das anotações internas que começam com o prefixo e têm valor."""
    with _conexao() as con:
        return [(l["chave"], l["valor"]) for l in con.execute("SELECT chave, valor FROM meta WHERE chave LIKE ? AND valor != ''", (prefixo.replace("%", "") + "%",))]

def candidatura_por_message_id(message_id):
    with _conexao() as con:
        return _como_dict(con.execute("SELECT * FROM candidaturas WHERE message_id = ?", (message_id,)).fetchone())

def candidaturas_por_ids(ids):
    if not ids:
        return []
    with _conexao() as con:
        return [dict(l) for l in con.execute(f"SELECT * FROM candidaturas WHERE id IN ({', '.join('?' * len(ids))})", tuple(ids))]

def vagas_por_ids(ids):
    if not ids:
        return []
    with _conexao() as con:
        return [dict(l) for l in con.execute(f"SELECT * FROM vagas_recebidas WHERE id IN ({', '.join('?' * len(ids))})", tuple(ids))]


# --- Experimentos A/B ---
def experimento_salvar(experimento_id=None, **campos):
    return _salvar("experimentos", experimento_id, campos, criado_em=not experimento_id)

def experimento_obter(experimento_id):
    with _conexao() as con:
        return _como_dict(con.execute("SELECT * FROM experimentos WHERE id = ?", (experimento_id,)).fetchone())

def experimentos_listar():
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM experimentos ORDER BY id DESC")]

def experimento_envio_registrar(experimento_id, candidatura_id, versao, enviado_em):
    with _conexao(escrita=True) as con:
        con.execute("INSERT INTO experimento_envios (experimento_id, candidatura_id, versao, enviado_em) VALUES (?, ?, ?, ?)",
                    (experimento_id, candidatura_id, versao, enviado_em))

def experimento_envios_quantos(experimento_id):
    with _conexao() as con:
        return con.execute("SELECT COUNT(*) FROM experimento_envios WHERE experimento_id = ?", (experimento_id,)).fetchone()[0]

def experimento_envios(experimento_id):
    """Os envios do experimento com a data da resposta (se veio)."""
    with _conexao() as con:
        return [dict(l) for l in con.execute("""SELECT x.*, c.resposta_em FROM experimento_envios x LEFT JOIN candidaturas c ON c.id = x.candidatura_id
                                                WHERE x.experimento_id = ? ORDER BY x.id""", (experimento_id,))]

def eventos_entre(inicio, fim):
    """Os eventos da linha do tempo de todas as candidaturas entre duas datas (texto do banco)."""
    with _conexao() as con:
        return [dict(l) for l in con.execute("SELECT * FROM eventos WHERE data >= ? AND data <= ? ORDER BY data, id", (inicio, fim))]


def consertar_textos(eh_cru, decodificar, resumir):
    """Troca os textos de e-mail guardados crus pelos lidos de verdade: a mensagem nas respostas do robô, o resumo da candidatura e o fim da
    descrição dos eventos de resposta. Só mexe no que eh_cru reconhece. Retorna quantos textos mudaram."""
    mudaram = 0
    with _conexao(escrita=True) as con:
        lidas = {}
        for linha in con.execute("SELECT id, candidatura_id, mensagem FROM respostas_robo ORDER BY id").fetchall():
            if eh_cru(linha["mensagem"]):
                novo = decodificar(linha["mensagem"])
                if novo and novo != linha["mensagem"]:
                    con.execute("UPDATE respostas_robo SET mensagem = ? WHERE id = ?", (novo, linha["id"]))
                    lidas[linha["candidatura_id"]] = novo
                    mudaram += 1
        for linha in con.execute("SELECT id, resposta_resumo FROM candidaturas").fetchall():
            if eh_cru(linha["resposta_resumo"]):
                novo = resumir(lidas.get(linha["id"]) or decodificar(linha["resposta_resumo"]))
                if novo and novo != linha["resposta_resumo"]:
                    con.execute("UPDATE candidaturas SET resposta_resumo = ? WHERE id = ?", (linha_unica(novo)[:300], linha["id"]))
                    mudaram += 1
        for linha in con.execute("SELECT id, candidatura_id, descricao FROM eventos WHERE tipo = 'resposta' AND descricao LIKE '% — %'").fetchall():
            inicio, _, resto = linha["descricao"].partition(" — ")
            if eh_cru(resto):
                novo = resumir(lidas.get(linha["candidatura_id"]) or decodificar(resto))
                if novo and novo != resto:
                    con.execute("UPDATE eventos SET descricao = ? WHERE id = ?", (f"{inicio} — {linha_unica(novo)}", linha["id"]))
                    mudaram += 1
    return mudaram
