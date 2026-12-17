"""Executa um cenário isolado com o kanban real, sem chamar agentes."""
from pathlib import Path
import json
import tempfile
import subprocess
import sys
from itertools import product
from leitura import acompanhar, alerta
from entrada import preparar_trabalho, resumir
from monitor import publicar


def main(script):
    if not script.is_file():raise SystemExit('Informe o caminho de kanban.py')
    for a,b,c,d in product([0,1],repeat=4):
        assert alerta(a,b,c,d)==bool(a and b and not c and not d)
    for tipo in ('prompt','task','feature'):
        draft=preparar_trabalho(tipo,'Atividade de teste',['Verificar saída'])
        assert len(resumir(draft))==12 and resumir(draft)[0]['percentual']==0
        draft['etapas']['00-discovery'][0].update(estado='evidencia',referencia='a')
        draft['etapas']['00-discovery'][1].update(estado='bloqueado',referencia='b')
        draft['etapas']['deploy'][0].update(estado='na',referencia='c')
        draft['etapas']['deploy'][1].update(estado='na',referencia='c')
        assert resumir(draft)[0]['percentual']==50 and resumir(draft)[-1]['percentual'] is None
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp).resolve()
        subprocess.run([sys.executable,str(Path(__file__).with_name('entrada.py')),'novo','F-01','feature','Quadro','--aceite','Exibir alerta'],cwd=root,check=True,capture_output=True)
        assert len(acompanhar(root)['pedidos'][0]['etapas'])==12
        assert 'F-01' in (root/'.acompanhamento/index.html').read_text()
        def k(*args,entrada=''):
            p=subprocess.run([sys.executable,str(script),*args],cwd=root,input=entrada,
                          capture_output=True,text=True,check=False)
            assert p.returncode==0,(p.stderr,p.stdout)
            return p.stdout.strip()
        k('init')
        story=k('nova-story','--sprint','sprint-01-teste','--slug','painel','--titulo','painel')
        arq=root/story
        arq.write_text(arq.read_text().replace('### T01 — <título>', '### T01 — título').replace(
                       '## Estado','### T02 — validar\n**Aceite**\n- [ ] Dado x quando y então z\n\n#### Documentação\n\n## Estado'))
        tasks=[dict(id='T01',titulo='Mostrar estado <script>',depende_de=[]),dict(id='T02',titulo='Validar',depende_de=['T01'])]
        k('tasks',story,'--de','-',entrada=json.dumps(dict(toca={},tasks=tasks)))
        k('aprovar',story,'--por','teste-automatizado')
        k('modo',story,'grafo','--motivo','teste local','--criterio','G2')
        k('publicar',story)
        q=acompanhar(root)
        assert q['tarefas'][0]['estado']=='Na fila' and q['tarefas'][1]['dependencias']==['T01']
        card=json.loads(k('pegar','--executor','codex'))
        antes=arq.read_bytes()
        q=acompanhar(root)
        assert q['tarefas'][0]['executores']==['codex · red']
        assert q['tarefas'][0]['estado']=='Em andamento'
        html=publicar(root,q).read_text()
        assert 'Mostrar estado &lt;script&gt;' in html and arq.read_bytes()==antes
        k('concluir',card['id'],'--no','red','--resultado','fail','--motivo','faltou teste','--evidencia','verificação local')
        q=acompanhar(root)
        assert q['tarefas'][0]['historico'][-1]['resultado']=='fail'
        assert not q['avisos'],q
        pendente=next((root/'.spec/kanban/a-fazer').glob('*.json'))
        pendente.rename(root/'ausente.json')
        q=acompanhar(root)
        assert q['avisos'] and q['tarefas'][0]['estado']=='Conferir'
        (root/'.spec/esteira-state.yaml').write_text('schema: 1\nsprint_ativa: 01\netapa: 10a\nawaiting: humano:10a\n')
        assert acompanhar(root)['cursor']['awaiting']=='humano:10a'
        print('OK · 16 combinações do neurônio, três tipos de pedido, 12 etapas, fila, executor, dependência, falha, cartão ausente e espera humana.')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Informe o caminho de kanban.py')
    main(Path(sys.argv[1]).resolve())
