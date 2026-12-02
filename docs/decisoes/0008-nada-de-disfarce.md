# 0008. Nada de contornar CAPTCHA nem de disfarçar o robô

## Contexto

LinkedIn e outros sites proíbem automação nos termos de uso, e contornar verificações é desonesto e arriscado para a conta.

## Decisão

Os robôs do LinkedIn são opcionais, desligados por padrão, usam o login que a pessoa faz à mão e param em qualquer verificação. O app nunca contorna CAPTCHA, não esconde que é automação e não preenche formulários de sites de vagas: quem envia é a pessoa.

## Consequências

Menos automação do que seria possível. Em troca, a conta da pessoa não corre riscos escondidos.
