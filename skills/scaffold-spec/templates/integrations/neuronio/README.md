# Acompanhamento opcional da esteira

O monitor lê o trabalho registrado no projeto. Funciona com a biblioteca padrão do Python 3.10 ou posterior, sem contas, serviços externos ou modelo de linguagem. Sua instalação não altera o fluxo de aprovação.

## Revisão por critério

O [guia dos três especialistas](TRIO.md) apresenta a revisão, o registro local de testes e o resumo por padrão. Abra “Revisão com três especialistas” no quadro.

## Instalação e uso

O `scaffold-spec` copia o kit para `.opennjord/integrations/neuronio/`. A ativação é opcional. O processo só roda enquanto você executa um comando ou usa o servidor MCP. Para instalar em um projeto anterior, rode na raiz de `esteira-skills` com o caminho do projeto consumidor.

```sh
PROJETO=/caminho/do/projeto
mkdir -p "$PROJETO/.opennjord/integrations/neuronio"
cp -R skills/scaffold-spec/templates/integrations/neuronio/. "$PROJETO/.opennjord/integrations/neuronio/"
```

Antes de registrar dados, inclua `/.acompanhamento/`, `/revisoes.local/` e `/trabalho.local.json` no `.gitignore` do projeto consumidor. Os arquivos podem conter títulos, critérios e referências internas.

Na raiz do projeto consumidor, execute um dos comandos abaixo.

```sh
KIT=.opennjord/integrations/neuronio
python3 "$KIT/monitor.py" --raiz .
python3 "$KIT/monitor.py" --raiz . --json
python3 "$KIT/monitor.py" --raiz . --observar 10
python3 "$KIT/monitor.py" --raiz . --resumo
```

O primeiro comando produz `.acompanhamento/index.html` e `.acompanhamento/quadro.json`. O segundo imprime o estado sem gravar. O terceiro observa mudanças a cada dez segundos enquanto estiver em execução. Encerre com Ctrl+C. O quarto comando retorna o resumo sem gravar arquivos de acompanhamento. Sem esse comando, o painel é uma fotografia da última leitura. O monitor não inicia serviços em segundo plano.

## Do pedido às evidências

Abra “Preparar pedido inicial” no quadro, escolha o tipo e edite os critérios. Você pode copiar a solicitação para seu assistente ou baixar o JSON. O formulário é local e tem dados de exemplo. Para importar o arquivo salvo, execute `python3 "$KIT/entrada.py" importar ~/Downloads/F-02.json` na raiz do projeto. Cada identificador deve ser único. Também é possível criar um pedido diretamente pelo terminal.

```sh
python3 "$KIT/entrada.py" novo F-02 feature "Retomar trabalho interrompido" --aceite "Exibir o motivo da parada" --aceite "Preservar o histórico"
python3 "$KIT/entrada.py" registrar F-02 00-discovery 1 evidencia "Pedido F-02"
python3 "$KIT/entrada.py" registrar F-02 plano 2 bloqueado "Plano aguarda aprovação"
```

- Um pedido aceita os tipos `prompt`, `task` e `feature`. Cada tipo prepara uma orientação inicial diferente. O título resumido e os critérios informados ficam em `.acompanhamento/pedidos/ID.json`, junto com o texto inicial gerado. Não há captura de conversas.
- O roteiro manual acompanha 12 etapas, da descoberta à entrega. Abra uma etapa do painel para ver os itens numerados. Os critérios de aceite entram na execução de QA. Ajuste o roteiro ao processo real antes de usá-lo como referência de cobertura.
- Registre `evidencia` com a referência, `bloqueado` com o motivo, `na` com a justificativa de não aplicação ou `pendente` para reabrir. O comando atualiza o item local. Os valores não reescrevem o histórico oficial.
- Cobertura por etapa = referências registradas ÷ itens aplicáveis. Bloqueados entram no denominador. Se nada se aplica, mostramos N/A. Uma referência pode ainda precisar de revisão. Mesmo 100% não autoriza entrega.
- Os pedidos e a fila oficial aparecem separadamente. A criação do pedido local não cria uma story oficial, não executa código nem coleta aprovações. Um executor precisa vincular seu trabalho aos critérios no momento do registro.

## Origem dos sinais

