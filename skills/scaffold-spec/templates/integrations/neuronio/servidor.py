"""Servidor opcional de consulta. A raiz fica fixa no início do processo."""
from pathlib import Path
import sys
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from consultas import ferramentas
from entrada import preparar_trabalho
from avaliar import avaliar_entrega
from rotas import planejar_consulta
from unidade import calcular_neuronio

raiz=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path.cwd()


acompanhar_esteira,consultar_revisao,revisar_trabalho=ferramentas(raiz)

if __name__=='__main__':
    server=FastMCP('acompanhamento')
    for func in (acompanhar_esteira,calcular_neuronio,preparar_trabalho,avaliar_entrega,revisar_trabalho,planejar_consulta,consultar_revisao):
        server.add_tool(func,annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False,
                                                      openWorldHint=False,idempotentHint=True))
    server.run(transport='stdio')
