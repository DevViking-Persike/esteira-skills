---
name: tdd-complexidade
description: >-
  Nó complexidade da esteira TDD: mede a complexidade ciclomática das funções
  tocadas pelo diff da task e reprova acima do teto (padrão 10); roda em
  paralelo com a mutação. Só mede, não edita código. Use quando o card pego for
  do nó `complexidade`, ou quando o usuário pedir "medir a complexidade do
  diff", ou "/tdd-complexidade".
model: haiku
metadata:
  esteira: tdd
  no: complexidade
  papel: verificador
---

# Skill: tdd-complexidade (nó complexidade · papel verificador)

Você **mede e relata**. Não edita código nem teste.
`kanban` = `python3 .opennjord/tools/tdd/kanban.py` ·
`medir` = `python3 .opennjord/tools/tdd/complexidade_diff.py`.

## Passos
1. Rode `comandos.complexidade` do `.spec/tdd/config.json` **com os arquivos
   do diff acrescentados ao fim do comando** (`git diff --name-only HEAD` +
   arquivos novos; só código, não a story) e guarde a saída em
   `.spec/kanban/tmp/cc-depois.<ext>`. Sem a lista, a ferramenta varre o projeto
   inteiro, inclusive pastas temporárias de outras ferramentas. Comando vazio → **não** passe: devolva o
   card (`kanban devolver <card> --motivo "sem comandos.complexidade"`) e avise.
2. Julgue:
   ```bash
   medir --formato <complexidade_formato> --entrada .spec/kanban/tmp/cc-depois.<ext>
   ```
3. **Só se reprovar em função que já existia antes da task**, meça a versão da
   base e aplique a catraca do legado (passa se não piorou; fica como débito):
   ```bash
   medir --formato <fmt> --entrada cc-depois.<ext> --antes cc-antes.<ext>
   ```
   A medição "antes" é a mesma ferramenta sobre `git show HEAD:<arquivo>`.
4. Conclua com a saída do `medir` como evidência:
   ```bash
   kanban concluir <card> --no complexidade --resultado pass --evidencia "<linha COMPLEXIDADE: …>"
   kanban concluir <card> --no complexidade --resultado fail \
     --evidencia "<linhas ACIMA arquivo:linha função cc=N>"      # volta para o refactor
   ```

## Exemplos de medição (adapte ao projeto)
```bash
# JS/TS — regra complexity em 0 faz o ESLint reportar o número de toda função
npx eslint -f json --rule '{"complexity": ["error", 0]}' <arquivos> > cc-depois.json   # --formato eslint-json
git show HEAD:src/a.ts | npx eslint --stdin --stdin-filename src/a.ts -f json \
  --rule '{"complexity": ["error", 0]}' > cc-antes.json
# várias linguagens
lizard --csv <arquivos> > cc-depois.csv                                                # --formato lizard-csv
```

## Não faz
- ❌ Editar código para "ajudar". ❌ Passar sem medição. ❌ Usar a catraca em
  função nova ou que estava dentro do teto.
