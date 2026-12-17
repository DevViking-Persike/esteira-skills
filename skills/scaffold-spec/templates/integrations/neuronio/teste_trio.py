"""Revisão consultiva e recibos. Somente diretórios temporários e subprocessos locais."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from .trio import analisar, carregar, consultar_revisao
    from .entrada import preparar_trabalho
    from .leitura import acompanhar, resumo_para_consulta
    from .monitor import publicar
    from .provas import executar, local
else:
    from trio import analisar, carregar, consultar_revisao
    from entrada import preparar_trabalho
    from leitura import acompanhar, resumo_para_consulta
    from monitor import publicar
    from provas import executar, local


class Trio(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz=Path(tmp.name).resolve()
        self.arq=self.raiz/'revisoes.local/T-1.json'
        self.arq.parent.mkdir()
        self.fonte=self.raiz/'entrega.txt'
        self.fonte.write_text('entregue')
        self.obj=dict(tipo='task',titulo='Teste local',etapa='20',criterios=[
            dict(id='C1',criterio='Salvar',alegacao='concluido')])
        self.salvar()

    def salvar(self):
        self.arq.write_text(json.dumps(self.obj))

    def rodar(self,codigo=0,comando=None):
        p=carregar(self.raiz,'T-1')
        return executar(self.raiz,p,p['criterios'][0],['entrega.txt'],
                        [sys.executable,'-c',comando or f'import sys;sys.exit({codigo})'])

    def ler(self):
        return consultar_revisao(self.raiz,'T-1')

    def test_sucesso_nao_concede_aceite(self):
        self.assertEqual(self.rodar(),0)
        r=self.ler()
        self.assertEqual(r['resumo']['fidelidade_pct'],100)
        self.assertEqual(r['revisar'],[])
        self.assertFalse(r['aceite_alterado'])
        self.assertNotIn('sys.exit',local(self.raiz,'T-1','C1').read_text())

    def test_falha_declarada_e_falha_oculta(self):
        self.rodar()
        self.assertEqual(self.rodar(1),1)
        r=self.ler()
        self.assertEqual(r['resumo']['por_estado'],{'divergencia':1})
        self.assertEqual(r['resumo']['fidelidade_pct'],0)
        self.obj['criterios'][0]['alegacao']='falhou'
        self.salvar()
        r=self.ler()
        self.assertEqual(r['resumo']['por_estado'],{'falha_relatada':1})
        self.assertEqual(r['resumo']['fidelidade_pct'],100)
        self.assertEqual(r['resumo']['testes_positivos'],0)
        self.assertEqual(r['revisar'],['C1'])

    def test_arquivo_ou_criterio_alterado(self):
        self.rodar()
        self.fonte.write_text('outra versão')
        self.assertEqual(self.ler()['resumo']['por_estado'],{'versao_distinta':1})
        self.fonte.unlink()
        self.assertEqual(self.ler()['resumo']['por_estado'],{'prova_invalida':1})
        self.fonte.write_text('entregue')
        self.obj['criterios'][0]['criterio']='Outro escopo'
        self.salvar()
        self.assertEqual(self.ler()['resumo']['por_estado'],{'versao_distinta':1})

    def test_mudanca_durante_o_teste(self):
        r=self.rodar(comando="from pathlib import Path;Path('entrega.txt').write_text('mudou')")
        self.assertNotEqual(r,0)
        self.assertEqual(self.ler()['resumo']['com_teste_local'],0)

    def test_prova_editada_ou_interrompida(self):
        self.rodar(1)
        p=local(self.raiz,'T-1','C1')
        d=json.loads(p.read_text())
        d['saida']=0
        p.write_text(json.dumps(d))
        self.assertEqual(self.ler()['resumo']['por_estado'],{'prova_invalida':1})
        self.rodar()
        with patch('subprocess.run',side_effect=OSError('interrompido')):
            with self.assertRaises(OSError):
                self.rodar()
        self.assertEqual(self.ler()['resumo']['com_teste_local'],0)

    def test_declaracao_inventada(self):
        for tipo,marca in [('decisao','oficial'),('teste','independente')]:
            e=dict(tipo=tipo,referencia='declarada',revisao='qualquer',resultado='pass')
            e[marca]=True
            r=analisar([dict(id='C1',alegacao='concluido',revisao='qualquer',evidencias=[e])])
            self.assertEqual(r['resumo']['por_estado'],{'fonte_declarada':1})
            self.assertEqual(r['resumo']['com_teste_local'],0)
            self.assertIsNone(r['resumo']['fidelidade_pct'])
            self.assertFalse(r['aceite_alterado'])

    def test_conflito(self):
        c=self.obj['criterios'][0]
        c.update(revisao='rev',evidencias=[dict(tipo='teste',resultado='fail',independente=True,
                 referencia='qa',revisao='rev')])
        self.salvar()
        self.rodar()
        r=self.ler()
        self.assertEqual(r['resumo']['por_estado'],{'conflito':1})
        self.assertEqual(r['resumo']['comparaveis'],0)

    def test_pedido_com_omissoes_ou_sem_resposta(self):
        self.arq.unlink()
        p=self.raiz/'.acompanhamento/pedidos/T-1.json'
        p.parent.mkdir(parents=True)
        pedido=preparar_trabalho('feature','Objetivo',['Salvar'])
        p.write_text(json.dumps(pedido))
        r=self.ler()
        self.assertEqual(r['resumo']['por_estado'],{'sem_resposta':17})
        self.arq.write_text(json.dumps(dict(alegacoes={'20:1':'concluido'})))
        r=self.ler()
        self.assertEqual(r['resumo']['omissoes'],16)
        self.assertEqual(r['resumo']['por_estado']['sem_comprovacao'],1)
        self.assertEqual(json.loads(p.read_text()),pedido)
        self.arq.write_text(json.dumps({'alegacoes':{'AUSENTE':'concluido'}}))
        self.assertRaises(ValueError,self.ler)

    def test_recusa_caminhos_e_injecao_de_comando(self):
        p=carregar(self.raiz,'T-1')
        (self.raiz/'atalho').symlink_to(self.fonte)
        with patch('subprocess.run') as run:
            for nome in ['atalho','../externo','/tmp/fora','.env']:
                self.assertRaises(ValueError,executar,self.raiz,p,p['criterios'][0],[nome],['ignorar'])
            self.assertRaises(ValueError,consultar_revisao,self.raiz,'../T-1')
            self.arq.write_text('{"comando":"nao executar"}')
            self.assertTrue(acompanhar(self.raiz)['avisos'])
            run.assert_not_called()

    def test_monitor_nao_muda_arquivos_e_escapa_html(self):
        self.obj['titulo']='Texto </script><script>alert(1)</script>'
        self.salvar()
        self.rodar()
        antes=self.arq.read_bytes()
        with patch('subprocess.run') as run:
            d=acompanhar(self.raiz)
            publicar(self.raiz,d)
            self.assertNotIn('criterios',resumo_para_consulta(self.raiz)['revisoes'][0])
            self.assertEqual(antes,self.arq.read_bytes())
            html=(self.raiz/'.acompanhamento/revisao.html').read_text()
            self.assertNotIn('</script><script>alert(1)',html)
            self.assertNotIn('__PARECERES__',html)
            self.fonte.write_text('mudou')
            self.assertNotEqual(acompanhar(self.raiz),d)
            run.assert_not_called()

    def test_inventario_invalido_preserva_pareceres(self):
        for malformado in ['{','{"tarefas": [null]}','null']:
            (self.raiz/'trabalho.local.json').write_text(malformado)
            d=acompanhar(self.raiz)
            self.assertTrue(d['avisos'])
            self.assertEqual(d['revisoes'][0]['id'],'T-1')
            publicar(self.raiz,d)


if __name__=='__main__':
    unittest.main()
