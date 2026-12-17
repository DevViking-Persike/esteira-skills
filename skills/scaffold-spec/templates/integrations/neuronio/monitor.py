"""Gera o quadro de acompanhamento sob demanda ou observa o projeto local."""
import argparse
import json
import os
from pathlib import Path
import tempfile
import time
from datetime import datetime
if __package__:
    from .leitura import acompanhar
    from .entrada import DICAS,FIM,ETAPAS
    from .painel import gerar
else:
    from leitura import acompanhar
    from entrada import DICAS,FIM,ETAPAS
    from painel import gerar

PASTA=Path(__file__).resolve().parent
RAIZ=PASTA.parents[2] if PASTA.parent.name=='integrations' and PASTA.parents[1].name=='.opennjord' else Path.cwd()


def escrever(arq,texto):
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf8',dir=arq.parent,delete=False) as temp:
        temp.write(texto)
    os.replace(temp.name,arq)


def publicar(root,dados,intervalo=None):
    out=root/'.acompanhamento'
    if out.is_symlink():raise ValueError('A pasta de saída não pode ser um link.')
    out.mkdir(mode=0o700,exist_ok=True)
    if not (out/'.gitignore').exists():escrever(out/'.gitignore','*\n')
    catalogo=json.dumps(dict(dicas=DICAS,fim=FIM,etapas=list(ETAPAS.items())),ensure_ascii=False)
    form=(PASTA/'pedido.html').read_text(encoding='utf8').replace('__CATALOGO__',catalogo)
    escrever(out/'novo.html',form)
    doc={'leitura':datetime.now().astimezone().isoformat(timespec='seconds'),**dados}
    escrever(out/'quadro.json',json.dumps(doc,ensure_ascii=False,indent=2)+'\n')
    modelo=(PASTA/'pareceres.html').read_text(encoding='utf8')
    payload=json.dumps(dict(leitura=doc['leitura'],revisoes=doc.get('revisoes',[]),
                            avisos=doc['avisos']),ensure_ascii=False,allow_nan=False).replace('<',r'\u003c')
    escrever(out/'revisao.html',modelo.replace('__PARECERES__',payload))
    escrever(out/'index.html',gerar(doc,intervalo))
    return out/'index.html'


def main():
    cmd=argparse.ArgumentParser(description=__doc__)
    cmd.add_argument('--raiz',type=Path,default=RAIZ)
    cmd.add_argument('--observar',type=int,metavar='SEGUNDOS',help='Intervalo de 2 a 300 segundos.')
    cmd.add_argument('--json',action='store_true',help='Imprime o estado sem criar arquivos.')
    cmd.add_argument('--resumo',action='store_true',help='Imprime só a fila, pendências e alertas em JSON compacto.')
    args=cmd.parse_args()
    root=args.raiz.resolve()
    if not root.is_dir():cmd.error('Use a pasta de um projeto existente.')
    if args.observar is not None and not 2<=args.observar<=300:cmd.error('Intervalo inválido.')
    if args.resumo:
        if __package__:
            from .consultas import ferramentas
        else:
            from consultas import ferramentas
        print(json.dumps(ferramentas(root)[0](),ensure_ascii=False,separators=(',',':')))
        return
    if args.json:
        print(json.dumps(acompanhar(root),ensure_ascii=False,indent=2))
        return
    anterior=None
    try:
        while True:
            atual=acompanhar(root)
            if atual!=anterior:
                print(publicar(root,atual,args.observar),flush=True)
                anterior=atual
            if not args.observar:break
            time.sleep(args.observar)
    except KeyboardInterrupt:
        if anterior is not None:publicar(root,anterior)


if __name__=='__main__':main()
