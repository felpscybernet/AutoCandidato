"""Gera o instalador do AutoCandidato para outras pessoas: a pasta do programa (PyInstaller) e o instalador "Avançar, Avançar, Concluir"
(Inno Setup 6), que cria o atalho no Menu Iniciar e aparece em "Adicionar ou remover programas".

Uso, na pasta do código:   python scripts/gerar_instalador.py [--saida PASTA]
Precisa do PyInstaller no Python que roda este script (pip install pyinstaller) e do Inno Setup 6 (https://jrsoftware.org/isdl.php).
Antes de montar o instalador, o script confere o programa gerado: roda uma cópia dele com --conferir-pacotes (cada parte carrega, o cofre
de senhas é o do Windows, o Selenium Manager veio junto) e procura arquivos de dados pessoais, que não podem ir junto."""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOME = "AutoCandidato"
# Arquivos que só existem com os dados de alguém: se aparecerem na pasta do programa, o instalador não é montado
DADOS_PESSOAIS = ("config.json", "profiles.json", "email_templates.json", "blocked_emails.json", "guardiao.json", "atualizacao.json", "log_envios.csv")
EXTENSOES_PESSOAIS = (".db", ".db-wal", ".log", ".pdf", ".docx")
ARQUIVO_DO_CLIENTE = "cliente_google.json"  # O mesmo nome que o modules/gmail_oauth.py procura ao lado do programa


def versao():
    with open(os.path.join(RAIZ, "main_app.py"), encoding="utf-8") as arquivo:
        return re.search(r'^APP_VERSAO = "([^"]+)"', arquivo.read(), re.MULTILINE).group(1)

def achar_iscc():
    """O compilador do Inno Setup 6: no PATH, na instalação só para o usuário ou na de todos os usuários."""
    candidatos = [os.path.join(os.environ.get(variavel, ""), *partes) for variavel, partes in (
        ("LOCALAPPDATA", ("Programs", "Inno Setup 6", "ISCC.exe")), ("ProgramFiles(x86)", ("Inno Setup 6", "ISCC.exe")),
        ("ProgramFiles", ("Inno Setup 6", "ISCC.exe")))]
    return shutil.which("ISCC") or next((c for c in candidatos if os.path.isfile(c)), None)

def dados_pessoais_em(pasta):
    """Arquivos com cara de dados de alguém dentro de `pasta` (o .spec já não embute nenhum: esta é a segunda trava)."""
    return sorted(os.path.relpath(os.path.join(raiz, nome), pasta) for raiz, _, nomes in os.walk(pasta) for nome in nomes
                  if nome.lower() in DADOS_PESSOAIS or nome.lower().endswith(EXTENSOES_PESSOAIS))

def incluir_cliente_google(programa, caminho):
    """Põe ao lado do .exe o cliente OAuth do app (o JSON baixado do Google Cloud), se o arquivo existir: com ele, quem instala entra no
    Gmail pelo botão 'Entrar com o Google', sem senha de app. Ele nunca vai para o repositório (está no .gitignore)."""
    if not (caminho and os.path.isfile(caminho)):
        return False
    shutil.copy(caminho, os.path.join(programa, ARQUIVO_DO_CLIENTE))
    return True

def conferir_programa(pasta_do_programa):
    """Roda uma cópia do programa com --conferir-pacotes numa pasta temporária (o log que ele grava não pode cair no instalador).
    Devolve (passou, relatório)."""
    with tempfile.TemporaryDirectory(prefix="conferir_autocandidato_", ignore_cleanup_errors=True) as temporaria:
        copia = os.path.join(temporaria, NOME)
        shutil.copytree(pasta_do_programa, copia)
        relatorio = os.path.join(temporaria, "conferencia.txt")
        resultado = subprocess.run([os.path.join(copia, f"{NOME}.exe"), "--conferir-pacotes", relatorio], timeout=300)
        if not os.path.exists(relatorio):
            return False, "O programa não gravou o relatório: ele fechou com erro antes de conferir (veja o autocandidato.log da cópia)."
        with open(relatorio, encoding="utf-8") as arquivo:
            return resultado.returncode == 0, arquivo.read()

def main(argv=None):
    parser = argparse.ArgumentParser(description="Gera o instalador do AutoCandidato.")
    parser.add_argument("--saida", default=os.path.join(RAIZ, "instalador", "saida"), help="pasta do resultado (padrão: instalador/saida)")
    parser.add_argument("--cliente-google", default=os.path.join(RAIZ, ARQUIVO_DO_CLIENTE),
                        help="o cliente OAuth do app (JSON baixado do Google Cloud), para o login do Google sem senha de app")
    args = parser.parse_args(argv)
    saida = os.path.abspath(args.saida)
    iscc = achar_iscc()
    if not iscc:
        sys.exit("Inno Setup 6 não encontrado. Instale de https://jrsoftware.org/isdl.php e rode de novo.")
    dist = os.path.join(saida, "dist")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--workpath", os.path.join(saida, "build"),
                    "--distpath", dist, os.path.join(RAIZ, f"{NOME}.spec")], cwd=RAIZ, check=True)
    programa = os.path.join(dist, NOME)
    proibidos = dados_pessoais_em(programa)
    if proibidos:
        sys.exit("Arquivos de dados dentro do programa (o instalador não foi montado):\n" + "\n".join(proibidos))
    print("Login do Google: " + ("incluído" if incluir_cliente_google(programa, args.cliente_google)
                                 else "não incluído (quem instalar usa a senha de app)"))
    passou, relatorio = conferir_programa(programa)
    print(relatorio)
    if not passou:
        sys.exit("O programa gerado não passou na conferência (veja acima). O instalador não foi montado.")
    subprocess.run([iscc, f"/DVersao={versao()}", f"/DPastaDoApp={programa}", f"/DSaida={saida}",
                    os.path.join(RAIZ, "instalador", f"{NOME}.iss")], check=True)
    print(f"Pronto: {os.path.join(saida, f'{NOME}-Setup-{versao()}.exe')}")


if __name__ == "__main__":
    main()
