"""O motor do app: o que trabalha sozinho (WhatsApp, Gmail e sites, follow-ups, robô de respostas, post do dia), visto e controlado de fora
da janela, pelo ícone ao lado do relógio (e pelo celular, com o /pausar e o /retomar do Telegram).
- O estado em poucas linhas, que o menu do ícone mostra: o WhatsApp, a pausa dos envios, a última e a próxima verificação, os atalhos.
- Pausar os envios do WhatsApp por 2 horas e retomar (a mesma pausa do /pausar do Telegram e da página do WhatsApp).
- Verificar o Gmail e os sites agora.
- O guardião (guardiao.py): um processo pequeno, separado da janela, que abre o app de novo se ele fechar de repente.
A sugestão das IAs de 05/11/2026 era separar o motor da janela em dois processos. O principal disso já existe desde a 4.17.0: fechar a
janela deixa o motor trabalhando no ícone. Dividir o app em dois processos mexeria em quase todos os módulos (cada tela fala direto com o
motor) e arriscaria a busca de emprego que está funcionando; o guardião cobre o que faltava, que é uma queda do app parar tudo."""
import os
import sys
from datetime import datetime

from .utils import print_log
import modules.config_manager as config_mgr

HORAS_DA_PAUSA = 2
ARGUMENTO_REABERTO, ARGUMENTO_COM_GUARDIAO = "--reaberto", "--com-guardiao"
ARGUMENTO_DEPOIS_DE_ENTRAR = "--depois-de-entrar"  # Aberto pela tarefa do Windows que confere o app depois que você entra no Windows
_estado = {"guardiao": None}


# --- O estado ---
def linhas(agora=None):
    """Até 5 linhas curtas sobre o que o motor está fazendo, para o menu do ícone ao lado do relógio."""
    import modules.atalho_global as atalho_global  # Imports locais: o estado junta um pouco de cada parte do app
    import modules.automacoes as automacoes
    import modules.whatsapp_automation as wpp
    import modules.whatsapp_seguranca as seguranca
    agora = agora or datetime.now()
    resultado = []
    if wpp.monitoramento_ativo():
        resultado.append(_curta(f"WhatsApp: {(wpp.ultimo_status() or 'ligado').strip().rstrip('.')}"))
    else:
        resultado.append("WhatsApp: desligado")
    try:
        pausa = seguranca.pausa_ativa(agora)
    except Exception:  # O banco ocupado não derruba o menu
        pausa = None
    import modules.pausa_geral as pausa_geral  # Import local: a pausa geral usa o banco
    if pausa_geral.ativa():
        resultado.insert(0, "⛔ " + pausa_geral.motivo())
    elif pausa:
        resultado.append(f"Envios do WhatsApp pausados até {pausa['pausa_ate']:%d/%m %H:%M}")
    import modules.motor_separado as motor_separado  # Import local: o motor em processo próprio só aparece quando a opção está ligada
    nome = "Gmail e sites (motor separado)" if motor_separado.ligado() else "Gmail e sites"
    if automacoes.em_execucao():
        resultado.append(f"{nome}: verificando agora")
    else:
        ultima, proxima = automacoes.ultima_verificacao(), automacoes.proxima_verificacao()
        partes = ([f"última às {ultima:%H:%M}"] if ultima else []) + ([f"próxima às {proxima:%H:%M}"] if proxima else [])
        if partes:
            resultado.append(f"{nome}: " + ", ".join(partes))
    ligados = [nome.rsplit("+", 1)[-1] for nome, ligado in atalho_global.ligados().items() if ligado]
    if ligados:
        resultado.append("Atalhos: Ctrl+Alt+Shift+" + ", ".join(ligados))
    import modules.servidor_mobile as servidor_mobile  # Import local: a página do celular só aparece quando está ligada
    if servidor_mobile.ligada():
        resultado.append(f"Celular: {servidor_mobile.endereco()} (código {servidor_mobile.codigo()})")
    return resultado[:5]

def _curta(texto, limite=70):
    return texto if len(texto) <= limite else texto[:limite - 1].rstrip() + "…"

def pausado(agora=None):
    import modules.whatsapp_seguranca as seguranca  # Import local: o WhatsApp só é carregado quando precisa
    try:
        return seguranca.pausa_ativa(agora) is not None
    except Exception:
        return False


# --- O controle ---
def pausar(horas=HORAS_DA_PAUSA):
    """Pausa os envios pelo WhatsApp (as vagas ficam agendadas para depois). Retorna até quando."""
    import modules.whatsapp_seguranca as seguranca  # Import local: o WhatsApp só é carregado quando precisa
    return seguranca.pausar("pausado por você pelo ícone ao lado do relógio", tipo=seguranca.TIPO_SUA, horas=horas)

