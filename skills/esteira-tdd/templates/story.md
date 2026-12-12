# {{TITULO}}

> **Story:** `{{STORY}}` · **Sprint:** `{{SPRINT}}`
> Um arquivo por story: a story, as tasks (com a documentação de cada uma) e o
> estado. O bloco de estado no fim é escrito só pelo `kanban.py`.

## Story
**Como** <quem> **quero** <o quê> **para** <resultado observável>.

**Fora do escopo:** <o que esta story não faz>

## Refinamento
### Perguntas e respostas
| # | Pergunta | Resposta | Quem respondeu |
|---|---|---|---|
| 1 | <preencher> | <preencher> | <dono \| código `path:linha`> |

### Dúvidas em aberto
- <preencher, ou — (dúvida que muda o aceite impede a aprovação)>

### Riscos
- <risco> → <o que a lista de tasks faz a respeito>

### Toca
- [ ] tela · [ ] auth · [ ] dados  <!-- marque também no `kanban.py tasks` -->

## Tasks
<!-- 1 task = 1 commit. Uma seção `### TNN — título` por task, na ordem. -->

### T01 — <título>
**Depende de:** — · **Escopo de escrita:** `<globs>`

**Aceite**
- [ ] **Dado** <estado> **quando** <ação> **então** <resultado observável>

**Entradas e saídas** (um teste por linha)
| Entrada | Saída esperada |
|---|---|
| <preencher> | <preencher> |

#### Documentação
<!-- preenchida por green/refactor: o que mudou, como usar, decisões. Não existe doc fora daqui. -->

## Estado
<!-- tdd:estado:inicio -->
```json
{}
```
<!-- tdd:estado:fim -->
