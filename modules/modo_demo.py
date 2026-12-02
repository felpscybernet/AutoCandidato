"""Modo demonstração, para mostrar o app no GitHub e em entrevistas: `python main_app.py --demo`. Abre numa pasta temporária, com dados fictícios, e corta a internet do processo.
Cada abertura começa do zero, sem tocar nos seus dados, senhas e contas."""
import json
import os
import socket
from datetime import datetime, timedelta

from .utils import print_log
import modules.candidaturas as cand_db

AVISO = "MODO DEMONSTRAÇÃO: dados fictícios, nada é enviado"
EMPRESAS = (("Padaria Exemplo", "Atendente de Loja", "Atendimento", "Taguatinga, DF"), ("Mercado Fictício", "Repositor", "Operacional", "Ceilândia, DF"), ("Clínica Modelo", "Recepcionista", "Atendimento", "Asa Sul"),
            ("Empresa Exemplo TI", "Suporte Técnico", "TI", "Brasília, DF"), ("Escritório Demonstração", "Auxiliar Administrativo", "Administrativo", "Águas Claras"), ("Loja de Teste", "Vendedor", "Atendimento", "Gama, DF"))
ANUNCIO = "{cargo}\nSalário R$ 1.800,00 + vale-transporte. CLT. Segunda a sexta. Enviar currículo para vagas@exemplo.com."


def criar_arquivos(pasta):
    """A configuração e o perfil fictícios, na pasta temporária. Não aproveita nada da pasta real."""
    with open(os.path.join(pasta, "config.json"), "w", encoding="utf-8") as arquivo:
        json.dump({"fontes_ativo": False, "newsletters_ativo": False, "linkedin_alertas_ativo": False, "verificar_respostas_inbox": False, "post_ativo": False, "whatsapp_iniciar_ao_abrir": False,
                   "notificar_por_email": False, "linkedin_auto_ativo": False, "meu_telefone": "(61) 90000-0000", "minha_regiao": "Taguatinga"}, arquivo)
    with open(os.path.join(pasta, "profiles.json"), "w", encoding="utf-8") as arquivo:
        json.dump({"Demonstração": {"email_usuario": "pessoa@exemplo.com", "email_senha": "", "curriculo_path": "", "seu_nome_completo": "Pessoa de Exemplo", "seu_primeiro_nome": "Pessoa"}}, arquivo)

def bloquear():
    """Sem internet neste processo, sem as suas chaves e sem o cofre do Windows: nenhum envio, leitura de conta ou chamada de IA consegue sair, mesmo que alguma tela tente.
    O Chrome é outro programa e não passa por esse bloqueio, então o WhatsApp e o LinkedIn nem abrem."""
    import modules.linkedin_automacao as linkedin_automacao
    import modules.post_navegador as post_navegador
    import modules.profile_manager as profile_mgr
    import modules.robo_respostas as robo
    import modules.whatsapp_automation as wpp

    def recusar(*_, **__):
        raise OSError("Modo demonstração: sem acesso à internet.")
    socket.socket.connect = recusar
    socket.create_connection = recusar
    for variavel in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY", "EMAIL_APP_PASSWORD", "TELEGRAM_BOT_TOKEN"):
        os.environ.pop(variavel, None)
    profile_mgr.keyring = None
    wpp._iniciar_sessao = lambda nome="": print_log("Modo demonstração: o WhatsApp não abre.")
    linkedin_automacao.abrir_para_entrar = lambda: False
    linkedin_automacao.trocar_de_conta = lambda: "modo demonstração: o LinkedIn não abre"
    linkedin_automacao.esquecer_a_conta = lambda: "modo demonstração: nada é apagado"
    linkedin_automacao.iniciar_se_ligado = lambda: None
    post_navegador.publicar = lambda *_, **__: (post_navegador.NAO, "modo demonstração: o LinkedIn não abre")
    robo.enviar = lambda *_, **__: (False, "modo demonstração: nada é enviado")

def preencher():
    """Vagas, candidaturas, entrevista e proposta fictícias. Rode depois de inicializar o banco."""
    agora = datetime.now()
    for indice, (empresa, cargo, tipo, local) in enumerate(EMPRESAS):
        data = (agora - timedelta(days=indice * 2 + 1)).strftime("%Y-%m-%d %H:%M:%S")
        texto = ANUNCIO.format(cargo=cargo)
        candidatura = cand_db.registrar_candidatura(f"vagas{indice}@exemplo.com", vaga=cargo, empresa=empresa, categoria=tipo, compatibilidade=60 + indice * 5, texto_vaga=texto, data=data, origem="Demonstração")
        cand_db.registrar_vaga_recebida(origem="Demonstração", cargo=cargo, empresa=empresa, local=local, email=f"vagas{indice}@exemplo.com", texto=texto, categoria=tipo, compatibilidade=60 + indice * 5,
                                        decisao="Enviada", motivo="Exemplo", candidatura_id=candidatura, prioridade=70 - indice)
        if indice == 0:
            cand_db.alterar_status(candidatura, cand_db.ENTREVISTA)
            cand_db.agendar_entrevista(candidatura, agora + timedelta(days=2), "Rua de Exemplo, 100")
        elif indice == 1:
            cand_db.alterar_status(candidatura, cand_db.RESPONDEU)
        elif indice == 2:
            cand_db.alterar_status(candidatura, cand_db.RECUSADO)
    cand_db.registrar_vaga_recebida(origem="Demonstração", cargo="Operador de Caixa", empresa="Supermercado Modelo", local="Samambaia, DF", email="rh@exemplo.com", texto=ANUNCIO.format(cargo="Operador de Caixa"),
                                    categoria="Atendimento", compatibilidade=72, decisao="Aguardando você", motivo="Modo de confirmação: revise e clique em 'Enviar agora'.", prioridade=82)
    cand_db.proposta_salvar(None, empresa="Padaria Exemplo", cargo="Atendente de Loja", salario_bruto=1800.0, beneficios="Vale-transporte", jornada="44h", contrato="CLT", modalidade="Presencial")
