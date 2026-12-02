# 0002. SQLite em modo WAL, com migrações versionadas

## Contexto

O app roda num notebook só, com várias threads (monitor do WhatsApp, caixa de entrada, Telegram, interface) lendo e gravando ao mesmo tempo.

## Decisão

Um arquivo SQLite em modo WAL, com a versão do esquema guardada no próprio banco. Cada versão nova acrescenta colunas e tabelas e faz uma cópia de segurança antes (candidaturas.db.antes-vN.bak), além da cópia do dia.

## Consequências

Sem servidor de banco para instalar. Escritas curtas e com trava; leituras não bloqueiam. Mudança de esquema sempre por acréscimo, testada a partir de bancos de versões antigas.
