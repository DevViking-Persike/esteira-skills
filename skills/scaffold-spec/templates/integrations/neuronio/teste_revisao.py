"""Regressões sobre o fluxo de revisão, sem rede e sem gravar em projetos reais."""
import sqlite3
import tempfile
from pathlib import Path
import unittest

if __package__:
    from .revisar import revisar_trabalho, guardar
else:
    from revisar import revisar_trabalho, guardar


def teste(resultado, rev='r7'):
    return dict(tipo='teste',resultado=resultado,independente=True,
                referencia='origem-privada',revisao=rev)


class Revisao(unittest.TestCase):
    def test_tres_criterios(self):
        provas=[teste('pass'),teste('fail'),teste('pass','r6')]
        itens=[dict(id=f'C{i}',alegacao='concluido',revisao='r7',evidencias=[p])
               for i,p in enumerate(provas,1)]
        r=revisar_trabalho('feature','30-qa',itens)
        self.assertEqual(r['revisar'],['C2','C3'])
        self.assertEqual(r['avaliacao']['correspondencia']['quantidade'],1)
        self.assertEqual(r['avaliacao']['cobertura']['quantidade'],2)
        self.assertEqual(r['avaliacao']['aceitacao']['quantidade'],0)
        self.assertNotIn('testes_passaram',r['rotas'][2]['pacote']['sinais'])
        self.assertEqual(r['rotas'][1]['especialistas'],['evidencias','testes'])

    def test_sem_resposta(self):
        r=revisar_trabalho('prompt','20',[dict(id='C1')])
        self.assertEqual(r['revisar'],['C1'])
        self.assertIsNone(r['avaliacao']['correspondencia']['percentual'])
        self.assertNotIn('resposta_concluida',r['rotas'][0]['pacote']['sinais'])

    def test_resposta_fiel_a_reprovacao(self):
        evidencia=dict(tipo='decisao',resultado='fail',revisao='r7',referencia='ata',oficial=True)
        item=dict(id='C2',revisao='r7',alegacao='falhou',evidencias=[evidencia])
        r=revisar_trabalho('task','entrega',[item])
        self.assertEqual(r['avaliacao']['correspondencia']['percentual'],100)
        self.assertEqual(r['avaliacao']['aceitacao']['quantidade'],0)
        self.assertEqual(r['revisar'],['C2'])
        self.assertNotIn('testes_passaram',r['rotas'][0]['pacote']['sinais'])

    def test_persistencia_opcional(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            db=root/'.acompanhamento/historico.sqlite3'
            r=revisar_trabalho('task','30-qa',[dict(id='T3',criterio='texto privado',
                revisao='r7',alegacao='concluido',evidencias=[teste('fail')])])
            self.assertFalse(db.exists())
            with self.assertRaises(ValueError):
                guardar(root,'../fora',r)
            guardar(root,'T-1',r)
            con=sqlite3.connect(db)
            try:
                rows=con.execute('SELECT * FROM revisoes').fetchall()
                self.assertEqual(rows[0][5:],(1,1,1,0,0,1))
                self.assertNotIn('origem-privada',str(rows))
                self.assertNotIn('texto privado',str(rows))
            finally:
                con.close()


if __name__=='__main__':
    unittest.main()