O cursor de processo vem de `.spec/esteira-state.yaml` no formato simples do template v1. A integração lê campos escalares do primeiro nível. As tarefas TDD, os nós pendentes, a rodada, as dependências e a última parada vêm dos blocos JSON das stories em `.spec/sprints/`. Os cartões de `.spec/kanban/` informam a fila e o executor. O quadro respeita as duas checagens paralelas e ignora cartões de outra rodada. Os relatórios só mostram campos selecionados. Revise títulos, motivos e evidências antes de compartilhar, pois podem conter informação interna.

Sem stories TDD, o monitor mostra o cursor e lista os arquivos de apoio encontrados. Sem cursor e sem stories, pode exibir um exemplo local explícito em `trabalho.local.json`. O exemplo do laboratório não é instalado nos projetos consumidores.

**O neurônio roda localmente.** Para cada etapa pendente, a unidade calcula `max(0, execução + pendência − cartão_ativo − parada − 1)` com entradas binárias. A saída 1 indica uma divergência a conferir. A saída 0 só indica que esta regra não disparou. Os coeficientes foram definidos manualmente e a unidade equivale a uma condição lógica. Não há treinamento, previsão estatística, leitura dos prompts, comparação de pessoas ou alteração de gates.

## Uso por um assistente

Um agente com acesso ao projeto pode executar `monitor.py --raiz . --json`. Para MCP por stdio, o servidor opcional `servidor.py` recebe como primeiro argumento a raiz absoluta do projeto. Com o pacote Python `mcp==1.30.0` disponível ele oferece `acompanhar_esteira`, `calcular_neuronio`, `preparar_trabalho`, `avaliar_entrega`, `planejar_consulta`, `revisar_trabalho` e `consultar_revisao`. A configuração do cliente é opcional e deve ser revisada no projeto consumidor. Para usar o servidor em um cliente MCP, configure o comando abaixo por stdio com caminhos absolutos. O pacote é opcional e precisa estar disponível no ambiente Python escolhido.

```sh
python3 -B "$PWD/$KIT/servidor.py" "$PWD"
```

Uma consulta inicial ao assistente pode seguir este exemplo.

> Consulte acompanhar_esteira. Para cada etapa que exige atenção, indique a tarefa, o executor registrado, a pendência, o motivo e o caminho da evidência. Separe registros oficiais, referências manuais e alertas derivados. Informe dados ausentes e não altere o estado.

## Revisar uma resposta

O [guia de avaliação](AVALIACAO.md) especifica como vincular os resultados e as declarações ao critério e à mesma revisão. Para obter até dois papéis sugeridos por critério, passe a `revisar.py` um JSON com `tipo`, `etapa` e `criterios`. O servidor MCP devolve o detalhamento sem gravar histórico. O roteamento segue regras locais. Não há chamada automática de modelos, coleta de conversas ou aceite.

```sh
python3 "$KIT/revisar.py" < revisao.json
python3 "$KIT/revisar.py" --registrar T-1 < revisao.json
```

O segundo comando acrescenta uma linha em `.acompanhamento/historico.sqlite3` na pasta atual. Guarda o ID fornecido, horário, tipo, etapa e totais de cobertura, correspondência, aceite e revisão humana. Use um ID sem dados pessoais. Cada execução solicitada cria um registro.

## Medição opcional de tokens

Para comparar o resumo e a resposta completa do mesmo servidor MCP, informe um ou mais IDs existentes. O exemplo usa o pedido F-02 criado acima. A ferramenta usa Python 3.11 ou posterior, o cliente MCP e tiktoken. O uv prepara as dependências e a primeira execução pode baixar o vocabulário. A contagem é local.

```sh
KIT=.opennjord/integrations/neuronio
uv run --python 3.12 "$KIT/medir_tokens.py" F-02
```

O [medidor](medir_tokens.py) compara os motivos de revisão por critério antes de calcular a diferença. A saída contém IDs e contagens por consulta e no total. Ela mede somente o texto devolvido pelo MCP na codificação o200k_base. Não inclui o restante da sessão, os argumentos, a resposta do assistente nem o custo do provedor.

