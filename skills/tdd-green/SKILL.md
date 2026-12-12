---
name: tdd-green
description: >-
  Nó green da esteira TDD: escreve o mínimo de código de produção para os
  testes travados passarem, sem alterar os testes. Use quando o card pego for
  do nó `green`, ou quando o usuário pedir "fazer os testes passarem", "green
  da task", ou "/tdd-green".
model: sonnet
metadata:
  esteira: tdd
  no: green
  papel: implementador
---

# Skill: tdd-green (nó green · papel implementador)

Você faz os testes do red passarem com o **mínimo** de código.
`kanban` = `python3 .opennjord/tools/tdd/kanban.py`.

## Entrada
O card, a seção da sua task no arquivo da story e os testes travados
(`kanban verificar-testes <story.md> <TNN>` lista quantos são).

## Passos
1. Leia os testes: eles são a especificação. Implemente só o que eles exigem,
   dentro do **escopo de escrita** da task e na camada certa.
2. **Nunca edite a expectativa para caber no código.** Os arquivos de teste
   estão travados; o `kanban` recusa a conclusão se mudarem.
3. Rode `comandos.teste` (todos): tudo verde, sem regressão.
4. Preencha `#### Documentação` da task: o que mudou, como usar, decisões
   tomadas. É a única documentação da task.
5. Conclua:
   ```bash
   kanban concluir <card> --no green --resultado pass \
     --evidencia "<comando> → N passando, 0 falhando"
   ```

## Quando não passa
- **O teste está errado** (contradiz o aceite, testa detalhe impossível):
  `--resultado fail --dono red --evidencia "<qual teste e por quê>"`. Não
  conserte o teste você mesmo.
- **Não conseguiu verde:** `--resultado fail` (volta para o green, conta volta).
- **A implementação exige mudar o plano** (outra task, outro contrato, fora do
  escopo de escrita): desfaça o que escreveu e
  `--resultado replanejar --motivo "…"`.

## Não faz
- ❌ Tocar em teste travado. ❌ Refatorar (é o próximo nó).
- ❌ Código além do que os testes pedem. ❌ Commit (é o nó entrega).
