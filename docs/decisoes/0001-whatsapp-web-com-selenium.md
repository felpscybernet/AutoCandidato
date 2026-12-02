# 0001. WhatsApp Web com Selenium, e não API não oficial

## Contexto

As vagas chegam pelo WhatsApp (a mãe encaminha, grupos de vagas) e vários recrutadores pedem o currículo por lá. A API oficial do WhatsApp Business é para empresas, e as bibliotecas não oficiais imitam o aplicativo e põem a conta em risco de banimento.

## Decisão

O app pilota o WhatsApp Web no Chrome com o perfil do próprio app, com a sessão que a pessoa abre lendo o QR Code. Limites de envio (5 por hora, 10 por dia, 7h às 21h), pausa automática em qualquer aviso de risco e um modo recuperação de 48 horas depois de uma pausa.

## Consequências

A página muda de tempos em tempos, então os seletores têm planos B, o app guarda uma fotografia limpa da página quando falha e os testes usam uma página falsa. O envio é mais lento que uma API, de propósito.
