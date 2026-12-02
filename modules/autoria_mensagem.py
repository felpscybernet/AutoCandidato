"""Quem escreveu cada mensagem na conversa de um recrutador: você ou ele. O WhatsApp Web não marca isso de um jeito confiável (em 03/11/2026
a legenda do seu currículo virou "resposta do recrutador"), então a decisão junta sinais independentes. Quando eles discordam ou faltam,
o resultado é "incerto": a mensagem não vira resposta nem aciona o robô até você dizer quem escreveu."""

EU, OUTRO, INCERTO = "eu", "outro", "incerto"
# O texto que o app mandou decide sozinho. Os outros sinais somam pontos para um lado ou para o outro
PESOS_EU = {"marca": 2, "meu_nome": 2, "id_meu": 2, "entrega": 1, "direita": 1}
PESOS_OUTRO = {"nome_do_contato": 2, "id_dele": 2, "esquerda": 1}
DIFERENCA_QUE_DECIDE = 2  # Com sinais dos dois lados, um lado só ganha com esta folga
DESCRICAO = {"texto_enviado": "é um texto que o app mandou", "marca": "tem a marca invisível das suas mensagens", "meu_nome": "aparece com o seu nome",
             "id_meu": "o código da mensagem diz que é sua", "entrega": "tem sinal de entrega (tiques)", "direita": "fica à direita, como as suas",
             "nome_do_contato": "aparece com o nome ou o número do contato", "id_dele": "o código da mensagem diz que é do contato",
             "esquerda": "fica à esquerda, como as do contato"}


def decidir(sinais):
    """sinais: {nome do sinal: True/False}, com os nomes de DESCRICAO. Retorna (autor, motivos), em que autor é EU, OUTRO ou INCERTO."""
    if sinais.get("texto_enviado"):
        return EU, [DESCRICAO["texto_enviado"]]
    eu = sum(peso for nome, peso in PESOS_EU.items() if sinais.get(nome))
    outro = sum(peso for nome, peso in PESOS_OUTRO.items() if sinais.get(nome))
    motivos = [DESCRICAO[nome] for nome in (*PESOS_EU, *PESOS_OUTRO) if sinais.get(nome)]
    if eu and not outro or eu - outro >= DIFERENCA_QUE_DECIDE:
        return EU, motivos
    if outro and not eu or outro - eu >= DIFERENCA_QUE_DECIDE:
        return OUTRO, motivos
    return INCERTO, motivos or ["nenhum sinal de quem escreveu"]

def sinais_contraditorios(sinais):
    """Autoteste: numa mensagem que com certeza é sua (o texto é o que o app mandou), os outros sinais dizem que ela é do contato? Se sim,
    a forma como o WhatsApp Web desenha a página mudou e os sinais precisam de ajuste. Retorna os motivos, ou [] se está tudo certo."""
    autor, motivos = decidir({**sinais, "texto_enviado": False})
    return motivos if autor == OUTRO else []
