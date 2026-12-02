# 0010. Envio no máximo uma vez

## Contexto

Se o Windows reinicia ou o app trava no meio de um envio, a nova tentativa pode mandar o currículo de novo, e currículo repetido parece robô.

## Decisão

O e-mail é gravado como 'em andamento' com o Message-ID antes de sair; depois de uma queda, o app procura esse Message-ID na pasta Enviados antes de qualquer nova tentativa. No WhatsApp, o envio que já tinha começado vira 'resultado incerto' e espera a pessoa conferir.

## Consequências

Nenhum envio duplicado por queda. Às vezes a pessoa precisa conferir uma conversa à mão.
