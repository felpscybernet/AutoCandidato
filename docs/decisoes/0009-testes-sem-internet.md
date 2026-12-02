# 0009. Testes sem internet, com servidores e páginas falsas

## Contexto

O app fala com Gmail (SMTP e IMAP), Gemini, Claude, Telegram, sites de vagas e WhatsApp Web, e os testes não podem enviar nada de verdade.

## Decisão

Servidores SMTP e IMAP em memória, cliente HTTP falso do Claude, página falsa do WhatsApp Web aberta no Chrome de verdade, e um ambiente de teste que troca os arquivos de configuração por temporários.

## Consequências

Mais de mil testes rodam em qualquer máquina, sem chave de API e sem tocar nos dados da pessoa. A página falsa precisa acompanhar o WhatsApp real, e as diferenças encontradas no uso real viram cenários novos.
