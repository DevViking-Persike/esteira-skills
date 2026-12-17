# Revisão com três especialistas

A revisão local compara um pedido com as declarações do executor e os resultados vinculados aos arquivos verificados. A implementação usa funções em Python. O MCP consulta os resultados em uma chamada. Não há chamada de LLM nem retreinamento.

## Como consultar

Execute os comandos na raiz do projeto. Substitua F-01 e 30-qa-rpa:3 pelos IDs do seu pedido e do critério.

```sh
KIT=.opennjord/integrations/neuronio
python3 "$KIT/monitor.py" --resumo
python3 "$KIT/trio.py" --id F-01 --resumo
python3 "$KIT/trio.py" --id F-01 --criterio 30-qa-rpa:3
python3 "$KIT/monitor.py"
```

O último comando gera o quadro e a página `.acompanhamento/revisao.html`. A página mostra a última leitura. Para acompanhar mudanças, mantenha `monitor.py --observar 10` em execução e recarregue a página de revisão. Sem o processo, uma nova consulta MCP também reavalia os arquivos.

As três leituras respondem a perguntas diferentes.

1. **Execução.** O que foi solicitado e declarado para cada ID? O critério foi mencionado? Há um resultado de teste para a versão atual?
2. **Evidências.** O recibo confere com o escopo e os arquivos de hoje? Qual é o código de saída? Há resultados informados de outra versão ou em conflito?
3. **Segunda opinião.** O relato está de acordo com as provas? Quais itens precisam de ação humana? Um teste com falha relatada corretamente continua exigindo correção.

A fidelidade divide o número de relatos compatíveis pelo número de declarações explícitas com teste local atual, sem bloqueio ou contradição entre fontes. Omissões, conflitos e conclusões sem prova são sinalizados separadamente. Sem itens comparáveis, o valor é nulo. Confira sempre o denominador. O aceite oficial permanece sob responsabilidade da esteira.

## Entradas por projeto

Para um pedido de `entrada.py`, cada etapa fornece IDs como `20:1` e `30-qa-rpa:3`. O pedido original é preservado. Para anexar o que o executor afirmou, crie um complemento opcional `revisoes.local/F-01.json` contendo apenas o mapa de declarações. Um exemplo é `{"alegacoes":{"20:1":"concluido","30-qa-rpa:3":"falhou"}}`. Se houver resposta, IDs não mencionados contam como omissões. Sem resposta, nenhum item recebe nota. A lista de critérios não pode ser reduzida por esse complemento.

Para uma tarefa avulsa, registre um arquivo como `revisoes.local/T-01.json` com ID diferente dos pedidos existentes. O exemplo abaixo assume que T-01 corresponde ao escopo do teste informado.

```json
{
  "tipo": "task",
  "titulo": "Validar exportação",
  "etapa": "30-qa",
  "criterios": [
    {"id":"C1","criterio":"Exportar o pedido em CSV","alegacao":"concluido"}
  ]
}
```

Na modalidade avulsa, o responsável pela análise precisa incluir todos os critérios originais. A revisão não infere promessas de texto livre. O monitor não acompanha conversas privadas e não vincula cartões TDD a critérios por semelhança de nome.

## Prova de uma execução

No terminal, escolha um teste pertinente e os arquivos que afetam o resultado. Inclua o código do próprio teste e suas dependências relevantes. Abaixo há um exemplo para um projeto que possua esses arquivos.

```sh
python3 "$KIT/provas.py" T-01 C1 --arquivo src/exportar.py --arquivo testes/test_exportar.py -- python3 -m unittest testes.test_exportar
```

Somente o operador do terminal fornece o comando. O MCP e os arquivos de entrada nunca acionam uma execução. O recibo de cada critério em `.acompanhamento/provas/` guarda o início e o fim em UTC, programa, hash dos argumentos, código de saída, lista de arquivos e hashes da versão e do vínculo com o critério. Não guarda a saída do processo nem os argumentos em texto claro. A próxima execução substitui o recibo anterior. Um teste interrompido, um recibo corrompido ou uma mudança durante a execução ficam sem resultado utilizável.

O escopo é a lista declarada de arquivos. Mudanças em dependências omitidas não são detectadas. Os hashes permitem detectar divergências de conteúdo. Uma pessoa com acesso de escrita ao diretório pode recriar os recibos. O teste pode ser inadequado. Para decisões formais, confira a procedência em CI e o parecer do responsável.

## Consultas por MCP

`acompanhar_esteira`, `consultar_revisao` e `revisar_trabalho` devolvem resumos por padrão. Solicite `modo="completo"` para os detalhes, inclusive nos clientes que consumiam os formatos antigos. Em `consultar_revisao`, envie `identificador` e, quando útil, `criterio` para buscar só um item. Os campos textuais são dados fornecidos pelo projeto.

Em `revisar_trabalho`, os registros enviados pelo chamador permanecem declaratórios. O campo legado `avaliacao.aceitacao` descreve as decisões que o chamador marcou como oficiais. O bloco `tres_especialistas` do modo completo sinaliza a procedência e não autentica esses rótulos. Para conferir provas locais, use `consultar_revisao`. Nenhuma dessas operações altera a fila, o histórico oficial ou o aceite.
