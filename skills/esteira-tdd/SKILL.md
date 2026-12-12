---
name: esteira-tdd
description: >-
  Entrada da esteira TDD (sprint > story > tasks, 1 task = 1 commit). Prepara o
  projeto, chama o refinamento da story, escolhe o modo de execução (grafo ou
  loop linear) por critérios escritos, define o modelo padrão de cada papel e
  publica as tasks no kanban local de onde Claude Code, Codex e dsh pegam e
  executam. Use quando o usuário pedir "esteira TDD", "rodar a story em TDD",
  "publicar as tasks no kanban", "pegar um card", "trabalhar no kanban", ou
  "/esteira-tdd [iniciar|story|publicar|pegar|trabalhar|quadro|fechar]".
model: opus
metadata:
  esteira: tdd
  papel: orquestrador
---

# Skill: esteira-tdd (entrada)

Esta skill **orquestra**; ela não escreve teste nem código. Cada gate tem a sua
própria skill, e cada agente carrega **só a do gate que pegou**.

```
sprint (só uma pasta) > story (1 arquivo) > tasks (1 task = 1 commit)

story:  /tdd-refinamento ──aprovação humana (story + lista juntas)──► modo ──► kanban
task:   red ─► green ─► refactor ─►┬─ complexidade ─┬─► entrega (commit)
                                   └─ mutacao ──────┘
        falha volta ao nó dono · limite de voltas (padrão 3) · estourou, para
story:  revisão cruzada Claude ↔ Codex ─► QA / segurança (só se toca tela, auth ou dados)
sprint: mutação completa — relatório, não gate
```

Ferramenta única: `python3 .opennjord/tools/tdd/kanban.py <comando>` (abaixo,
`kanban`). O estado mora no **bloco de estado do arquivo da story**; só o
`kanban` escreve nele. O kanban (`.spec/kanban/`) é fila local e pode ser
reconstruído do estado com `kanban publicar`.

## 0. Preparar o projeto (uma vez)

```bash
python3 <dir desta skill>/scripts/kanban.py init
```

Cria `.spec/kanban/`, `.spec/tdd/config.json` e copia as ferramentas para
`.opennjord/tools/tdd/`. Depois preencha em `.spec/tdd/config.json`:

| Chave | O que é |
|---|---|
| `comandos.teste` / `teste_arquivos` | roda todos os testes / só os arquivos passados |
| `comandos.complexidade` + `complexidade_formato` | mede a complexidade (`eslint-json`, `lizard-csv` ou `tsv`) |
| `comandos.mutacao_diff` / `mutacao_completa` | mutação nos arquivos do diff / no projeto inteiro |
| `comandos.relatorio_mutacao` | onde a ferramenta grava o `mutation.json` |
| `fontes` / `testes` | globs do código de produção e dos testes |
| `limite_voltas`, `piso_mutacao`, `teto_complexidade` | padrão 3, 80, 10 |

Comando vazio = gate sem ferramenta: o nó para e pede o comando, **não** passa.

## 1. Modelos por papel (padrão)

Cada skill de gate declara o modelo no cabeçalho (`model:`, lido pelo Claude
Code). O padrão por papel e por executor está em `.spec/tdd/config.json`
(`papeis`); o card já sai com o modelo resolvido, e `kanban trabalhar` passa o
modelo para a CLI.

| Papel | Nós | Claude | Codex | dsh |
|---|---|---|---|---|
| orquestrador | entrada | opus | — | — |
| refinador | refinamento | opus | `gpt-6.3-astra` | — |
| testador | red | sonnet | `gpt-6.3-astra` | perfil |
| implementador | green, refactor, entrega | sonnet | `gpt-6.3-astra` | perfil |
| verificador | complexidade, mutacao, mutação completa | haiku | `gpt-6.3-astra` | perfil |
| revisor | revisão cruzada | opus | `gpt-6.3-astra` | — |
| qa / seguranca | fechamento condicional | sonnet / opus | `gpt-6.3-astra` | — |

`—` = esse executor não pega cards desse papel. `perfil` = o modelo é o do
perfil do dsh. Para trocar, edite `papeis` no config (e o `model:` da skill, se
quiser que o Claude Code interativo acompanhe).

**Contexto:** quem gerencia é o modelo (compactação automática). A esteira não
impõe teto de tokens. O que limita trabalho perdido é o **limite de voltas**. O
card e o bloco de estado bastam para retomar depois de uma compactação.

## 2. Story

```bash
kanban nova-story --sprint sprint-NN-<tema> --slug <slug> --titulo "…"
```

A sprint é só a pasta `.spec/sprints/sprint-NN-<tema>/`: sem discovery e sem
documento próprios. Em seguida rode **`/tdd-refinamento`** nessa story. A story
só sai de lá `aprovada` — story e lista de tasks aprovadas juntas pelo dono.

## 3. Escolher o modo (grafo ou loop linear)

Leia a story refinada e aplique os critérios. **Um critério G verdadeiro basta
para grafo; nenhum, loop.**

