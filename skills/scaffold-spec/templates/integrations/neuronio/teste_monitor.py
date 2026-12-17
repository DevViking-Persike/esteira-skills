"""Verifica o kit instalado em um projeto sem kanban ou dependências opcionais."""
from itertools import product
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

if __package__:
    from .consultas import compacto
    from .leitura import alerta
    from .medir_tokens import conferir, contagem
    from .trio import analisar
else:
    from consultas import compacto
    from leitura import alerta
    from medir_tokens import conferir, contagem
    from trio import analisar


class Monitor(unittest.TestCase):
    def test_sem_kanban(self):
        with tempfile.TemporaryDirectory() as projeto:
            raiz = Path(projeto).resolve()
            kit = raiz / '.opennjord/integrations/neuronio'
            shutil.copytree(Path(__file__).resolve().parent, kit,
                            ignore=shutil.ignore_patterns('__pycache__'))
            cursor = raiz / '.spec/esteira-state.yaml'
            cursor.parent.mkdir()
            original = 'schema: 1\nsprint_ativa: 01\netapa: 10a\nawaiting: humano:10a\n'
            cursor.write_text(original, encoding='utf8')

            def rodar(script, *args):
                return subprocess.check_output([sys.executable, '-B', str(kit / script), *args],
                                               cwd=raiz, text=True)

            quadro = json.loads(rodar('monitor.py', '--resumo'))
            self.assertEqual(quadro['cursor']['etapa'], '10a')
            self.assertIn('humano:10a', quadro['avisos'][0])
            saida = raiz / '.acompanhamento'
            self.assertFalse(saida.exists())
            for tipo in ('prompt', 'task', 'feature'):
                rodar('entrada.py', 'novo', tipo, tipo, 'Verificar resultado', '--aceite', 'Abrir painel')
            estado = json.loads(rodar('monitor.py', '--json'))
            self.assertEqual(len(estado['pedidos']), 3)
            self.assertTrue(all(len(p['etapas']) == 12 for p in estado['pedidos']))
            for pagina in ('novo.html', 'index.html', 'revisao.html'):
                self.assertTrue((saida / pagina).is_file())
            self.assertEqual(cursor.read_text(), original)
            self.assertFalse((raiz / '.spec/kanban').exists())

    def test_alerta(self):
        for a,b,c,d in product([0,1], repeat=4):
            self.assertEqual(alerta(a,b,c,d), bool(a and b and not c and not d))

    def test_contagem_preserva_pareceres(self):
        dados = analisar([dict(id='A', alegacao='concluido'), dict(id='B')])
        resumo = compacto(dados)
        conferir(dados, resumo)
        resumo['criterios'][0]['parecer'] = ['compativel']
        self.assertRaises(ValueError, conferir, dados, resumo)
        self.assertEqual(contagem(3512, 340)['reducao_pct'], 90.32)
        self.assertEqual(contagem(100, 110)['reducao_pct'], -10)


if __name__ == '__main__':
    unittest.main()
