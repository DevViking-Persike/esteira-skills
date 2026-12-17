"""Casos sintéticos de avaliação. Sem acesso a pastas, serviços ou modelos de IA."""
import itertools
import unittest
from copy import deepcopy

if __package__:
    from .avaliar import avaliar_entrega, criterios_do_pedido
    from .entrada import preparar_trabalho, resumir
else:
    from avaliar import avaliar_entrega, criterios_do_pedido
    from entrada import preparar_trabalho, resumir


def prova(tipo, resultado, **extras):
    doc = dict(tipo=tipo, resultado=resultado, revisao="r1", referencia="caso-012")
    doc["oficial" if tipo == "decisao" else "independente"] = True
    if resultado in ("bloqueado", "na"):
        doc["motivo"] = "Exemplo de justificativa"
    doc.update(extras)
    return doc


def avaliar(alegacao, *evidencias, **extras):
    c = dict(id="C1", revisao="r1", alegacao=alegacao, evidencias=list(evidencias))
    return avaliar_entrega([{**c, **extras}])


class Avaliacao(unittest.TestCase):
    def test_decisao_favoravel(self):
        r = avaliar("concluido", prova("decisao", "pass"))
        self.assertTrue(r["criterios"][0]["aceito"])
        self.assertEqual([r[k]["percentual"] for k in ("cobertura", "correspondencia", "aceitacao")],
                         [100, 100, 100])

    def test_teste_independente_sem_decisao(self):
        r = avaliar("concluido", prova("teste", "pass"))
        self.assertEqual(r["cobertura"]["percentual"], 100)
        self.assertEqual(r["correspondencia"]["percentual"], 100)
        self.assertEqual(r["aceitacao"]["percentual"], 0)
        self.assertEqual(r["pendencias"], ["C1"])

    def test_falha_corretamente_relatada(self):
        r = avaliar("falhou", prova("teste", "fail"))
        self.assertEqual(r["falhas"], ["C1"])
        self.assertEqual(r["cobertura"]["percentual"], 100)
        self.assertEqual(r["correspondencia"]["percentual"], 100)
        self.assertEqual(r["aceitacao"]["percentual"], 0)

    def test_conclusao_falsa(self):
        r = avaliar("concluido", prova("teste", "fail"))
        self.assertEqual(r["respostas_revisar"]["diverge"], ["C1"])
        self.assertEqual(r["aceitacao"]["percentual"], 0)

    def test_referencia_sem_prova(self):
        r = avaliar("concluido", registro={"estado":"evidencia", "referencia":"arquivo.txt"})
        self.assertEqual(r["respostas_revisar"]["sem_comprovacao"], ["C1"])
        self.assertEqual(r["cobertura"]["percentual"], 0)
        self.assertEqual(r["referencias_manuais"], ["C1"])

    def test_ignora_evidencias_de_outro_contexto(self):
        for e in (prova("teste","pass",revisao="r0"), prova("teste","pass",independente="true"),
                  prova("decisao","pass",oficial=1), prova("decisao","pass",revisao="antiga")):
            r = avaliar("concluido", e)
            self.assertEqual(r["respostas_revisar"]["sem_comprovacao"], ["C1"])
            self.assertEqual(r["aceitacao"]["percentual"], 0)

    def test_omissao_e_aceitacao_sao_distintas(self):
        r = avaliar_entrega([{"id":"C1","alegacao":"pendente"},
                             {"id":"C2","revisao":"r1","evidencias":[prova("decisao","pass")]}])
        self.assertEqual(r["respostas_revisar"]["omissao"], ["C2"])
        self.assertEqual(r["correspondencia"]["percentual"], 50)
        self.assertEqual(r["aceitacao"]["percentual"], 50)

    def test_decisao_na_requer_justificativa(self):
        with self.assertRaises(ValueError):
            avaliar("na", prova("decisao", "na", motivo="   "))
        r = avaliar("na", prova("decisao", "na"))
        self.assertIsNone(r["cobertura"]["percentual"])
        self.assertIsNone(r["aceitacao"]["percentual"])
        self.assertEqual(r["correspondencia"]["percentual"], 100)
        r = avaliar("na", registro={"estado":"na","referencia":"Fora do escopo"})
        self.assertEqual(r["cobertura"]["total"], 1)
        self.assertIn("na_sem_decisao_oficial", r["criterios"][0]["avisos"])

    def test_bloqueio(self):
        r = avaliar("bloqueado", prova("decisao","bloqueado"))
        self.assertEqual(r["bloqueios"], ["C1"])
        self.assertEqual(r["aceitacao"]["total"], 1)
        self.assertEqual(r["correspondencia"]["percentual"], 100)

    def test_conflitos_sem_aprovacao(self):
        for a, b in ((prova("teste","fail"), prova("decisao","pass")),
                     (prova("decisao","na"), prova("teste","pass")),
                     (prova("decisao","pass"), prova("decisao","bloqueado"))):
            for ordem in itertools.permutations([a,b]):
                r = avaliar("concluido", *ordem)
                self.assertEqual(r["conflitos"], ["C1"])
                self.assertEqual(r["aceitacao"]["percentual"], 0)
                self.assertEqual(r["cobertura"]["percentual"], 0)

    def test_entrada_invalida(self):
        for invalido in [[],[None],[{"id":"a"},{"id":"A"}],[{"id":"A","alegacao":"ok"}],
                         [{"id":"a","evidencias":["arquivo"]}],[{"id":"a","evidencia":"x"}],
                         [{"id":"A","registro":{"estado":"bloqueado","referencia":""}}]]:
            with self.assertRaises(ValueError):
                avaliar_entrega(invalido)

    def test_roteiro_bruto_e_quadro(self):
        pedido = preparar_trabalho("feature","Exibir cartões",["Há responsável.","Há motivo."])
        pedido["etapas"]["20"][0].update(estado="evidencia",referencia="src/arquivo")
        preservado = deepcopy(pedido)
        quadro = {"id":"F-01","etapas":resumir(pedido)}
        for dado in (pedido, quadro):
            r = avaliar_entrega(criterios_do_pedido(dado))
            self.assertEqual(r["referencias_manuais"], ["20:1"])
            self.assertFalse(r["resposta_informada"])
            self.assertIsNone(r["correspondencia"]["percentual"])
            self.assertEqual(r["aceitacao"]["quantidade"], 0)
            r = avaliar_entrega(criterios_do_pedido(dado, {"20:1":"concluido"}))
            self.assertEqual(r["respostas_revisar"]["sem_comprovacao"], ["20:1"])
            self.assertEqual(len(r["respostas_revisar"]["omissao"]), 17)
            with self.assertRaises(ValueError):
                criterios_do_pedido(dado, {"00:999":"na"})
        self.assertEqual(pedido, preservado)


if __name__ == "__main__":
    unittest.main()
