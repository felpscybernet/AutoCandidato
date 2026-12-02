"""Defesa para as objeções do recrutador. Quem estuda TI e se candidata a estoque, caixa ou recepção ouve 'por que esta vaga?' e 'você vai
sair quando achar algo na sua área?'. O app lista as objeções que combinam com a vaga e com os seus dados e sugere uma resposta honesta,
montada só com o que você escreveu (currículo, disponibilidade, região). Sem IA: você treina e ajusta com as suas palavras. Nada aqui é
enviado para ninguém."""
import re

from .utils import linha_unica, remover_acentos
import modules.config_manager as config_mgr

CATEGORIAS_FORA_DE_TI = ("Operacional", "Atendimento", "Administrativo")
_TI = re.compile(r"\b(?:sistemas de informacao|ciencia da computacao|analise e desenvolvimento|engenharia de software|tecnologia da informacao"
                 r"|\bti\b|programacao|desenvolvedor|suporte tecnico|redes de computadores)\b")


def _estuda_ti(fatos):
    return bool(_TI.search(remover_acentos(fatos or "").lower()))

def objecoes(vaga, fatos="", cfg=None, deslocamento=None):
    """[(objeção, por que aparece, resposta sugerida)] para esta vaga. `fatos` é o seu currículo mais o 'sobre mim' do robô;
    `deslocamento` é o rótulo da estimativa de distância (ex.: '1h30 de ônibus'), se houver."""
    cfg = cfg or config_mgr.get_config()
    categoria = vaga.get("categoria") or ""
    cargo = linha_unica(vaga.get("cargo") or vaga.get("vaga")) or "esta vaga"
    lista = []
    if categoria in CATEGORIAS_FORA_DE_TI and _estuda_ti(fatos):
        lista.append(("Você estuda TI. Por que quer trabalhar como " + cargo + "?",
                      "A vaga não é de TI e o seu currículo fala de TI.",
                      f"Preciso começar a trabalhar agora e quero fazer bem o trabalho de {cargo}. O que estudo ajuda no dia a dia: organização, "
                      "facilidade com sistemas e com o computador e vontade de resolver problemas. Encaro esta vaga como trabalho de verdade, não "
                      "como passagem."))
        lista.append(("Você vai sair quando aparecer uma vaga na sua área?",
                      "É a dúvida mais comum com quem estuda outra coisa.",
                      "Meu objetivo é crescer onde eu estiver. Se a empresa tiver espaço para quem conhece tecnologia no futuro, ótimo, mas hoje "
                      "o meu compromisso é com esta função e com a equipe."))
    disponibilidade = linha_unica(cfg.get("minha_disponibilidade"))
    if disponibilidade or re.search(r"(?i)escala|turno|sábado|domingo|noite|plant", vaga.get("texto") or ""):
        lista.append(("Você consegue cumprir a escala e os horários?",
                      "A vaga fala de escala ou horários, ou você estuda.",
                      f"Sim. Minha disponibilidade é: {disponibilidade}." if disponibilidade
                      else "Preencha a sua disponibilidade em Configurações > Vagas > Seus dados para a resposta sair com ela."))
    regiao = linha_unica(cfg.get("minha_regiao"))
    if deslocamento or regiao:
        lista.append(("Você mora longe daqui. Como vai chegar todo dia?",
                      f"Deslocamento estimado: {deslocamento}." if deslocamento else "Você mora fora do Plano Piloto.",
                      (f"Moro em {regiao} e já conheço o trajeto. " if regiao else "Já conheço o trajeto. ")
                      + "Chego no horário: me organizo para sair com folga e tenho como chegar mesmo em dia de imprevisto."))
    if not re.search(r"(?i)experi[eê]ncia|trabalhei|atuei", fatos or ""):
        lista.append(("Você não tem experiência nesta função.",
                      "O seu currículo não mostra experiência anterior.",
                      "Aprendo rápido e gosto de aprender do jeito da empresa. Nas atividades que já fiz, sempre cumpri horário e combinados."))
    return lista

def texto_para_treinar(lista):
    return "\n\n".join(f"❓ {pergunta}\n({motivo})\n💬 {resposta}" for pergunta, motivo, resposta in lista)
