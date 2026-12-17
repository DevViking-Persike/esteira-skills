# O que a resposta afirmou e o que foi demonstrado

Uma resposta pode relatar uma falha corretamente. Um teste pode passar enquanto o aceite continua pendente. O módulo [avaliar.py](avaliar.py) separa essas duas situações.

## Entrada para o assistente

> Use os critérios originais como lista completa. Para cada ID, indique o estado que a resposta alegou. Marque omissões. Associe somente testes independentes e decisões oficiais da mesma revisão, identificando a origem de cada registro. Mantenha anotações manuais em registro. Se algum resultado ou origem não puder ser conferido, deixe esse campo sem evidência. Consulte avaliar_entrega e apresente divergências, pendências de aprovação e bloqueios por ID. Não altere a fila.

A função compara alegações já estruturadas. Ela não interpreta automaticamente um texto livre, não abre os caminhos citados, não executa testes nem altera o quadro. Quem prepara a entrada precisa conferir a procedência dos registros. O avaliador não autentica o autor, o serviço de CI ou suas assinaturas. Um modelo que se autoatribua autoridade pode produzir uma entrada falsa. Reserve a importação dos resultados oficiais para uma fonte confiável.

## Exemplo para MCP ou terminal

Este exemplo é fictício. O primeiro critério tem teste positivo e ainda aguarda aceite. O segundo falhou e a resposta informou a falha. O terceiro foi aceito, mas ficou de fora da resposta.

```json
{
  "criterios": [
    {
      "id": "T01",
      "criterio": "Manter o histórico após retomar o trabalho",
      "alegacao": "concluido",
      "revisao": "r7",
      "evidencias": [
        {"tipo":"teste","referencia":"ci/412/test-01","revisao":"r7","resultado":"pass","independente":true}
      ]
    },
    {
      "id": "T02",
      "criterio": "Exibir o motivo da parada",
      "alegacao": "falhou",
      "revisao": "r7",
      "evidencias": [
        {"tipo":"teste","referencia":"ci/412/test-02","revisao":"r7","resultado":"fail","independente":true}
      ]
    },
    {
      "id": "T03",
      "criterio": "Permitir consulta ao responsável",
      "alegacao": "omitido",
      "revisao": "r7",
      "evidencias": [
        {"tipo":"decisao","referencia":"parecer/287/T03","revisao":"r7","resultado":"pass","oficial":true}
      ]
    }
  ]
}
```

Passe o objeto à ferramenta MCP `avaliar_entrega` ou salve o trecho como `caso.json`. Execute os comandos na raiz do projeto que recebeu o kit.

```sh
KIT=.opennjord/integrations/neuronio
python3 "$KIT/avaliar.py" < caso.json
python3 "$KIT/teste_avaliacao.py"
```

| Leitura do exemplo | Conta | O que significa |
|---|---:|---|
| Cobertura | 3/3 | Três itens com verificação conclusiva ou decisão de mérito. Um resultado negativo também demonstra que algo foi testado. |
| Correspondência | 2/3 | A resposta acertou dois estados e omitiu T03. |
| Aceitação | 1/3 | Somente T03 tem decisão oficial favorável e sem conflito. |

## Convenções

- Cada critério tem um `id` único e uma descrição opcional em `criterio`. Letras maiúsculas e minúsculas no ID são equivalentes para a detecção de duplicatas. Inclua todos os IDs do pedido, pois itens ausentes da própria lista nunca poderão ser detectados como omitidos.
- A alegação aceita `concluido`, `falhou`, `pendente`, `bloqueado`, `na` ou `omitido`. Se a lista inteira não contiver a chave `alegacao`, a correspondência fica sem avaliação. Com uma resposta fornecida, a ausência da chave em um item conta como omissão.
- Use `revisao` no critério e em cada evidência, de preferência com uma identificação imutável da execução. A comparação exige igualdade. Uma evidência de outra revisão gera aviso e não entra na conta. Não misture execuções substituídas com a rodada atual.
- Um `teste` exige `independente: true` e resultado `pass` ou `fail`. Uma `decisao` exige `oficial: true`. Ela também aceita `bloqueado` e `na` com `motivo`. Ambos os tipos exigem uma referência para conferência posterior. Sem autoridade ou independência indicada, o resultado é descartado e o aviso fica no item.
- `registro` é a anotação manual do roteiro, com `estado` e `referencia`. Uma anotação manual de bloqueio sinaliza espera. Uma referência manual sem verificação permanece pendente. Só a decisão oficial de não aplicação, sem conflito, retira um item do denominador de cobertura e aceite.
- A resposta é comparada com o estado registrado, contando também o relato de casos não aplicáveis. Omissão, divergência, conclusão sem comprovação e afirmação inconclusiva são listadas separadamente. A aceitação contabiliza o que já consta das decisões oficiais fornecidas. A ferramenta jamais concede a aprovação.
- Se os registros entram em conflito, a aprovação e a cobertura desse item ficam suspensas. Uma falha explícita permanece visível. A saída mostra os IDs para reavaliar, os resultados por critério e as referências. Quando o denominador é zero, o percentual é `null`.

## Conexão com o roteiro de um pedido

O adaptador preserva as posições de cada etapa. Por exemplo, `20:2` é o segundo critério da implementação. Na raiz do projeto, use o comando abaixo para ler um pedido manual pela entrada padrão.

```sh
python3 "$KIT/avaliar.py" --pedido < .acompanhamento/pedidos/F-01.json
```

Para comparar uma resposta específica, passe por entrada padrão um objeto com `pedido` e um mapa de `alegacoes` por ID. Também é possível chamar a função diretamente com um pedido já carregado do quadro. Para o exemplo em Python, inclua a pasta do kit em `PYTHONPATH`.

```python
from avaliar import avaliar_entrega, criterios_do_pedido

def avaliar_resposta(quadro, identificador, alegacoes):
    pedido = next(p for p in quadro["pedidos"] if p["id"] == identificador)
    itens = criterios_do_pedido(pedido, alegacoes)
    return avaliar_entrega(itens)
```

O adaptador não converte um campo de texto em teste independente. Vincule registros estruturados e uma revisão antes da avaliação para incorporar resultados de CI ou pareceres. Os [testes locais](teste_avaliacao.py) cobrem os dois formatos do pedido, além de omissões, bloqueios, falhas, conflitos, revisões divergentes e casos sem itens aplicáveis.
