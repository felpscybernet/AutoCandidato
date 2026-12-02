# 0003. Trabalho pesado fora da janela, resultado pela fila do Tkinter

## Contexto

O Tkinter só pode ser mexido pela thread principal, e ler o Gmail, chamar a IA ou pilotar o Chrome travaria a janela.

## Decisão

Tudo o que demora roda em threads (executar_em_thread) e devolve o resultado para a janela por uma fila consumida pela thread principal (na_ui).

## Consequências

A janela não congela. As funções de regra ficam sem nada de interface, o que permite testar sem janela e chamar pelo celular (Telegram).
