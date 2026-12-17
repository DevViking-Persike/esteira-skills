"""Leitura passiva do cursor da esteira e do estado TDD. Não lê conversas."""
import json
from collections import Counter
from pathlib import Path
import re
if __package__:
    from .unidade import calcular_neuronio
    from .entrada import resumir
    from .trio import revisoes
else:
    from unidade import calcular_neuronio
    from entrada import resumir
    from trio import revisoes

BLOCO=re.compile(r'<!-- tdd:estado:inicio -->\s*```json\s+(.*?)\s*```\s*<!-- tdd:estado:fim -->',re.S)
CAMPOS=('sprint_ativa','etapa','tentativa','awaiting','veredito','atualizado','plano')


def curto(s):
    return str(s or '').replace('\n',' ')[:240]


def ler_cursor(arq):
    """Campos escalares de primeiro nível usados no contrato esteira-state v1."""
    ret={}
    for linha in arq.read_text(encoding='utf8').splitlines():
        nome,sep,v=linha.partition(':')
        if sep and nome in CAMPOS:
            v=v.split(' #',1)[0].strip()
            ret[nome]=None if v in ('','null','~') else v.strip('"\'')
    if not ret.get('etapa'):raise ValueError('etapa ausente')
    return ret


def alerta(executando,pendencia,card,parada):
    # ReLU(1 + 1 - 0 - 0 - 1) = 1. É um detector lógico, sem modelo treinado.
    n=calcular_neuronio([int(bool(k)) for k in (executando,pendencia,card,parada)],
                        [1,1,-1,-1],-1,'relu')
    return n['saida']==1


def candidatos(root,padrao):
    for f in sorted(root.glob(padrao)):
        if f.is_file() and f.resolve().is_relative_to(root):yield f


def compactar(story,tid,t,cards,origem,avisos):
    parada=story.get('parada') or {}
    estado=t.get('status') if tid else story.get('status')
    fila=t.get('pendentes') or []
    atuais=[c for c in cards if c.get('story')==story['story'] and c.get('sprint')==story['sprint']
            and (c.get('task') or None)==tid and (c.get('no')=='*' or
            (c.get('rodada')==t.get('rodada') and c.get('no') in fila))]
    ativos=[c for c in atuais if c['coluna']=='fazendo']
    abertos=[c for c in atuais if c['coluna'] in ('fazendo','a-fazer')]
    deps=[d for d in t.get('depende_de',[]) if story['tasks'].get(d,{}).get('status')!='entregue']
    bloqueio=curto(parada.get('motivo')) if estado!='entregue' else ''
    if deps:bloqueio= bloqueio or 'Depende de '+', '.join(deps)
    if estado=='parada' and not bloqueio:bloqueio='Parada registrada na story'
    if estado in ('refinamento','aguardando_aprovacao'):bloqueio='Aguarda refinamento ou aprovação'
    if not bloqueio and not abertos and any(c['coluna']=='parado' for c in atuais):
        bloqueio='Cartão parado no kanban'
    titulo=curto(t.get('titulo')) or 'Fechamento da story'
    chave=f"{story['sprint']} / {story['story']} / {tid or 'story'}"
    faltam=[]
    for n in fila:
        tem=any(c['no'] in ('*',n) for c in abertos)
        if not tem:faltam.append(n)
        if alerta(estado in ('em_execucao','fechamento'),n,tem,bloqueio):
            avisos.append(chave+' · '+n+' está pendente sem cartão ativo. Confira a fila.')
    concluido=estado in ('entregue','pronta')
    situacao='Concluído' if concluido else 'Bloqueado' if bloqueio else 'Em andamento' if ativos else 'Na fila'
    if tid is None and estado=='construida' and not bloqueio:
        if fila or abertos:
            situacao='Conferir'
            avisos.append(chave+' · Fechamento construído com pendências. Confira o estado oficial.')
        else:
            situacao='Construída · aguarda confirmação'
    elif estado=='pendente' and not bloqueio and not abertos and story.get('publicada') is False:
        situacao='Aguarda publicação'
    if not ativos and not bloqueio and estado in ('em_execucao','fechamento') and faltam:
        situacao='Conferir'
    hist=[{k:curto(reg.get(k)) for k in ('no','resultado','executor','quando','evidencia','dono','motivo')}
          for reg in t.get('historico',[]) if isinstance(reg,dict)]
    falhas=Counter(r['no'] for r in hist if r['resultado']=='fail' and r['no'])
    repetidas={no:n for no,n in falhas.items() if n>1}
    return dict(id=chave,titulo=titulo,estado=situacao,recorrencias=repetidas,registro=curto(estado),origem=origem,
                pendentes=fila,bloqueio=bloqueio,commit=curto(t.get('commit')),
                executores=[f"{c.get('executor') or 'Sem executor'} · {c.get('no')}" for c in ativos],
                historico=hist,rodada=t.get('rodada'),dependencias=deps)


