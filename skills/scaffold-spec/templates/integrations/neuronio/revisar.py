"""Encaminha cada alegação à revisão adequada sem executar agentes ou mudar a esteira."""
import argparse
from datetime import datetime, timezone
import json
import re
from pathlib import Path
import sqlite3
import sys
from typing import Literal
if __package__:
    from .avaliar import avaliar_entrega, criterios_do_pedido
    from .rotas import planejar_consulta
    from .trio import analisar
else:
    from avaliar import avaliar_entrega, criterios_do_pedido
    from rotas import planejar_consulta
    from trio import analisar


def revisar_trabalho(tipo:Literal['prompt','task','feature'], etapa:str, criterios:list[dict]) -> dict:
    """Compara alegações e registros informados. Inclui execução, evidências e segunda opinião.
    Os dados enviados são declarações. Use consultar_revisao para consultar testes locais por ID.
    Use o formato de avaliar_entrega, por exemplo [{"id":"C1","alegacao":"concluido",
    "revisao":"r1","evidencias":[{"tipo":"teste","referencia":"ci/2","resultado":"fail",
    "revisao":"r1","independente":true}]}]. Não autentica a fonte nem aprova etapas.
    """
    avaliacao=avaliar_entrega(criterios)
    planos=[]
    for item in avaliacao['criterios']:
        sinais={'criterios_definidos':True}
        if item['alegacao'] is not None:
            sinais['resposta_concluida']=item['alegacao']=='concluido'
        if item['resultado_independente']:
            sinais['testes_passaram']=item['resultado_independente']==['pass']
        if 'fail' in item['decisao_oficial']:
            sinais['decisao_negativa']=True
        if item['id'] in avaliacao['bloqueios']:
            sinais['bloqueio']=True
        if item['id'] in avaliacao['conflitos'] or item['resposta'] in ('diverge','inconclusiva'):
            sinais['conflito']=True
        if item['estado']=='concluido' and item['coberto']:
            sinais['evidencia_verificada']=True
        if item['resposta']=='omissao':
            sinais['omissao']=True
        if item['estado']=='pendente' and not avaliacao['resposta_informada']:
            sinais['faltam_registros']=True
        plano=planejar_consulta(tipo,etapa,sinais)
        planos.append(dict(id=item['id'],**plano))
    return dict(avaliacao=avaliacao,rotas=planos,tres_especialistas=analisar(criterios),
                revisar=[p['id'] for p in planos if p['revisao_humana']],
                limite='Papéis sugeridos por regras locais. Não houve chamada de modelo ou aprovação.')


def guardar(raiz,identificador,resultado):
    """Persiste somente contagens agregadas mediante opção explícita no terminal."""
    if not re.fullmatch('[A-Za-z0-9_-]{1,48}',identificador):raise ValueError('ID inválido.')
    pasta=raiz/'.acompanhamento'
    arquivo=pasta/'historico.sqlite3'
    if pasta.is_symlink() or arquivo.is_symlink():raise ValueError('Destino inválido.')
    pasta.mkdir(mode=0o700,exist_ok=True)
    if not (pasta/'.gitignore').exists():(pasta/'.gitignore').write_text('*\n')
    a=resultado['avaliacao']
    con=sqlite3.connect(arquivo)
    try:
        with con:
            con.execute('''CREATE TABLE IF NOT EXISTS revisoes (
                id INTEGER PRIMARY KEY, pedido TEXT, data_utc TEXT, tipo TEXT, etapa TEXT,
                aplicaveis INTEGER, com_resultado INTEGER, alegacoes_avaliadas INTEGER,
                correspondem INTEGER, aceitos INTEGER, requerem_revisao INTEGER)''')
            pacote=resultado['rotas'][0]['pacote']
            con.execute('INSERT INTO revisoes VALUES(NULL,?,?,?,?,?,?,?,?,?,?)',(
                identificador,datetime.now(timezone.utc).isoformat(),pacote['tipo'],pacote['etapa'],
                a['cobertura']['total'],a['cobertura']['quantidade'],a['correspondencia']['total'],
                a['correspondencia']['quantidade'],a['aceitacao']['quantidade'],len(resultado['revisar'])))
    finally:
        con.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--registrar',metavar='ID',help='Guarda apenas o resumo no SQLite da pasta atual.')
    args=parser.parse_args()
    try:
        data=json.load(sys.stdin)
        if not isinstance(data,dict):raise ValueError('Esperado um objeto JSON.')
        result=revisar_trabalho(data['tipo'],data['etapa'],data['criterios'])
        if args.registrar:guardar(Path.cwd(),args.registrar,result)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (ValueError,KeyError,TypeError) as exc:parser.error(str(exc))


if __name__=='__main__':main()
