"""Revisão consultiva por critério. As três leituras preservam o aceite da esteira."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
if __package__:
    from .avaliar import avaliar_entrega, criterios_do_pedido
    from .entrada import TIPOS, resumir
    from .provas import consultar
else:
    from avaliar import avaliar_entrega, criterios_do_pedido
    from entrada import TIPOS, resumir
    from provas import consultar

ACOES = {
    'conflito':'Conferir as fontes divergentes e repetir a verificação.',
    'divergencia':'Corrigir o relato ou a implementação e repetir o teste.',
    'sem_comprovacao':'Apresentar uma prova vinculada à versão atual.',
    'versao_distinta':'Executar o teste de novo sobre os arquivos atuais.',
    'prova_invalida':'Inspecionar o registro e repetir a verificação local.',
    'bloqueio':'Resolver o bloqueio registrado antes de avançar.',
    'omissao':'Incluir o critério que ficou de fora da resposta.',
    'sem_resposta':'Anexar a resposta do executor para poder compará-la.',
    'fonte_declarada':'Conferir a origem do resultado informado.',
    'falha_relatada':'Corrigir a falha registrada e repetir o teste.',
    'inconclusivo':'Revisar a situação do critério com o responsável.',
    'compativel':'O relato confere com o teste. O aceite segue com o responsável.'
}
INVALIDOS = {'invalida','arquivo_indisponivel','vencida','criterio_alterado'}


def execucao(c, prova):
    """Cobre cada item do pedido, inclusive os que o executor omitiu."""
    cobertura={'pass':'teste_positivo','fail':'teste_negativo'}.get(prova['estado'],'sem_teste_atual')
    return dict(criterio=c['criterio'],declarado=c['alegacao'],registro=c['registro'],atendimento=cobertura,
                abordado=None if c['alegacao'] is None else c['alegacao']!='omitido')


def evidencias(c,prova):
    """Distingue dados informados de um comando observado para esta versão."""
    avisos=list(c['avisos'])
    fontes=set(c['resultado_independente']) | set(c['decisao_oficial'])
    local=prova['estado']
    informado=sorted(fontes)
    if informado:
        avisos.append('origem_informada')
    if local in ('pass','fail'):
        fontes.add(local)
    conflito=('evidencias_conflitantes' in avisos or {'pass','fail'}<=fontes
              or ('na' in fontes and len(fontes)>1)
              or ('pass' in fontes and ('bloqueado' in fontes or c['registro']=='bloqueado')))
    return dict(prova_local=prova,informados=informado,avisos=avisos,
                conflito=conflito,bloqueio=c['registro']=='bloqueado' or 'bloqueado' in fontes,
                referencia_manual=c['registro']=='evidencia')


def segunda_opiniao(ex,ev):
    """Compara leituras. O alerta jamais escreve na fila ou aprova um item."""
    a=ex['declarado']
    local=ev['prova_local']['estado']
    relatos=ev['informados']
    avisos=ev['avisos']
    sinais=[]
    if ev['conflito']:
        sinais.append('conflito')
    if ev['bloqueio']:
        sinais.append('bloqueio')
    if local in INVALIDOS:
        sinais.append('versao_distinta' if local in ('vencida','criterio_alterado') else 'prova_invalida')
    elif local=='ausente' and 'revisao_ausente_ou_distinta' in avisos and not relatos:
        sinais.append('versao_distinta')
    if a is None:
        sinais.append('sem_resposta')
    elif a=='omitido':
        sinais.append('omissao')
    if a not in (None,'omitido') and not ev['conflito']:
        resultado=local if local in ('pass','fail') else (relatos[0] if len(relatos)==1 else None)
        if resultado in ('pass','fail'):
            esperado='concluido' if resultado=='pass' else 'falhou'
            if a!=esperado:
                sinais.append('divergencia')
            elif a=='falhou':
                sinais.append('falha_relatada')
        elif a in ('concluido','falhou'):
            sinais.append('sem_comprovacao')
        else:
            sinais.append('inconclusivo')
    if local=='ausente' and relatos:
        sinais.append('fonte_declarada')
    if not sinais:
        sinais=['compativel']
    estado=sinais[0]
    return dict(estado=estado,motivos=sinais,revisar=estado!='compativel',acao=ACOES[estado])


def analisar(criterios,provas=None):
    # O comparador anterior normaliza tipos e rejeita IDs repetidos. Seu campo de
    # aceite declarado nunca é usado para conceder ou confirmar uma aprovação.
    itens=avaliar_entrega(criterios)['criterios']
    saida=[]
    for c in itens:
        prova=(provas or {}).get(c['id'],{'estado':'ausente'})
        ex=execucao(c,prova)
        ev=evidencias(c,prova)
        op=segunda_opiniao(ex,ev)
        saida.append(dict(id=c['id'],execucao=ex,evidencias=ev,segunda_opiniao=op))
    a=Counter(i['segunda_opiniao']['estado'] for i in saida)
    revisao=[i['id'] for i in saida if i['segunda_opiniao']['revisar']]
    validos=[i for i in saida if i['evidencias']['prova_local']['estado'] in ('pass','fail')]
    comparar=[i for i in validos if i['execucao']['abordado'] and not i['evidencias']['conflito']
              and not i['evidencias']['bloqueio']]
    iguais=sum(i['segunda_opiniao']['estado'] in ('compativel','falha_relatada') for i in comparar)
    resumo=dict(total=len(itens),com_teste_local=len(validos),
                sem_teste_atual=len(itens)-len(validos),
                omissoes=sum(i['execucao']['abordado'] is False for i in saida),
                testes_positivos=sum(i['evidencias']['prova_local']['estado']=='pass' for i in validos),
                comparaveis=len(comparar),fieis=iguais,
                fidelidade_pct=round(100*iguais/len(comparar),2) if comparar else None,
                por_estado=dict(a),revisar=len(revisao))
    return dict(resumo=resumo,criterios=saida,revisar=revisao,aceite_alterado=False,
                metodo='Regras locais. Um teste só cobre o comportamento examinado. Não há aceite automático.')


def ler(raiz,arquivo):
    if (not arquivo.is_file() or arquivo.is_symlink() or arquivo.parent.is_symlink()
            or not arquivo.resolve().is_relative_to(raiz) or arquivo.stat().st_size>2_000_000):
        raise ValueError('Registro local inválido.')
    obj=json.loads(arquivo.read_text(encoding='utf8'))
    if not isinstance(obj,dict):
        raise ValueError('Esperado um objeto.')
    return obj


def carregar(raiz,identificador):
    raiz=Path(raiz).resolve()
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}',identificador):
        raise ValueError('Identificador inválido.')
    arq=identificador+'.json'
    pasta=raiz/'.acompanhamento'
    if pasta.is_symlink():
        raise ValueError('Diretório de acompanhamento inválido.')
    pedido=pasta/'pedidos'/arq
    revisao=raiz/'revisoes.local'/arq
    if pedido.exists():
        p=ler(raiz,pedido)
        resumir(p)
        extra=ler(raiz,revisao) if revisao.exists() else {}
        if set(extra)-{'alegacoes'}:
            raise ValueError('O complemento de um pedido admite apenas alegacoes por ID.')
        itens=criterios_do_pedido(p,extra.get('alegacoes'))
        etapa='roteiro'
    else:
        p=ler(raiz,revisao)
        itens=p['criterios']
        etapa=p['etapa']
    if p['tipo'] not in TIPOS or any(not isinstance(x,str) or not x.strip() or len(x)>240
                                   for x in (etapa,p['titulo'])):
        raise ValueError('Tipo, título ou etapa inválidos.')
    normalizados=avaliar_entrega(itens)['criterios']
    # Normaliza IDs e descrições também na vinculação de arquivos.
    itens=[dict(bruto,id=c['id'],criterio=c['criterio']) for bruto,c in zip(itens,normalizados)]
    return dict(id=identificador,titulo=p['titulo'],tipo=p['tipo'],etapa=etapa,criterios=itens)


def consultar_revisao(raiz,identificador,cache=None):
    raiz=Path(raiz).resolve()
    p=carregar(raiz,identificador)
    cache={} if cache is None else cache
    itens=p.pop('criterios')
    provas={c['id']:consultar(raiz,p,c,cache) for c in itens}
    return dict(**p,**analisar(itens,provas))


def revisoes(raiz,avisos):
    ids=set()
    for pasta in (raiz/'.acompanhamento'/'pedidos',raiz/'revisoes.local'):
        if not pasta.is_symlink() and pasta.resolve().is_relative_to(raiz):
            ids.update(f.stem for f in pasta.glob('*.json'))
    cache={}
    saida=[]
    for ident in sorted(ids):
        try:
            saida.append(consultar_revisao(raiz,ident,cache))
        except (OSError,KeyError,ValueError,TypeError,AttributeError,RecursionError):
            avisos.append('Revisão indisponível para '+ident+'. Confira os critérios e o formato.')
    return saida


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--id',help='Pedido existente ou arquivo de revisoes.local.')
    filtro=parser.add_mutually_exclusive_group()
    filtro.add_argument('--resumo',action='store_true',help='Agrupa alertas iguais e preserva os IDs.')
    filtro.add_argument('--criterio',help='Exibe o detalhe de um único critério do pedido.')
    parser.add_argument('--raiz',type=Path,default=Path.cwd())
    args=parser.parse_args()
    try:
        if args.id:
            result=consultar_revisao(args.raiz,args.id)
        else:
            obj=json.load(sys.stdin)
            result=analisar(obj['criterios'] if isinstance(obj,dict) else obj)
        if args.resumo:
            if __package__:
                from .consultas import compacto
            else:
                from consultas import compacto
            print(json.dumps(compacto(result),ensure_ascii=False,separators=(',',':')))
            return
        if args.criterio:
            result=next((c for c in result['criterios'] if c['id']==args.criterio),None)
            if result is None:
                raise ValueError('Critério desconhecido.')
        print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
    except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    main()