| # | Critério | Como conferir |
|---|---|---|
| G1 | Teste e implementação com autores diferentes | `papeis.testador` e `papeis.implementador` do config apontam para executores ou modelos diferentes **e** há mais de um executor disponível |
| G2 | Story sensível | `toca.auth` ou `toca.dados` marcado |
| G3 | Story longa | 4 tasks ou mais |
| G4 | Mutação do diff lenta | a última execução de `comandos.mutacao_diff` passou de 2 minutos (ou o dono informou) |

- **grafo:** um card por nó; cada nó é pego por um agente com a skill e o modelo
  do seu papel; complexidade e mutação rodam em paralelo.
- **loop linear:** um card por task; um único agente percorre os nós em
  sequência na mesma sessão.

Grave a escolha e o motivo — fica no estado:

```bash
kanban modo <story.md> grafo --motivo "G2: toca auth" --criterio G2
kanban modo <story.md> loop  --motivo "3 tasks, um executor, mutação do diff em 40s"
```

Mostre a escolha ao dono. **Dá para trocar** repetindo o comando enquanto a
story estiver aprovada e ainda não publicada; depois de publicada o `kanban`
recusa.

## 4. Publicar e executar

```bash
kanban publicar <story.md>          # põe no kanban a próxima task pronta
kanban quadro                       # colunas: a-fazer, fazendo, feito, parado
kanban estado <story.md>            # tasks × nós, voltas, commit
```

Uma task por vez por story (a medição "no diff" é a árvore de trabalho contra o
último commit). As seguintes entram sozinhas quando a anterior é entregue.

**Pegar um card** — vale igual para Claude Code, Codex e dsh:

```bash
kanban pegar --executor claude|codex|dsh     # atômico; imprime o card e a instrução
```

O card diz qual skill carregar, qual nó executar e o comando de conclusão.
Execute **só esse nó** e registre:

```bash
kanban concluir <card> --no <nó> --resultado pass|fail [--dono <nó>] --evidencia "…"
```

**Sem interação** — um laço por executor, em terminais separados:

```bash
kanban trabalhar --executor claude
kanban trabalhar --executor codex
kanban trabalhar --executor dsh
```

Ele pega o card, chama a CLI (`executores.<nome>.comando` do config, com
`{modelo}` e `{prompt}`) e, se o agente sair sem concluir, devolve o card (na
terceira devolução o card vai para `parado`). As permissões de cada CLI são as
que o dono configurou; esta esteira não as amplia.

### Loop linear (card de task, nó `*`)

Com o card em mãos, repita até a task ser entregue ou parar:

1. Veja o nó pendente (`kanban estado`; começa em `red`).
2. Carregue **só** a skill daquele nó (`tdd-red`, `tdd-green`, `tdd-refactor`,
   `tdd-complexidade`, `tdd-mutacao`, `tdd-entrega`) e execute-o.
3. `kanban concluir <card> --no <nó> --resultado …` e siga o campo `proximos`.
   Complexidade e mutação aparecem juntas: dispare as duas medições e conclua
   uma de cada vez.

## 5. Voltas, parada e replanejamento

- **Falha volta ao nó dono** (o `kanban` decide a rota; o gate só informa
  `--dono` quando há mais de um possível):

  | Falhou em | Volta para |
  |---|---|
  | red | red |
  | green | green · `red` se o teste está errado |
  | refactor | refactor · `green` se quebrou comportamento |
  | complexidade | refactor |
  | mutacao | `red` em modo reforço (falta teste) · `refactor` se o sobrevivente é código morto |
  | entrega | entrega · `green` se a validação final quebrou |

- **Limite de voltas** por nó dono (padrão 3). Na volta seguinte a task e a
  story ficam `parada` e o card vai para `parado`. Só o dono reabre:
  `kanban retomar <story.md> --por <nome> --motivo "…"`.
- **A task muda o plano** (aceite errado, falta outra task, dependência nova):
  o gate conclui com `--resultado replanejar --motivo "…"`. A task e as que
  dependem dela voltam ao `/tdd-refinamento`, que reajusta **só as afetadas**;
  as entregues não mudam.

## 6. Fechar

- **Story:** quando a última task é entregue, o `kanban` publica o card de
  revisão cruzada (`/tdd-fechamento-story`) e, se a story toca tela, auth ou
  dados, QA e segurança. Passou tudo → `construida`. Só o dono marca
  `kanban pronta <story.md> --por <nome>`.
- **Sprint:** `kanban fechar-sprint sprint-NN-<tema>` publica a mutação
  completa (`/tdd-fechamento-sprint`) — relatório, não bloqueia nada.

## Paradas humanas

| Quando | Comando |
|---|---|
| aprovar story + lista (e reajustes) | `kanban aprovar <story.md> --por <nome>` |
| limite de voltas estourado | `kanban retomar …` |
| story construída → pronta | `kanban pronta …` |

## Anti-patterns
- ❌ Editar o bloco de estado à mão. ❌ Executar nó sem card pego.
- ❌ Um agente carregando skills de vários gates no modo grafo.
- ❌ Trocar o modo depois de publicar. ❌ Tratar comando vazio como gate verde.
- ❌ Criar documento de sprint, de discovery ou de task fora do arquivo da story.