Em [duas consultas já avaliadas](https://github.com/DevViking-Persike/patrulha-orbital/blob/d31b4ef840c0f914c7b73778fac388b04e9b1aad/docs/quest2/METRICAS.md), o texto das respostas passou de 3.512 para 340 tokens. A diferença de 90,32% vale para esses dois registros. Um resumo pode até ser maior que um retorno curto.

## Verificação

Na raiz de `esteira-skills`, rode os testes do kit com a biblioteca padrão.

```sh
KIT=skills/scaffold-spec/templates/integrations/neuronio
python3 -B -m unittest discover -s "$KIT" -p 'teste_*.py'
```

Se você também possui o script do kanban TDD, rode o cenário de integração passando o caminho desse arquivo.

```sh
python3 -B "$KIT/teste.py" /caminho/para/skills/esteira-tdd/scripts/kanban.py
```

O teste cria e descarta um projeto temporário. Exercita a tabela-verdade, criação e publicação de uma story, transição para execução, falha, dependência, cartão ausente, espera humana e escrita segura do painel. Nenhum executor de IA é invocado.

## Estado de fechamento e falhas anteriores

O quadro distingue tarefas na fila, tarefas ainda sem publicação e histórias construídas que aguardam confirmação. A transição de `construida` para `pronta` continua sob responsabilidade do dono da história. Dois ou mais resultados negativos na mesma etapa de uma tarefa ou de um fechamento aparecem como recorrência histórica. Uma tarefa concluída permanece concluída.

## Observação opcional de previsões

O [observador](observacao.py) compara a taxa de falhas por etapa com uma rede de 17 neurônios em novos cartões. O recurso é experimental e exige um arquivo JSON de pesos do projeto, fornecido separadamente. A cópia do kit não ativa a coleta. Nenhuma previsão altera o kanban, escolhe o executor ou decide uma aprovação.

Em um projeto Git com kanban TDD em modo grafo, execute o comando na raiz **antes de o executor pegar o cartão**. Substitua o caminho pelo arquivo do modelo local. O processo fica em primeiro plano até Ctrl+C. Sem `--observar`, o comando faz uma única leitura.

```sh
KIT=.opennjord/integrations/neuronio
python3 -B "$KIT/observacao.py" --modelo /caminho/modelo-observacao.json --registrar --observar 2
```

Para consultar o resultado, use o comando abaixo ou gere o painel habitual. O MCP também inclui os totais em `acompanhar_esteira` quando há registros.

```sh
python3 -B "$KIT/observacao.py"
python3 -B "$KIT/monitor.py"
```

### Como interpretar os dados

- Cada previsão usa a etapa, a rodada, a quantidade de arquivos planejados, dependências, falhas anteriores na tarefa e na história, arquivos do escopo tocados nos cinco commits mais recentes e uma contagem aproximada de desvios em JavaScript. A contagem de palavras e operadores pode incluir comentários e não substitui uma análise de complexidade. O código considerado vem do último commit local.
- O [formato dos sinais](sinais.py) fixa a ordem e a escala das 15 entradas. O JSON inclui `versao` 1, `campos`, `taxas` com os pares de falhas e tentativas de treino por etapa e `pesos` com três matrizes e três vetores de viés, intercalados. As dimensões da rede são 15 → 8 → 8 → 1. As camadas ocultas usam tanh e a saída usa sigmoide. A referência aplica (falhas + 1) / (tentativas + 2). As duas previsões usam o mesmo limite de 50%.
- Em `.acompanhamento/previsoes/`, cada cartão recebe apenas a primeira previsão. O arquivo guarda o horário, identificador da versão do modelo, etapa, sinal de nova rodada, contagens e dois escores. O nome é um hash da chave do cartão. Os nomes de arquivos do projeto, código, conversas e identidades dos executores ficam de fora. Esses registros locais são editáveis e não constituem prova independente.
- Cartões que entram em execução entre duas consultas podem ficar sem previsão. Não há preenchimento retroativo. O observador ignora devoluções, cartões de loop e etapas desconhecidas. Registros ambíguos, posteriores ao início ou com resultados conflitantes ficam fora da comparação. Se o cartão for removido sem conclusão, a previsão permanece sem desfecho.
- Os resultados são agrupados por versão dos pesos. Falhas detectadas, perdidas e falsos alertas são calculados sobre os mesmos cartões. O erro de Brier é a média dos erros quadráticos dos escores, de 0 a 1. Menor é melhor. Confira o volume e a variedade de histórias antes de mudar o processo.
