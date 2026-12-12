---
name: tdd-red
description: >-
  Nó red da esteira TDD: escreve os testes da task antes do código e prova que
  falham por assertiva (não por erro de compilação ou de import), depois trava
  os arquivos de teste. Use quando o card pego for do nó `red`, ou quando o
  usuário pedir "escrever os testes primeiro", "fazer o red da task", ou
  "/tdd-red".
model: sonnet
metadata:
  esteira: tdd
  no: red
  papel: testador
---

# Skill: tdd-red (nó red · papel testador)

Você escreve **testes**. Não escreve código de produção.
`kanban` = `python3 .opennjord/tools/tdd/kanban.py`.

## Entrada
O card (`kanban pegar`) e, no arquivo da story, **só a seção da sua task**
(aceite + tabela de entradas e saídas). Comandos em `.spec/tdd/config.json`.

## Passos
1. **Um teste por linha** da tabela de entradas e saídas e por critério de
   aceite, incluindo os casos de erro. O teste descreve comportamento
   observável, não a implementação.
2. Se o símbolo testado ainda não existe, crie só o **esqueleto** (assinatura
   com corpo vazio) para o teste compilar. Esqueleto não tem lógica.
3. Rode `comandos.teste_arquivos` nos arquivos novos. **Red válido:** cada
   teste novo falha, e falha por **assertiva** (esperado × obtido). Erro de
   compilação, de import, de sintaxe ou exceção "não implementado" **não**
   conta — ajuste até a falha ser de assertiva.
4. Rode `comandos.teste`: os testes que já existiam continuam passando.
5. Trave os testes e conclua:
   ```bash
   kanban travar-testes <story.md> <TNN> <arquivo de teste>…
   kanban concluir <card> --no red --resultado pass \
     --evidencia "<comando> → N falhando por assertiva; ex.: <mensagem de uma falha>"
   ```

## Modo reforço (card com `reforco: true`)
A mutação reprovou e voltou para você. Os mutantes vivos estão na evidência do
nó `mutacao`, no histórico da task.
1. Para cada mutante vivo, escreva um teste que **passa no código atual** e
   falharia com a troca do mutante. Para conferir, aplique a troca à mão, veja
   o teste falhar por assertiva e desfaça.
2. `kanban travar-testes` de novo (atualiza a trava) e `concluir … pass`. O
   fluxo vai direto para complexidade e mutação.

## Quando não passa
- **Teste novo já passa de primeira:** o comportamento já existe ou o teste não
  testa nada. Se já existe, `--resultado replanejar --motivo "…"`.
- **Aceite ambíguo ou contraditório:** `--resultado replanejar --motivo "…"`.
  Antes, deixe a árvore de trabalho limpa (desfaça o que escreveu).
- **Não conseguiu red válido:** `--resultado fail --evidencia "…"` (volta para
  o próprio red e conta uma volta).

## Não faz
- ❌ Lógica de produção. ❌ Teste que confere detalhe interno (mock de tudo).
- ❌ Concluir sem travar os testes. ❌ Mexer em teste de outra task.