def acompanhar(raiz):
    root=Path(raiz).resolve()
    avisos,items,cards,stories=[],[],[],[]
    cursor={}
    for f in candidatos(root,'.spec/esteira-state.yaml'):
        try:cursor=ler_cursor(f)
        except (OSError,ValueError):avisos.append('Cursor indisponível ou inválido. Confira .spec/esteira-state.yaml.')
    for col in ('a-fazer','fazendo','parado'):
        for f in candidatos(root,'.spec/kanban/'+col+'/*.json'):
            try:
                c=json.loads(f.read_text(encoding='utf8'))
                cards.append({k:c.get(k) for k in ('story','sprint','task','no','executor','rodada')}|{'coluna':col})
            except (ValueError,OSError,AttributeError):avisos.append('Cartão ilegível em '+col+'.')
    for f in candidatos(root,'.spec/sprints/*/story-*.md'):
        origem=str(f.relative_to(root))
        try:
            bloco=BLOCO.search(f.read_text(encoding='utf8'))
            if not bloco:continue
            st=json.loads(bloco[1])
            if st.get('schema')!=1:raise ValueError('schema')
            linhas=[compactar(st,tid,t,cards,origem,avisos) for tid,t in st['tasks'].items()]
            if not linhas or st.get('status') in ('fechamento','construida','pronta','refinamento') or st.get('fechamento',{}).get('pendentes'):
                linhas.append(compactar(st,None,st['fechamento'],cards,origem,avisos))
            stories.append(dict(story=st['story'],sprint=st['sprint'],estado=st['status'],fonte=origem))
            items.extend(linhas)
        except (ValueError,OSError,KeyError,TypeError,AttributeError):
            avisos.append('Estado inválido em '+origem+'. Confira a story.')
    if cursor.get('awaiting'):avisos.append('A esteira aguarda '+curto(cursor['awaiting'])+'.')
    # Alternativa explícita para um laboratório que não possui cursor nem story.
    if not stories and not cursor:
        for f in candidatos(root,'trabalho.local.json'):
            try:
                tarefas=json.loads(f.read_text(encoding='utf8'))['tarefas']
                if not isinstance(tarefas,list):
                    raise ValueError('Lista de tarefas ausente.')
                for t in tarefas:
                    if (not isinstance(t,dict) or not all(isinstance(t.get(k),str) for k in ('id','titulo','estado'))
                            or not all(isinstance(t.get(k,[]),list) and all(isinstance(x,str) for x in t.get(k,[]))
                                       for k in ('pendentes','executores'))
                            or not isinstance(t.get('historico',[]),list)
                            or not all(isinstance(r,dict) for r in t.get('historico',[]))):
                        raise ValueError('Tarefa malformada.')
                items.extend(tarefas)
            except (ValueError,OSError,KeyError,TypeError,RecursionError):
                avisos.append('Inventário indisponível. Confira trabalho.local.json.')

    if cursor and not stories:
        for p in ('.spec/arquitetura/*.md','.spec/sprints/*/tasks/task-*.md',
                  '.spec/sprints/*/review-codigo.md','.spec/sprints/*/seguranca.md','.spec/qa/*/*.md'):
            for f in candidatos(root,p):
                stories.append(dict(story=f.stem,sprint=f.parent.name,estado='Arquivo disponível',fonte=str(f.relative_to(root))))
    pedidos=[]
    for f in candidatos(root,'.acompanhamento/pedidos/*.json'):
        try:
            d=json.loads(f.read_text(encoding='utf8'))
            pedidos.append(dict(id=f.stem,tipo=d['tipo'],titulo=curto(d['titulo']),etapas=resumir(d)))
        except (ValueError,KeyError,TypeError,OSError,AttributeError):
            avisos.append('Pedido inválido em '+f.name+'.')
    pareceres=revisoes(root,avisos)
    if not items and not cursor and not pedidos and not pareceres:avisos.append('Nenhuma story TDD ou cursor disponível neste projeto.')
    dados = dict(cursor=cursor, tarefas=items, fontes=stories, avisos=avisos,
                 pedidos=pedidos, revisoes=pareceres)
    # A leitura do painel não dispara o registro, nem chama o Git ou o modelo.
    if (root/'.acompanhamento'/'previsoes').is_dir():
        if __package__:
            from .observacao import resumo
        else:
            from observacao import resumo
        try:
            dados['observacao'] = resumo(root)
        except (ValueError, KeyError, TypeError, OSError, AttributeError, RecursionError):
            avisos.append('Não foi possível conferir as previsões locais.')
    return dados


def resumo_para_consulta(raiz):
    dados=acompanhar(raiz)
    dados['revisoes']=[{k:r[k] for k in ('id','tipo','titulo','resumo','revisar')}
                       for r in dados['revisoes']]
    return dados
