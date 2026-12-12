---
name: tdd-fechamento-sprint
description: >-
  Fechamento da sprint na esteira TDD: roda a mutação completa do projeto e
  escreve o relatório da sprint. É relatório, não gate — não bloqueia nada. Use
  quando o card pego for do nó `mutacao-completa`, ou quando o usuário pedir
  "fechar a sprint", "mutação completa", ou "/tdd-fechamento-sprint".
model: haiku
metadata:
  esteira: tdd
  no: mutacao-completa
  papel: verificador
---

# Skill: tdd-fechamento-sprint (nó mutacao-completa · papel verificador)

`kanban` = `python3 .opennjord/tools/tdd/kanban.py`. O card nasce com
`kanban fechar-sprint sprint-NN-<tema>` (exige todas as stories `construida`
ou `pronta`).

## Passos
1. Rode `comandos.mutacao_completa` do `.spec/tdd/config.json`. É demorado:
   rode em segundo plano e não segure outras stories por causa dele.
2. Escreva `.spec/sprints/sprint-NN-<tema>/relatorio-mutacao.md` — o único
   arquivo que a sprint tem além das stories:
   - nota geral e data; comando e versão da ferramenta;
   - nota por módulo/pasta, do pior para o melhor;
   - os 10 arquivos com mais sobreviventes (`arquivo`, vivos, sem cobertura);
   - comparação com o relatório da sprint anterior, se existir;
   - candidatos a story: módulos abaixo do piso, em uma linha cada.
3. Conclua:
   ```bash
   kanban concluir <card> --no mutacao-completa --resultado pass \
     --evidencia "nota geral N%; relatório em .spec/sprints/<sprint>/relatorio-mutacao.md"
   ```

## Regras
- **Não é gate:** nota baixa não reabre story nem impede a sprint de fechar.
  Vira candidato a story para o dono priorizar.
- Se a execução não terminar, registre isso no relatório (o que rodou, onde
  parou) e conclua mesmo assim — relatório parcial declarado é melhor que nenhum.
- ❌ Não edite código nem teste. ❌ Não crie outros documentos de sprint.
