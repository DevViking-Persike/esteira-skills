"""Contratos MCP de leitura. Os detalhes podem ser consultados por ID."""
from typing import Literal, Optional
if __package__:
    from .leitura import resumo_para_consulta
    from .trio import consultar_revisao as ler
    from .revisar import revisar_trabalho as revisar
else:
    from leitura import resumo_para_consulta
    from trio import consultar_revisao as ler
    from revisar import revisar_trabalho as revisar

Modo=Literal['resumo','completo']


def apenas(obj,campos):
    return {k:obj[k] for k in campos if k in obj and obj[k] not in ('',[],{},None)}


def compacto(r):
    """Agrupa IDs só quando as decisões, as declarações e os avisos coincidem."""
    grupos={}
    for c in r['criterios']:
        ev,op=c['evidencias'],c['segunda_opiniao']
        chave=(c['execucao']['declarado'],ev['prova_local']['estado'],tuple(op['motivos']),
               tuple(ev['informados']),tuple(ev['avisos']),ev['referencia_manual'])
        grupos.setdefault(chave,[]).append(c['id'])
    linhas=[]
    for (decl,prova,motivos,origens,avisos,manual),ids in grupos.items():
        linha=dict(ids=ids,declarado=decl,teste_local=prova,parecer=list(motivos))
        if origens:linha['informados']=list(origens)
        if avisos:linha['avisos']=list(avisos)
        if manual:linha['referencia_manual']=True
        linhas.append(linha)
    s=r['resumo']
    return dict(**apenas(r,('id','tipo','etapa')),total=s['total'],testes=s['com_teste_local'],
                comparaveis=s['comparaveis'],fieis=s['fieis'],revisar=s['revisar'],
                criterios=linhas,aceite_alterado=False)


def quadro(dados):
    tarefas=[]
    for t in dados['tarefas']:
        tarefa=apenas(t,('id','estado','bloqueio','pendentes','executores','dependencias','recorrencias'))
        hist=t.get('historico',[])
        if hist:
            tarefa['ultimo']=apenas(hist[-1],('no','resultado','motivo'))
            falhas=[apenas(h,('no','quando','resultado')) for h in hist if h.get('resultado')=='fail']
            if falhas:tarefa['falhas']=falhas
        tarefas.append(tarefa)
    revisoes=[]
    for r in dados['revisoes']:
        s=r['resumo']
        revisoes.append(dict(id=r['id'],total=s['total'],testes=s['com_teste_local'],
                             revisar=s['revisar'],pareceres=s['por_estado']))
    return dict(cursor=dados['cursor'],avisos=dados['avisos'],tarefas=tarefas,
                pedidos=[p['id'] for p in dados['pedidos']],revisoes=revisoes,
                **apenas(dados,('observacao',)))


def ferramentas(raiz):
    def acompanhar_esteira(modo:Modo='resumo')->dict:
        """Estado da fila e alertas. Use consultar_revisao por ID, ou modo completo para históricos."""
        d=resumo_para_consulta(raiz)
        return quadro(d) if modo=='resumo' else d

    def consultar_revisao(identificador:str,criterio:Optional[str]=None,modo:Modo='resumo')->dict:
        """Revalida provas locais por ID. Informe criterio para detalhar só um item. Sem aceite."""
        r=ler(raiz,identificador)
        if criterio is not None:
            c=next((x for x in r['criterios'] if x['id']==criterio),None)
            if c is None:raise ValueError('Critério desconhecido para este pedido.')
            return dict(id=r['id'],item=c,aceite_alterado=False)
        return compacto(r) if modo=='resumo' else r

    def revisar_trabalho(tipo:Literal['prompt','task','feature'],etapa:str,criterios:list[dict],
                         modo:Modo='resumo')->dict:
        """Revisa declarações sem autenticar a origem. Formato de avaliar_entrega. Completo inclui as rotas."""
        r=revisar(tipo,etapa,criterios)
        if modo=='completo':return r
        return dict(tipo=tipo,**compacto(r['tres_especialistas']))

    return acompanhar_esteira,consultar_revisao,revisar_trabalho
