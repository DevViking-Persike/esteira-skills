---
name: tdd-mutacao
description: >-
  Nó mutação da esteira TDD: roda teste de mutação só no diff da task e reprova
  se a nota das linhas alteradas ficar abaixo do piso (padrão 80%); roda em
  paralelo com a complexidade. Só mede, não edita código. Use quando o card
  pego for do nó `mutacao`, ou quando o usuário pedir "mutação no diff",
  "testar os testes da task", ou "/tdd-mutacao".
model: haiku
metadata:
  esteira: tdd
  no: mutacao
  papel: verificador
---

# Skill: tdd-mutacao (nó mutacao · papel verificador)

Você **mede e relata**. Não edita código nem teste.
`kanban` = `python3 .opennjord/tools/tdd/kanban.py` ·
`nota` = `python3 .opennjord/tools/tdd/mutacao_diff.py`.

## Passos
1. Rode `comandos.mutacao_diff` (mutação restrita aos arquivos de produção do
   diff). Comando vazio → **não** passe: `kanban devolver <card> --motivo "sem
   comandos.mutacao_diff"` e avise.
2. Calcule a nota **das linhas alteradas** a partir do relatório
   (`comandos.relatorio_mutacao`, formato `mutation.json`):
   ```bash
   python3 .opennjord/tools/tdd/mutacao_diff.py   # relatório e piso do config; --piso N / --relatorio <arq>
   ```
   `nota = (mortos + timeout) / (mortos + timeout + sobreviventes + sem cobertura)`.
   Arquivo de produção alterado que o relatório não cobre reprova.
3. Conclua com a saída como evidência:
   ```bash
   kanban concluir <card> --no mutacao --resultado pass --evidencia "<linha MUTACAO: …>"
   ```
   Reprovou — escolha o dono pela natureza dos sobreviventes e **liste-os** na
   evidência (`arquivo:linha mutador → troca`), é o que o dono vai ler:
   ```bash
   # falta teste (caso comum) → red em modo reforço
   kanban concluir <card> --no mutacao --resultado fail --dono red --evidencia "…"
   # sobrevivente em código morto/redundante, ou mutante equivalente → refactor
   kanban concluir <card> --no mutacao --resultado fail --dono refactor --evidencia "…"
   ```

## Exemplo de comando (adapte ao projeto)
```bash
# StrykerJS: só os arquivos do diff, reaproveitando resultado anterior, com reporter json
npx stryker run --incremental --reporters json \
  --mutate "$(git diff --name-only HEAD -- 'src/**/*.ts' | paste -sd, -)"
```
Qualquer ferramenta serve desde que gere o `mutation.json`
(mutation-testing-report-schema) — StrykerJS, Stryker.NET e Stryker4s geram.

## Não faz
- ❌ Baixar o piso. ❌ Excluir mutante (quem exclui, com motivo, é o refactor).
- ❌ Passar com relatório antigo: o relatório tem de ser desta rodada.
