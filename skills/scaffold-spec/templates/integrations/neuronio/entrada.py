"""Caderno local de verificação. Independente da decisão de cada gate."""
import argparse
import json
import os
from pathlib import Path
import re
from typing import Literal
import tempfile

ETAPAS={
 '00-discovery':('Entender o pedido','Objetivo descrito','Critérios de aceite definidos'),
 'plano':('Planejar','Plano de trabalho','Aprovação registrada'),
 '00s':('Refinar a sprint','Escopo da sprint confirmado'),
 '10a':('Desenhar a solução','Decisão de arquitetura registrada'),
 '20':('Implementar','Alteração identificada','Testes executados'),
 '25':('Revisar código','Relatório da revisão'),
 '10b':('Conferir arquitetura','Parecer sobre a implementação'),
 '30-qa-rpa':('Executar QA','Evidências de teste'),
 '30-qa':('Validar QA','Parecer de QA'),
 '40-redteam':('Verificar segurança','Relatório da verificação autorizada'),
 '40-seguranca':('Validar segurança','Parecer de segurança'),
 'deploy':('Entregar','Autorização de entrega','Evidência de entrega')
}
TIPOS=('prompt','task','feature')
DICAS={'prompt':'Reformule a dúvida como um resultado verificável e liste as fontes necessárias.',
          'task':'Identifique dependências, escopo de alteração e teste de aceite.',
          'feature':'Desdobre a entrega em histórias e tarefas com dependências e critérios verificáveis.'}
FIM='Consulte o estado da esteira. Mostre pendências, executor, bloqueios, evidências e a próxima ação possível. Mantenha as decisões de aprovação nas etapas oficiais.'


def preparar_trabalho(tipo:Literal['prompt','task','feature'],titulo:str,aceites:list[str]) -> dict:
    """Prepara o pedido inicial e um roteiro de evidências. Não grava, não executa o pedido e não aprova gates."""
    if tipo not in TIPOS or not isinstance(titulo,str) or not 1<=len(titulo.strip())<=160:
        raise ValueError('Informe tipo e título curto, com até 160 caracteres.')
    if not 1<=len(aceites)<=20 or any(not isinstance(a,str) or not 1<=len(a.strip())<=240 for a in aceites):
        raise ValueError('Informe entre 1 e 20 critérios verificáveis de até 240 caracteres.')
    dica=DICAS[tipo]
    texto=f'{tipo.upper()} · {titulo.strip()}\n{dica}\nCritérios de aceite\n'
    texto+='\n'.join(f'- {a.strip()}' for a in aceites)
    texto+='\n'+FIM
    etapas={k:[dict(criterio=v,estado='pendente',referencia='') for v in cols[1:]] for k,cols in ETAPAS.items()}
    etapas['30-qa-rpa']+=[dict(criterio=a,estado='pendente',referencia='') for a in aceites]
    return dict(tipo=tipo,titulo=titulo.strip(),prompt_inicial=texto,etapas=etapas)


def resumir(d):
    ret=[]
    for k,(titulo,*_) in ETAPAS.items():
        itens=d['etapas'][k]
        if not itens:raise ValueError('Etapa vazia.')
        cont={v:0 for v in ('evidencia','bloqueado','pendente','na')}
        for item in itens:
            estado=item['estado']
            if estado!='pendente' and not item.get('referencia','').strip():raise ValueError('Referência ausente.')
            cont[estado]+=1
        base=len(itens)-cont['na']
        ret.append(dict(id=k,titulo=titulo,**cont,aplicaveis=base,
                    percentual=round(100*cont['evidencia']/base,1) if base else None,itens=itens))
    return ret


def diretorio(root):
    path=root/'.acompanhamento'
    if path.is_symlink() or (path/'pedidos').is_symlink():raise ValueError('Diretório de saída inválido.')
    path.mkdir(exist_ok=True,mode=0o700)
    if not (path/'.gitignore').exists():(path/'.gitignore').write_text('*\n')
    (path/'pedidos').mkdir(exist_ok=True,mode=0o700)
    return path/'pedidos'


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--raiz',type=Path,default=Path.cwd())
    sub=ap.add_subparsers(dest='acao',required=True)
    imp=sub.add_parser('importar')
    imp.add_argument('arquivo',type=Path)
    novo=sub.add_parser('novo')
    novo.add_argument('id')
    novo.add_argument('tipo',choices=TIPOS)
    novo.add_argument('titulo')
    novo.add_argument('--aceite',action='append',required=True)
    reg=sub.add_parser('registrar')
    reg.add_argument('id')
    reg.add_argument('etapa',choices=ETAPAS)
    reg.add_argument('numero',type=int,help='Número do item, a partir de 1.')
    reg.add_argument('estado',choices=['pendente','evidencia','bloqueado','na'])
    reg.add_argument('referencia',help='Arquivo, motivo do bloqueio ou justificativa de não aplicação.')
    args=ap.parse_args()
    if args.acao=='importar':
        if args.arquivo.stat().st_size>65536:ap.error('Arquivo grande demais.')
        obj=json.loads(args.arquivo.read_text(encoding='utf8'))
        if not isinstance(obj,dict) or not isinstance(obj.get('aceites'),list):ap.error('Pedido inválido.')
        args.id,args.tipo,args.titulo,args.aceite=obj.get('id',''),obj.get('tipo'),obj.get('titulo'),obj['aceites']
        args.acao='novo'
    if not isinstance(args.id,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,47}',args.id):ap.error('ID inválido.')
    root=args.raiz.resolve()
    if not root.is_dir():ap.error('Projeto ausente.')
    arq=diretorio(root)/(args.id+'.json')
    if arq.is_symlink():ap.error('Link simbólico recusado.')
    if args.acao=='novo':
        d=preparar_trabalho(args.tipo,args.titulo,args.aceite)
        if arq.exists():ap.error('Esse ID já existe.')
        with arq.open('x',encoding='utf8') as f:json.dump(d,f,ensure_ascii=False,indent=2)
        print(d['prompt_inicial'])
    else:
        if not arq.exists():ap.error('ID inexistente.')
        d=json.loads(arq.read_text(encoding='utf8'))
        itens=d['etapas'][args.etapa]
        if not 1<=args.numero<=len(itens):ap.error('Item fora da etapa.')
        if not args.referencia.strip() or len(args.referencia)>240:ap.error('Referência obrigatória de até 240 caracteres.')
        itens[args.numero-1].update(estado=args.estado,referencia=args.referencia.strip())
        resumir(d)
        with tempfile.NamedTemporaryFile('w',dir=arq.parent,delete=False,encoding='utf8') as f:
            json.dump(d,f,ensure_ascii=False,indent=2)
        os.replace(f.name,arq)
    from monitor import publicar,acompanhar
    print(publicar(root,acompanhar(root)))


if __name__=='__main__':main()
