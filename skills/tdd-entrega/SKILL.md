---
name: tdd-entrega
description: >-
  Nó entrega da esteira TDD: depois de complexidade e mutação aprovadas, faz a
  validação final e o commit único da task (1 task = 1 commit), registrando o
  SHA no estado da story. Use quando o card pego for do nó `entrega`, ou quando
  o usuário pedir "entregar a task", "commitar a task", ou "/tdd-entrega".
model: sonnet
metadata:
  esteira: tdd
  no: entrega
  papel: implementador
---

# Skill: tdd-entrega (nó entrega · papel implementador)

Fecha a task com **um** commit. Não faz push.
`kanban` = `python3 .opennjord/tools/tdd/kanban.py`.

## Passos
1. `kanban verificar-testes <story.md> <TNN>` — testes travados intactos.
2. `comandos.teste` (todos) verde, mais `comandos.build` e `comandos.lint` se
   estiverem preenchidos (vazio = o projeto não tem; diga isso na evidência).
3. Confira o diff (`git status`, `git diff HEAD`): tudo dentro do **escopo de
   escrita** da task; nenhum arquivo temporário (`.spec/kanban/` já é ignorado).
4. `#### Documentação` da task preenchida e fiel ao que ficou.
5. Um commit convencional com story e task; inclua o arquivo da story:
   ```bash
   git add <arquivos da task> <story.md>
   git commit -m "feat(<story>): TNN <título da task>"
   kanban concluir <card> --no entrega --resultado pass \
     --commit "$(git rev-parse HEAD)" --evidencia "testes/build/lint verdes"
   ```
   O `kanban` grava o SHA no estado depois do commit; essa atualização do
   arquivo da story entra no commit da task seguinte (ou no fechamento).

## Quando não passa
- **Validação final quebrou:** `--resultado fail --dono green --evidencia "…"`.
- **Problema só de entrega** (arquivo fora do escopo, doc vazia):
  corrija e conclua; se não der, `--resultado fail` (volta para a entrega).

## Não faz
- ❌ Dois commits para uma task, ou duas tasks num commit. ❌ `git push`.
- ❌ `--no-verify`. ❌ Mudar código ou teste além de corrigir a própria entrega.