def retomar():
    """Volta a enviar pelo WhatsApp. Retorna quantas vagas voltaram para a agenda."""
    import modules.vagas_whatsapp as vagas  # Import local: o WhatsApp só é carregado quando precisa
    return vagas.retomar_envios()

def verificar_agora():
    """Gmail, sites, follow-ups e o resto do ciclo, agora. False se uma verificação já estava em andamento."""
    import modules.automacoes as automacoes  # Import local: o ciclo das automações
    return automacoes.executar_agora(manual=True)


# --- O guardião ---
def comando_do_guardiao(pasta, pid=None):
    """Como abrir o guardião: no código, o pythonw com o guardiao.py (leve: só a biblioteca padrão); no executável gerado, o próprio .exe."""
    pid = os.getpid() if pid is None else pid
    if getattr(sys, "frozen", False):
        return [sys.executable, "--guardiao", "--pid", str(pid), "--pasta", pasta]
    python = sys.executable
    if os.path.basename(python).lower() == "python.exe" and os.path.exists(os.path.join(os.path.dirname(python), "pythonw.exe")):
        python = os.path.join(os.path.dirname(python), "pythonw.exe")  # Sem janela de terminal
    return [python, os.path.join(pasta, "modules", "guardiao.py"), "--pid", str(pid), "--pasta", pasta]

def iniciar_guardiao(pasta, argv=None, abrir=None):
    """Abre o guardião (uma vez por abertura do app). Não abre: fora do Windows, com a opção desligada ou quando este app já foi aberto por
    um guardião (o mesmo continua cuidando). Um erro aqui nunca impede o app de abrir. Retorna se abriu."""
    argv = sys.argv if argv is None else argv
    if sys.platform != "win32" or ARGUMENTO_COM_GUARDIAO in argv or not config_mgr.get_config().get("reabrir_se_fechar_com_erro", True):
        return False
    import modules.guardiao as guardiao  # Import local: só a abertura usa
    try:
        comando = comando_do_guardiao(pasta)
        _estado["guardiao"] = (abrir or guardiao.abrir)(comando, pasta)
        return True
    except (OSError, ValueError) as e:
        print_log(f"Não deu para abrir o guardião do app ({e.__class__.__name__}): se o app fechar de repente, abra de novo à mão.")
        return False

def cuidar_da_tarefa_de_reabrir(pasta, querer=None):
    """Cria (ou apaga, com a opção desligada) a tarefa do Windows que abre o app quando o Windows desiste de desligar. Em 22/11/2026 o
    Windows fechou o app ao tentar reiniciar, desistiu, e o app ficou 12 horas fechado. Um erro aqui nunca impede o app de abrir."""
    if sys.platform != "win32":
        return None
    import subprocess
    import modules.inicio_windows as inicio_windows  # Import local: só a abertura usa
    querer = config_mgr.get_config().get("reabrir_se_fechar_com_erro", True) if querer is None else querer
    try:
        feito = inicio_windows.ajustar_tarefa_de_reabrir(pasta, querer)
    except (OSError, subprocess.SubprocessError) as e:
        print_log(f"Não deu para {'criar' if querer else 'apagar'} a tarefa do Windows que reabre o app ({e.__class__.__name__}).")
        return None
    if feito:
        print_log("Tarefa do Windows criada: se o Windows desistir de desligar depois de fechar o app, ele abre de novo no ícone ao lado do "
                  "relógio." if querer else "Tarefa do Windows que reabria o app apagada (a opção está desligada).")
    cuidar_da_tarefa_de_entrar(pasta, querer)
    return feito

def cuidar_da_tarefa_de_entrar(pasta, querer=None):
    """Cria (ou apaga) a tarefa que, 5 minutos depois de você entrar no Windows, abre o app se ele não estiver aberto. Só existe com
    'Abrir o app junto com o Windows' e a reabertura ligados. Um erro aqui nunca impede o app de abrir."""
    if sys.platform != "win32":
        return None
    import subprocess
    import modules.inicio_windows as inicio_windows  # Import local: só a abertura e a chave usam
    querer = deve_abrir_depois_de_entrar() if querer is None else (querer and inicio_windows.ligado())
    try:
        feito = inicio_windows.ajustar_tarefa_de_entrar(pasta, querer)
    except (OSError, subprocess.SubprocessError) as e:
        print_log(f"Não deu para {'criar' if querer else 'apagar'} a tarefa do Windows que confere o app depois que você entra no Windows "
                  f"({e.__class__.__name__}).")
        return None
    if feito:
        print_log(f"Tarefa do Windows criada: {inicio_windows.MINUTOS_DEPOIS_DE_ENTRAR} minutos depois de você entrar no Windows, ela confere "
                  "se o app abriu e, se não, abre no ícone ao lado do relógio." if querer else
                  "Tarefa do Windows que conferia o app depois de entrar no Windows apagada (a abertura com o Windows ou a reabertura está "
                  "desligada).")
    cuidar_da_tarefa_de_conferir(pasta, querer)  # A conferência de 30 em 30 minutos segue as mesmas duas opções
    return feito

