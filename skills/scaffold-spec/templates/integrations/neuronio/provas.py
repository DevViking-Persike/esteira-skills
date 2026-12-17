"""Registra um teste escolhido no terminal. A leitura nunca executa comandos."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False,
                             separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def caminho(raiz, nome):
    """Apenas arquivos comuns do projeto. Recusa links, caminhos ocultos e chaves usuais."""
    p = Path(nome)
    if (p.is_absolute() or not p.parts or any(a.startswith('.') for a in p.parts)
            or any(a.lower() in ('credentials.json','secrets.json','id_rsa','id_ed25519') for a in p.parts)
            or p.suffix.lower() in ('.pem','.key','.p12')):
        raise ValueError('Arquivo fora do escopo de prova.')
    atual = raiz
    for parte in p.parts:
        atual = atual/parte
        if atual.is_symlink():
            raise ValueError('Links não são aceitos na prova.')
    if not atual.is_file() or not atual.resolve().is_relative_to(raiz):
        raise ValueError('Arquivo de prova ausente ou inválido.')
    return atual


def hash_arquivo(arquivo):
    h = sha256()
    with arquivo.open('rb') as f:
        for bloco in iter(lambda:f.read(1024*1024), b''):
            h.update(bloco)
    return h.hexdigest()


def versao(raiz, nomes, cache=None):
    if not isinstance(nomes,list) or not nomes or len(nomes)>128 or not all(isinstance(n,str) for n in nomes):
        raise ValueError('Informe de 1 a 128 arquivos da revisão.')
    cache = {} if cache is None else cache
    arquivos = {}
    for nome in nomes:
        arq = caminho(raiz,nome)
        if arq not in cache:
            cache[arq] = hash_arquivo(arq)
        arquivos[str(arq.relative_to(raiz))] = cache[arq]
    return digest(arquivos)


def local(raiz, pedido, cid):
    pasta = raiz/'.acompanhamento'/'provas'
    arq = pasta/(digest([pedido,cid])+'.json')
    if pasta.parent.is_symlink() or pasta.is_symlink() or arq.is_symlink():
        raise ValueError('Diretório de provas inválido.')
    return arq


def vinculo(pedido, item):
    return digest([pedido['id'],pedido['tipo'],pedido['titulo'],pedido['etapa'],
                   item['id'],item['criterio'],item.get('revisao')])


def consultar(raiz, pedido, item, cache):
    """Revalida o recibo local. Seu hash detecta alterações, sem atestar a autoria."""
    try:
        arq = local(raiz,pedido['id'],item['id'])
        if not arq.exists():
            return {'estado':'ausente'}
        if not arq.is_file() or arq.stat().st_size>128*1024:
            raise ValueError('Recibo inválido.')
        d = json.loads(arq.read_text(encoding='utf8'))
        if (not isinstance(d,dict) or d.pop('sha256',None)!=digest(d)
                or d.get('schema')!=1 or type(d.get('saida')) is not int or d['saida']<0
                or not isinstance(d.get('fim'),str) or not isinstance(d.get('programa'),str)
                or not re.fullmatch('[0-9a-f]{64}',d['comando_sha256'])
                or not re.fullmatch('[0-9a-f]{64}',d['revisao'])):
            raise ValueError('Recibo inválido.')
        meta = {k:d[k] for k in ('programa','fim','saida','revisao','comando_sha256')}
        if d['vinculo']!=vinculo(pedido,item):
            return dict(estado='criterio_alterado',**meta)
        try:
            atual = versao(raiz,d['arquivos'],cache)
        except (OSError,TypeError,ValueError):
            return dict(estado='arquivo_indisponivel',**meta)
        if atual!=d['revisao'] or d['revisao']!=d['antes']:
            return dict(estado='vencida',**meta)
        return dict(estado='pass' if d['saida']==0 else 'fail',arquivos=d['arquivos'],**meta)
    except (OSError,ValueError,KeyError,TypeError,RecursionError):
        return {'estado':'invalida'}


def executar(raiz,pedido,item,nomes,comando):
    """Só para uso explícito pelo operador local. Nunca recebe comandos do quadro ou MCP."""
    if not comando or not comando[0]:
        raise ValueError('Informe o comando após --.')
    raiz = Path(raiz).resolve()
    arq = local(raiz,pedido['id'],item['id'])
    antes = versao(raiz,nomes)
    arq.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    def salvar(registro):
        registro['sha256']=digest(registro)
        with tempfile.NamedTemporaryFile('w',encoding='utf8',dir=arq.parent,delete=False) as f:
            json.dump(registro,f,indent=2,ensure_ascii=False)
        os.replace(f.name,arq)
    # Se o processo for interrompido, o recibo anterior não pode reaparecer como sucesso.
    inicio = datetime.now(timezone.utc).isoformat()
    chave = vinculo(pedido,item)
    salvar(dict(schema=1,inicio=inicio,vinculo=chave,estado='execucao_incompleta'))
    codigo = subprocess.run(comando,cwd=raiz,shell=False,check=False).returncode
    try:
        depois = versao(raiz,nomes)
    except (OSError,ValueError):
        depois = None
    d = dict(schema=1,vinculo=chave,arquivos=nomes,antes=antes,revisao=depois,
             programa=Path(comando[0]).name,comando_sha256=digest(comando),
             inicio=inicio,fim=datetime.now(timezone.utc).isoformat(),saida=codigo)
    salvar(d)
    return codigo if codigo else (0 if antes==depois else 2)


def main():
    if __package__:
        from .trio import carregar
    else:
        from trio import carregar
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('pedido')
    ap.add_argument('criterio')
    ap.add_argument('--arquivo',action='append',required=True)
    ap.add_argument('--raiz',type=Path,default=Path.cwd())
    if '--' not in sys.argv:
        ap.error('Use -- antes do comando do teste.')
    sep=sys.argv.index('--')
    args=ap.parse_args(sys.argv[1:sep])
    try:
        root=args.raiz.resolve()
        pedido=carregar(root,args.pedido)
        item=next((c for c in pedido['criterios'] if c['id']==args.criterio),None)
        if item is None:
            raise ValueError('Critério não registrado no pedido.')
        codigo=executar(root,pedido,item,args.arquivo,sys.argv[sep+1:])
        print('Prova local',args.pedido,args.criterio,consultar(root,pedido,item,{})['estado'],file=sys.stderr)
        return codigo
    except (OSError,ValueError,KeyError,TypeError) as exc:
        ap.error(str(exc))


if __name__=='__main__':
    raise SystemExit(main())
