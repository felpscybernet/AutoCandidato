# 0006. Registro de envios imutável

## Contexto

Quando um recrutador responde semanas depois, é preciso saber exatamente o que foi enviado: texto, currículo e anúncio.

## Decisão

Cada envio guarda uma cópia do que saiu numa tabela protegida por triggers que impedem UPDATE e DELETE.

## Consequências

O histórico não muda nem por engano do próprio app. Apagar de verdade só apagando o banco.