def cuidar_da_tarefa_de_conferir(pasta, querer=None):
    """Cria (ou apaga) a tarefa que, de 30 em 30 minutos, abre o app se ele e o guardião foram fechados juntos (em 05/12/2026 o app ficou a
    madrugada fechado assim). Só existe com 'Abrir o app junto com o Windows' e a reabertura ligados: sem abrir com o Windows, o app que
    ficou aberto ao desligar o PC não pode aparecer sozinho depois. Um erro aqui nunca impede o app de abrir."""
    if sys.platform != "win32":
        return None
    import subprocess
    import modules.inicio_windows as inicio_windows  # Import local: só a abertura e a chave usam
    querer = deve_abrir_depois_de_entrar() if querer is None else querer
    try:
        feito = inicio_windows.ajustar_tarefa_de_conferir(pasta, querer)
    except (OSError, subprocess.SubprocessError) as e:
        print_log(f"Não deu para {'criar' if querer else 'apagar'} a tarefa do Windows que confere se o app está aberto "
                  f"({e.__class__.__name__}).")
        return None
    if feito:
        minutos = inicio_windows.MINUTOS_ENTRE_CONFERENCIAS
        print_log(f"Tarefa do Windows criada: de {minutos} em {minutos} minutos, ela confere se o app está aberto e, se ele fechou sem você "
                  "sair pelo ícone, abre de novo no ícone ao lado do relógio." if querer else
                  "Tarefa do Windows que conferia se o app estava aberto apagada (a abertura com o Windows ou a reabertura está desligada).")
    return feito

def deve_abrir_depois_de_entrar():
    """Só com as duas opções ligadas: abrir junto com o Windows (o atalho) e reabrir se fechar com erro."""
    import modules.inicio_windows as inicio_windows  # Import local: só a abertura usa
    return bool(config_mgr.get_config().get("reabrir_se_fechar_com_erro", True)) and inicio_windows.ligado()

def foi_aberto_depois_de_entrar(argv=None):
    return ARGUMENTO_DEPOIS_DE_ENTRAR in (sys.argv if argv is None else argv)

def marcar_saida_normal(pasta):
    """Você fechou o app (Sair no ícone): o guardião não reabre."""
    import modules.guardiao as guardiao  # Import local: só o fechamento usa
    guardiao.marcar_saida_normal(pasta)

def marcar_abertura(pasta):
    """O app abriu: se ele sumir sem o seu Sair, a conferência de 30 em 30 minutos abre de novo."""
    import modules.guardiao as guardiao  # Import local: só a abertura usa
    guardiao.marcar_abertura(pasta)

def foi_reaberto(argv=None):
    return ARGUMENTO_REABERTO in (sys.argv if argv is None else argv)

def voce_tinha_saido(pasta):
    """O seu último Sair veio depois da última abertura do app: ele está fechado por vontade sua, e a tarefa do Windows que abre o app quando
    o Windows desiste de desligar não abre (o guardião e a conferência de 30 em 30 minutos já conferem isso antes de abrir). Sem a anotação
    de abertura (não deu para gravar), vale o de antes: abre."""
    import modules.guardiao as guardiao  # Import local: só a abertura usa
    estado = guardiao.ler_estado(pasta)
    return bool(estado.get("aberto_em")) and estado["aberto_em"] <= (estado.get("saida_normal_em") or 0)

AVISO_DEPOIS_DE_ENTRAR = ("O app não estava aberto alguns minutos depois de você entrar no Windows, então a tarefa do Windows abriu aqui no "
                          "ícone ao lado do relógio.")

AVISO_DE_REABERTO = ("O app tinha fechado de repente, e o guardião abriu de novo aqui no ícone ao lado do relógio. Se foi você que fechou "
                     "pelo Gerenciador de Tarefas, feche pelo ícone: botão direito > Sair.")
