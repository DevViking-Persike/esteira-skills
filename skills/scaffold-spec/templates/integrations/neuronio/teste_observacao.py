"""Previsões prospectivas, usando um Git e um kanban descartáveis."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

if __package__:
    from . import observacao as obs
    from .leitura import acompanhar
    from .consultas import quadro
    from .painel import gerar
else:
    import observacao as obs
    from leitura import acompanhar
    from consultas import quadro
    from painel import gerar


class Prospectivo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.antes = (datetime.now(timezone.utc)-timedelta(seconds=30)).isoformat()
        self.depois = (datetime.now(timezone.utc)+timedelta(seconds=30)).isoformat()
        self.card = dict(id='chave-longa-local', story='story-alfa', sprint='sprint-x',
                         task='T01', no='red', rodada=0, criado=self.antes, devolucoes=0)
        self.p = self.root / '.spec/kanban/a-fazer/teste.json'
        self.p.parent.mkdir(parents=True)
        self.p.write_text(json.dumps(self.card))
        self.doc = self.root / '.spec/sprints/x/story-alfa.md'
        self.doc.parent.mkdir(parents=True)
        self.story = dict(schema=1, status='em_execucao', story='story-alfa', sprint='sprint-x',
                          tasks={'T01':dict(status='em_execucao',rodada=0,pendentes=['red'],
                                            escopo=['exemplo.js'],depende_de=[],historico=[])},
                          fechamento={'historico':[]})
        self.salvar()
        self.modelo = self.root/'modelo.json'
        self.m = dict(versao=1, campos=list(obs.CAMPOS), taxas={k:[0,2] for k in obs.ETAPAS},
                      pesos=[[[0]*8]*15, [0]*8, [[0]*8]*8, [0]*8, [[0]]*8, [1]])
        self.modelo.write_text(json.dumps(self.m))
        self.modelo1 = obs.carregar_modelo(self.modelo)
        (self.root/'exemplo.js').write_text('if (a && b) {}')
        for args in (['init','-q'], ['add','exemplo.js'],
                     ['-c','user.name=Teste','-c','user.email=teste@example.invalid',
                      '-c','commit.gpgSign=false','-c','core.hooksPath=/dev/null','commit','-qm','teste']):
            subprocess.run(['git',*args],cwd=self.root,check=True,capture_output=True)

    def salvar(self):
        self.doc.write_text('<!-- tdd:estado:inicio -->\n```json\n'+json.dumps(self.story)+'\n```\n<!-- tdd:estado:fim -->')

    def concluir(self, pego, resultado, cartao=None):
        self.p.unlink()
        d = self.root/'.spec/kanban/feito'
        d.mkdir()
        c = dict(self.card, pego_em=pego, concluido=self.depois, resultado=cartao or resultado)
        (d/'fim.json').write_text(json.dumps(c))
        self.story['tasks']['T01']['historico'] = [dict(no='red', rodada=0, resultado=resultado, quando=self.depois)]
        self.salvar()

    def test_primeira_previsao_e_conferencia(self):
        inicial = self.p.read_bytes(), self.doc.read_bytes()
        self.assertEqual(obs.registrar(self.root,self.modelo1),1)
        arq = next(obs.pasta(self.root).glob('*.json'))
        texto = arq.read_text()
        self.assertNotIn('story-alfa', texto)
        self.assertNotIn('exemplo.js', texto)
        self.assertNotIn('chave-longa-local', texto)
        self.assertEqual(json.loads(texto)['sinais']['desvios_js'],2)
        self.assertEqual(json.loads(texto)['sinais']['arquivos_recentes'],1)
        self.assertEqual(obs.registrar(self.root, self.modelo1),0)
        self.assertEqual(arq.read_text(),texto)
        self.assertEqual(inicial,(self.p.read_bytes(),self.doc.read_bytes()))
        self.assertEqual(obs.resumo(self.root)['sem_desfecho'],1)
        self.concluir(self.depois, 'fail', 'parada-resolvida')
        m = obs.resumo(self.root)['modelos'][0]
        dados = acompanhar(self.root)
        self.assertEqual(quadro(dados)['observacao']['modelos'][0],m)
        self.assertIn('Previsões em observação', gerar(dict(leitura='teste', **dados)))
        self.assertEqual(m['comparadas'],1)
        self.assertEqual(m['taxa']['perdidas'],1)
        self.assertEqual(m['rede']['detectadas'],1)
        self.assertEqual(obs.registrar(self.root,self.modelo1),0)

    def test_tardia_excluida(self):
        obs.registrar(self.root,self.modelo1)
        self.concluir(self.antes,'pass')
        self.assertEqual(obs.resumo(self.root),dict(sem_desfecho=0, excluidas=1, modelos=[]))

    def test_conflito_excluido(self):
        obs.registrar(self.root,self.modelo1)
        self.concluir(self.depois,'pass','fail')
        self.assertEqual(obs.resumo(self.root)['excluidas'],1)

    def test_nao_inventa_previsoes(self):
        for extra in (dict(pego_em=self.antes),dict(rodada=1),dict(no='*'),
                      dict(devolucoes=1),dict(resultado='pass')):
            self.p.write_text(json.dumps(dict(self.card,**extra)))
            self.assertEqual(obs.registrar(self.root,self.modelo1),0)
        self.assertEqual(obs.resumo(self.root)['sem_desfecho'],0)
        self.assertFalse(obs.pasta(self.root).exists())
        self.assertNotIn('observacao', quadro(acompanhar(self.root)))

    def test_pesos_e_diretorio_invalidos(self):
        self.m['pesos'][0][0][0]=float('nan')
        self.modelo.write_text(json.dumps(self.m))
        self.assertRaises(ValueError, obs.carregar_modelo,self.modelo)
        (self.root/'.acompanhamento').symlink_to(self.root/'.spec',target_is_directory=True)
        self.assertRaises(ValueError, obs.registrar,self.root,self.modelo1)
