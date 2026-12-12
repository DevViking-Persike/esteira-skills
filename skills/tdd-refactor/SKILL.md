---
name: tdd-refactor
description: >-
  Nó refactor da esteira TDD: limpa o código da task sem mudar comportamento,
  com os testes verdes e complexidade ciclomática no teto (padrão 10) em toda
  função tocada. Use quando o card pego for do nó `refactor`, ou quando o
  usuário pedir "refatorar a task", "baixar a complexidade", ou
  "/tdd-refactor".
model: sonnet
metadata:
  esteira: tdd
  no: refactor
  papel: implementador
---

# Skill: tdd-refactor (nó refactor · papel implementador)

Mesmo comportamento, código melhor.
`kanban` = `python3 .opennjord/tools/tdd/kanban.py`.

## Entrada
O card, a seção da task e o diff da task (`git diff HEAD`). Se você chegou
aqui por uma volta, a evidência do nó que reprovou (complexidade ou mutação)
está no histórico da task — comece por ela.

## Passos
1. Refatore **só o que a task tocou**: nomes, duplicação, função longa,
   condicionais aninhadas. Passos pequenos, rodando `comandos.teste` a cada um.
2. **Complexidade ≤ teto** (`teto_complexidade`, padrão 10) em toda função
   tocada. Meça você mesmo com `comandos.complexidade` **só nos arquivos do
   diff** (`git diff --name-only HEAD` + arquivos novos) antes de concluir — sem
   a lista, a ferramenta varre o projeto inteiro, inclusive pastas temporárias.
   O nó `complexidade` mede de novo, de forma independente.
   - Função **antiga** que já estava acima do teto: não pode piorar. Baixar é
     bem-vindo, mas não é exigido nesta task; registre o débito na documentação.
3. **Volta da mutação com código morto:** remova o trecho que nenhum teste
   alcança. Se o mutante vivo é equivalente (nenhum teste possível o
   distingue), marque a exclusão **no código**, com o mecanismo da ferramenta
   e o motivo (ex.: `// Stryker disable next-line <mutador>: <motivo>`), e
   cite na documentação da task.
4. Testes travados intactos; `comandos.teste` verde.
5. Atualize `#### Documentação` se a refatoração mudou como se usa.
6. Conclua (sem nada a refatorar também é `pass`, diga isso na evidência):
   ```bash
   kanban concluir <card> --no refactor --resultado pass \
     --evidencia "testes verdes; maior complexidade tocada = N"
   ```

## Quando não passa
- **Não chega ao teto sem mudar comportamento:** `--resultado fail` (volta
  para o refactor, conta volta).
- **Refatorar quebrou um teste e a causa está na implementação:**
  `--resultado fail --dono green`.
- **Só resolve mexendo fora do escopo de escrita:** `--resultado replanejar`.

## Não faz
- ❌ Comportamento novo. ❌ Tocar em teste travado. ❌ Refatorar código que a
  task não tocou. ❌ Excluir mutante sem motivo escrito.
