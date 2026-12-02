# 0005. Só bibliotecas puras e a biblioteca padrão

## Contexto

No Windows 11 da pessoa, o Controle Inteligente de Aplicativos bloqueou bibliotecas com partes compiladas não reconhecidas.

## Decisão

Preferir a biblioteca padrão (planilhas .xlsx e PDF escritos à mão, sqlite3, urllib, ast) e pacotes puros. Ferramentas compiladas (ruff, mypy, pip-audit) rodam só no GitHub Actions.

## Consequências

Menos dependências para quebrar. Algumas coisas ficam mais simples do que seriam com uma biblioteca pronta, e os testes de propriedade usam um gerador próprio com semente fixa em vez do Hypothesis.
