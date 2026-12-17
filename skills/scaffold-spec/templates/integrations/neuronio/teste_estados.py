"""As etapas do kanban não concedem a aprovação reservada ao responsável."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

if __package__:
    from .leitura import acompanhar
    from .painel import gerar
    from .consultas import quadro
else:
    from leitura import acompanhar
    from painel import gerar
    from consultas import quadro


class Estados(unittest.TestCase):
    def ler(self, estado, tarefa='entregue', pendentes=None, historico=None):
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / '.spec/sprints/s1/story-01.md'
            p.parent.mkdir(parents=True)
            s = dict(schema=1, sprint='s1', story='story-01', status=estado,
                     publicada=estado not in ('aprovada', 'refinamento'),
                     tasks={'T01': dict(status=tarefa, pendentes=[], historico=historico or [])},
                     fechamento=dict(pendentes=pendentes or []))
            p.write_text('<!-- tdd:estado:inicio -->\n```json\n' + json.dumps(s) +
                         '\n```\n<!-- tdd:estado:fim -->')
            antes = p.read_bytes()
            dados = acompanhar(tmp)
            self.assertEqual(antes, p.read_bytes())
            return dados, quadro(dados), gerar(dict(leitura='teste', **dados))

    def test_construida(self):
        d, q, html = self.ler('construida')
        self.assertEqual(d['tarefas'][-1]['registro'], 'construida')
        self.assertEqual(q['tarefas'][-1]['estado'], 'Construída · aguarda confirmação')
        for texto in ('Na fila <b>0', 'Aguarda confirmação <b>1',
                      'Concluído <b>1', 'Construída · aguarda confirmação'):
            self.assertIn(texto, html)

    def test_pronta(self):
        _, q, html = self.ler('pronta')
        self.assertEqual(q['tarefas'][-1]['estado'], 'Concluído')
        self.assertIn('Concluído <b>2', html)
        self.assertNotIn('Aguarda confirmação', html)

    def test_nao_publicada(self):
        _, q, html = self.ler('aprovada', 'pendente')
        self.assertEqual(q['tarefas'][0]['estado'], 'Aguarda publicação')
        self.assertIn('Aguarda publicação <b>1', html)
        self.assertIn('Na fila <b>0', html)

    def test_contradicao(self):
        _, q, _ = self.ler('construida', pendentes=['qa'])
        self.assertEqual(q['tarefas'][-1]['estado'], 'Conferir')
        self.assertEqual(len(q['avisos']), 1)

    def test_reincidencia_nao_reabre_entrega(self):
        hist = [dict(no='green', resultado=x) for x in ('fail','fail','pass')]
        hist.append(dict(no='red', resultado='fail'))
        _, q, html = self.ler('pronta', historico=hist)
        t = q['tarefas'][0]
        self.assertEqual(t['estado'], 'Concluído')
        self.assertEqual(t['recorrencias'], {'green':2})
        self.assertIn('green falhou 2 vezes', html)
        self.assertEqual(q['avisos'], [])
