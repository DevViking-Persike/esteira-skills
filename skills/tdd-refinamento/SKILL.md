---
name: tdd-refinamento
description: >-
  Refina uma story da esteira TDD com um grupo de perguntas, em modo único, e
  sai com a lista de tasks pequenas (cada uma com critério de aceite), dúvidas e
  riscos, para o dono aprovar story e lista juntas. Também reajusta só as tasks
  afetadas quando uma task muda o plano. Use quando o usuário pedir "refinar a
  story", "quebrar a story em tasks", "reajustar as tasks", ou
  "/tdd-refinamento".
model: opus
metadata:
  esteira: tdd
  no: refinamento
  papel: refinador
---

# Skill: tdd-refinamento

Um modo só, por story. Não existe discovery de sprint nem documento de
discovery: tudo fica no arquivo da story
(`.spec/sprints/sprint-NN-<tema>/story-NN-<slug>.md`).
`kanban` = `python3 .opennjord/tools/tdd/kanban.py`.

## Entrada
Arquivo da story em status `refinamento` (ou `replanejando` / `correcao` — ver
"Reajuste").

## 1. Ler antes de perguntar
Leia a story e o código que ela toca. O que o código responde, responda você e
cite `path:linha` na tabela. Pergunte ao dono só o que o código não responde.

## 2. Grupo de perguntas (uma rodada, tudo de uma vez)
Faça de 5 a 9 perguntas, escolhidas destes sete eixos, sobre fatos e exemplos
concretos (nunca "você gostaria de…"):

1. **Resultado:** o que a pessoa consegue fazer depois que não conseguia antes?
2. **Exemplos:** dê duas entradas reais e a saída esperada de cada uma.
3. **Erro:** o que deve acontecer com entrada inválida, sem permissão, sem dado?
4. **Limites:** o que fica fora desta story?
5. **Regras:** que regra de negócio ou contrato existente não pode quebrar?
6. **Toca:** mexe em tela, em autenticação/autorização ou em dados persistidos?
7. **Pronto:** como o dono vai conferir que ficou certo?

Registre perguntas e respostas na tabela `### Perguntas e respostas`. Segunda
rodada só se uma resposta abrir dúvida que muda o aceite.

## 3. Escrever a lista de tasks
Em `## Tasks`, uma seção `### TNN — título` por task:

- **Pequena:** cabe em um commit e em um ciclo red→green→refactor; em geral um
  comportamento, até cerca de 5 arquivos.
- **Aceite verificável:** pelo menos um `- [ ] Dado … quando … então …`.
- **Entradas e saídas:** uma linha por caso; cada linha vira um teste no red.
- **Depende de** e **Escopo de escrita** preenchidos.
- `#### Documentação` fica vazia — quem preenche é o green/refactor.

Preencha `### Dúvidas em aberto` e `### Riscos` (cada risco aponta a task que o
trata) e marque `### Toca`.

**Sem lista, a story vira duas.** Se não der para chegar a tasks pequenas com
aceite (story grande demais, passa de ~7 tasks, ou as respostas não fecham),
não force: divida em duas stories (`kanban nova-story …`), diga ao dono onde
cortou e refine cada uma em separado.

## 4. Gravar e pedir aprovação
```bash
kanban tasks <story.md> --de - <<'JSON'
{"toca": {"tela": false, "auth": true, "dados": false},
 "tasks": [{"id": "T01", "titulo": "…", "depende_de": [], "escopo": ["src/x/**"]},
           {"id": "T02", "titulo": "…", "depende_de": ["T01"], "escopo": ["src/y/**"]}]}
JSON
```
Mostre ao dono a story e a lista **juntas** e peça uma aprovação só. Dúvida em
aberto que muda aceite impede o pedido. Com o "sim" do dono:

```bash
kanban aprovar <story.md> --por <nome do dono>
```
O `kanban` recusa lista vazia, task sem seção, task sem aceite e ciclo de
dependência. Depois disso a `/esteira-tdd` escolhe o modo e publica.

## Reajuste (uma task mudou o plano)
Status `replanejando`: alguma task concluiu com `replanejar`. Em
`kanban estado <story.md>` as afetadas aparecem como `replanejar`.

1. Leia o motivo no histórico da task.
2. Faça perguntas **só** sobre o que mudou.
3. Reescreva **só** as seções das tasks `replanejar`; acrescente tasks novas se
   preciso (`"remover": ["TNN"]` tira uma). Task entregue não muda — se o
   reajuste a atinge, vira task nova.
4. `kanban tasks …` (o `kanban` recusa mexer em task não afetada) e nova
   aprovação do dono com `kanban aprovar`.

Status `correcao` (a revisão, o QA ou a segurança reprovou): cada achado vira
task nova, com aceite, pelo mesmo caminho. Correção que não muda aceite pode
ser aprovada por quem orquestra, citando o achado em `--por`; se muda aceite,
quem aprova é o dono.

## Anti-patterns
- ❌ Perguntar o que o código responde. ❌ Aceite do tipo "testes verdes".
- ❌ Aprovar story sem lista, ou lista sem a story. ❌ Task "infra" sem aceite.
- ❌ Reescrever tasks não afetadas num reajuste.
