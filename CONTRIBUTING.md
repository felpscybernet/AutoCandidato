# Como contribuir

## Preparar o ambiente
```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python main_app.py
```
Copie `config.example.json` para `config.json` e `profiles.example.json` para `profiles.json`. Esses dois arquivos ficam fora do Git.

## Rodar os testes
```
cd tests
python -m unittest discover -s . -p "test_*.py"
```
São 1767 testes, que levam cerca de 30 minutos, porque alguns abrem o Chrome numa página falsa do WhatsApp. Os testes não usam internet, não enviam nada e não tocam nos seus dados:
`tests/apoio.py` cria banco, log e perfil numa pasta temporária.

## Antes de publicar (faxina)
```
python faxina.py --verificar
```
Procura chaves, senhas, os seus dados, contatos de recrutadores do seu banco, CPF e arquivos que não podem ir para o GitHub, e mostra tudo
mascarado. Para rodar antes de cada commit (uma vez, depois do `git init`): `git config core.hooksPath .githooks`. O GitHub Actions roda a
mesma verificação. O que for exemplo vai para `faxina_permitidos.txt`; a sua lista particular (nomes da família, outros e-mails) fica em
`faxina_privado.txt`, que não vai para o Git. Nos testes, telefone de exemplo tem o assinante começando por 0000 (9 0000-NNNN):
`python faxina.py --anonimizar` troca os outros. Se algo já foi publicado, `python faxina.py --historico` mostra onde e como limpar.

## Adicionar um módulo
1. Crie `modules/nome.py` com uma frase no começo dizendo para que ele serve: o relatório do projeto usa essa frase.
2. Regra de negócio fica sem tela, em funções testáveis. Tela fica num módulo `_gui`.
3. Coluna nova no banco entra em `COLUNAS_NOVAS`, com `VERSAO_ESQUEMA` somado de 1. Tabela nova entra em `SCHEMA`.
4. Configuração nova entra em `DEFAULT_CONFIG` e em `SECOES_CONFIG`.
5. Cite o módulo na árvore do README: um teste confere.

## Commits
Mensagem curta, no imperativo, em português, dizendo o que muda para quem usa. Exemplo: `Corrige resposta de conta comercial que não entrava no funil`.

## Regras do projeto
- Nenhum dado pessoal nem segredo no repositório: a faxina roda antes de cada commit e no GitHub Actions.
- Mudança de comportamento vem com teste. Defeito achado no uso real vira teste com o texto real do anúncio ou da página.
- Leitor de texto novo (prazo, salário, página de site) é conferido com dados reais, só leitura, antes de entrar.
- A IA nunca inventa contato, experiência ou dado da empresa. O que não está escrito fica como "Não informado".
- Nada de burlar CAPTCHA, verificação ou bloqueio de site. O app respeita o `robots.txt` e não faz login por você.
- Tarefas em segundo plano não podem gastar o provedor de IA pago sem você ver.
- Publicar no LinkedIn pede um clique ou a chave do `post_automatico`, que vem desligada: o LinkedIn proíbe automatizar postagens. Os robôs do LinkedIn não escondem que o Chrome está sendo controlado e param em qualquer verificação. Os testes `TestNadaPublicaSozinho` e `TestSemDisfarce` garantem isso.
