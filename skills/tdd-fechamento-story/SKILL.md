---
name: tdd-fechamento-story
description: >-
  Fechamento da story na esteira TDD: revisão cruzada do diff da
  story (o revisor é sempre de outro fornecedor que o autor) e, só quando a
  story toca tela, auth ou dados, QA e segurança. Use quando o card pego for
  dos nós `revisao`, `qa` ou `seguranca`, ou quando o usuário pedir "revisão
  cruzada da story", "fechar a story", ou "/tdd-fechamento-story".
model: opus
metadata:
  esteira: tdd
  no: revisao
  papel: revisor
---

# Skill: tdd-fechamento-story (nós revisao · qa · seguranca)

Execute **só o nó do seu card**. `kanban` = `python3 .opennjord/tools/tdd/kanban.py`.
Os cards aparecem sozinhos quando a última task é entregue.

## Nó `revisao` — revisão cruzada, uma rodada
O `kanban` só entrega este card a um executor de **fornecedor diferente** do
autor principal do green (ex.: modelo da Anthropic escreveu, modelo da OpenAI
revisa). Em `copilot` e `cursor` o fornecedor é o do modelo configurado.

1. Diff da story: os commits das tasks (`kanban estado <story.md>` lista os SHAs).
2. Revise com cinco lentes, citando `path:linha`:
   - **Aceite:** cada critério de cada task tem teste que o prova?
   - **Testes:** testam comportamento? Algum passaria com a lógica errada?
   - **Contratos e regressão:** o que já existia continua valendo?
   - **Simplicidade:** há código que nenhum aceite pede?
   - **Segurança estática:** entrada validada, segredo, autorização.
3. Escreva os achados em `## Fechamento` no arquivo da story (cria a seção se
   não existir): `bloqueante` ou `sugestão`, com `path:linha`.
4. Conclua:
   ```bash
   kanban concluir <card> --no revisao --resultado pass --evidencia "0 bloqueantes, N sugestões"
   kanban concluir <card> --no revisao --resultado fail --evidencia "N bloqueantes: …"
   ```
   `fail` põe a story em `correcao`: cada bloqueante vira **task nova** pelo
   `/tdd-refinamento` (passa por red → … → entrega) e o fechamento roda de novo.
   Você não corrige o código.

## Nó `qa` — só existe se a story toca tela ou dados
Valide de verdade os critérios de aceite da story no ambiente local, com as
skills `qa-rpa` (executa) e depois `qa` (julga), no escopo desta story.
Evidência em `.spec/qa/sprint-NN-<tema>/`. Onde aquelas skills pedem o
`VERDICT` do review de código, vale o `revisao = pass` do estado desta story.
Conclua com `--no qa --resultado pass|fail`.

## Nó `seguranca` — só existe se a story toca auth ou dados
Execute `redteam` (alvo local/dev autorizado) e depois `seguranca` (julga), no
escopo desta story. Zero Crítico/Alto aberto → `pass`. Achados em
`## Fechamento`, sem segredo no texto. Conclua com
`--no seguranca --resultado pass|fail`.

## Depois
Tudo `pass` → a story fica `construida`. **Só o dono** marca
`kanban pronta <story.md> --por <nome>`.

## Não faz
- ❌ Revisar o próprio fornecedor. ❌ Corrigir código no fechamento.
- ❌ Segunda rodada de revisão sem correção. ❌ Rodar QA/segurança sem card.
