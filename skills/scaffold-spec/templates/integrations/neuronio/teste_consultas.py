"""O resumo não pode ocultar uma divergência, um bloqueio ou uma omissão."""
import json
from pathlib import Path
import tempfile
import unittest

if __package__:
    from .consultas import compacto, ferramentas, quadro
    from .trio import analisar
else:
    from consultas import compacto, ferramentas, quadro
    from trio import analisar


class Resumos(unittest.TestCase):
    def test_conserva_alertas(self):
        itens=[dict(id='A',alegacao='concluido'),dict(id='B'),dict(id='C',alegacao='falhou'),
               dict(id='D',registro=dict(estado='bloqueado',referencia='aguarde')),
               dict(id='E',alegacao='concluido',registro=dict(estado='evidencia',referencia='manual'))]
        r=analisar(itens)
        c=compacto(r)
        alertas={cid:g['parecer'] for g in c['criterios'] for cid in g['ids']}
        self.assertEqual(alertas,{i['id']:i['segunda_opiniao']['motivos'] for i in r['criterios']})
        self.assertEqual(c['revisar'],5)
        self.assertEqual([g['ids'] for g in c['criterios'] if g.get('referencia_manual')],[['E']])

    def test_quadro_e_falhas_anteriores(self):
        t=dict(id='T1',estado='Bloqueado',bloqueio='prazo',historico=[dict(no='qa',resultado='fail'),dict(no='qa',resultado='pass')])
        d=quadro(dict(cursor={},avisos=['alerta'],tarefas=[t],revisoes=[],pedidos=[]))
        self.assertEqual(d['avisos'],['alerta'])
        self.assertEqual(d['tarefas'][0]['falhas'][0]['resultado'],'fail')
        self.assertEqual(d['tarefas'][0]['bloqueio'],'prazo')

    def test_detalhe_isolado(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'revisoes.local').mkdir()
            obj=dict(tipo='task',titulo='Exemplo',etapa='20',
                     criterios=[dict(id='A',criterio='Primeiro'),dict(id='B',criterio='Segundo')])
            (root/'revisoes.local/P.json').write_text(json.dumps(obj))
            _,consulta,_=ferramentas(root)
            self.assertEqual(consulta('P',criterio='A')['item']['id'],'A')
            self.assertNotIn('Segundo',str(consulta('P',criterio='A')))
            self.assertRaises(ValueError,consulta,'P','desconhecido')
            self.assertEqual(len(consulta('P',modo='completo')['criterios']),2)
            self.assertEqual(consulta('P')['criterios'][0]['ids'],['A','B'])


if __name__=='__main__':
    unittest.main()
