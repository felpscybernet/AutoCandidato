# 0004. A IA atrás de um ponto único, com máscara e cota

## Contexto

O app usa o Gemini (grátis) e, se a pessoa quiser, o Claude. Na cota grátis, o que se envia pode ser lido por revisores, e a cota do dia acaba.

## Decisão

Todo pedido passa por ia_cliente: escolhe o provedor, troca se um falhar (só quando é permitido gastar o pago), mascara e-mails, telefones, CPF e o nome antes de enviar e devolve os valores na resposta, tira contato inventado e guarda parte da cota para responder recrutadores.

## Consequências

Um lugar só para regras de privacidade e de custo. Os testes conferem que nenhum outro módulo chama os clientes das IAs (com duas exceções documentadas: Configurações e Diagnóstico).
