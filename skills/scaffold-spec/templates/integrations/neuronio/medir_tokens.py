# /// script
# requires-python = ">=3.11"
# dependencies = ["tiktoken==0.12.0", "mcp==1.30.0"]
# ///
"""Compara o texto completo com o resumo do MCP local. Só imprime IDs e totais."""
import argparse
import asyncio
import json
from pathlib import Path
import sys


def conferir(completo, resumo):
    """Rejeita medições se os critérios ou pareceres mudaram entre as consultas."""
    por_id = {c['id']: c['segunda_opiniao']['motivos'] for c in completo['criterios']}
    grupos = {i: g['parecer'] for g in resumo['criterios'] for i in g['ids']}
    if (por_id != grupos or resumo['revisar'] != len(completo['revisar'])
            or resumo['total'] != len(por_id) or resumo['aceite_alterado']):
        raise ValueError('As consultas divergiram. Confira a revisão antes de comparar.')


def contagem(completo, resumo):
    diferenca = completo - resumo
    return dict(completo=completo, resumo=resumo, diferenca=diferenca,
                reducao_pct=round(100 * diferenca / completo, 2))


async def medir(raiz, ids):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    import tiktoken

    codec = tiktoken.get_encoding('o200k_base')
    script = Path(__file__).resolve().with_name('servidor.py')
    server = StdioServerParameters(command=sys.executable, args=['-B', str(script), str(raiz)])
    resultados = {}
    async with stdio_client(server) as (rd, wr), ClientSession(rd, wr) as client:
        await client.initialize()

        async def consulta(identificador, modo):
            resposta = await client.call_tool('consultar_revisao', {
                'identificador': identificador, 'modo': modo,
            })
            if resposta.isError:
                raise ValueError(f'Revisão indisponível. Confira o ID {identificador}.')
            texto = ''.join(c.text for c in resposta.content if c.type == 'text')
            return json.loads(texto), len(codec.encode_ordinary(texto))

        for item in dict.fromkeys(ids):
            completo, a = await consulta(item, 'completo')
            resumo, b = await consulta(item, 'resumo')
            conferir(completo, resumo)
            resultados[item] = contagem(a, b)
    total = contagem(sum(x['completo'] for x in resultados.values()),
                     sum(x['resumo'] for x in resultados.values()))
    return dict(codificacao='o200k_base', consultas=resultados, total=total)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raiz', type=Path, default=Path.cwd())
    parser.add_argument('ids', nargs='+', help='IDs dos pedidos ou revisões locais')
    args = parser.parse_args()
    if not args.raiz.is_dir():
        parser.error('Use a raiz de um projeto existente.')
    print(json.dumps(asyncio.run(medir(args.raiz.resolve(), args.ids)), indent=2, ensure_ascii=False))
