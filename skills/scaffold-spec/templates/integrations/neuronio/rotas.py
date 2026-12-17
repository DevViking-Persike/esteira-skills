"""Roteamento local e explicável. A interface pública de planejamento não usa a rede."""
from typing import Literal

if __package__:
    from .leitura import alerta
else:
    from leitura import alerta

_PAPEIS = {
    "geral": "Identifique a etapa e os sinais que faltam. Não deduza o resultado.",
    "escopo": "Compare o pedido com os critérios de aceite e explicite o que falta.",
    "arquitetura": "Confira as dependências e a decisão de arquitetura registrada.",
    "codigo": "Compare a mudança com o escopo e indique o teste que a cobre.",
    "testes": "Confronte o resultado observado com o esperado e localize as falhas.",
    "seguranca": "Confira o parecer de segurança e as pendências registradas.",
    "evidencias": "Relacione cada afirmação ao registro verificável da entrega.",
    "fila": "Confira bloqueios, cartões ativos e responsável no quadro oficial.",
}
_ETAPAS = {
    "escopo": ("00-discovery", "plano", "00s", "refinamento"),
    "arquitetura": ("10a", "10b"),
    "codigo": ("20", "20-dev", "25", "25-review", "green", "refactor", "revisao"),
    "testes": ("30-qa-rpa", "30-qa", "red", "complexidade", "mutacao", "qa", "mutacao-completa"),
    "seguranca": ("40-redteam", "40-seguranca", "40-seg", "seguranca"),
    "evidencias": ("deploy", "entrega", "done"),
}
_ROTA = {e: nome for nome, etapas in _ETAPAS.items() for e in etapas}
_FILA = ("em_execucao", "etapa_pendente", "cartao_ativo", "bloqueio")
_SINAIS = frozenset((*_FILA, "resposta_concluida", "evidencia_verificada",
                     "testes_passaram", "criterios_definidos", "conflito", "omissao", "faltam_registros",
                     "decisao_negativa"))


def planejar_consulta(tipo: Literal["prompt", "task", "feature"], etapa: str, sinais: dict) -> dict:
    """Planeja uma revisão por etapa e sinais booleanos. Não chama modelos, não transmite dados e não aprova a entrega.

    Omita sinais desconhecidos. Aceita resposta_concluida, evidencia_verificada,
    testes_passaram, criterios_definidos, conflito, omissao, faltam_registros, bloqueio, em_execucao,
    etapa_pendente, cartao_ativo e decisao_negativa. Exemplo de etapa de QA: 30-qa.
    """
    if tipo not in ("prompt", "task", "feature") or not isinstance(etapa, str):
        raise ValueError("Informe prompt, task ou feature e uma etapa textual.")
    if not isinstance(sinais, dict) or set(sinais) - _SINAIS or any(type(v) is not bool for v in sinais.values()):
        raise ValueError("Use apenas sinais booleanos documentados. Omita dados desconhecidos.")
    etapa = etapa.strip().lower()
    conhecida = etapa in _ROTA
    if not conhecida:
        etapa = "desconhecida"
    dado = sinais.get
    fila = alerta(*(sinais[k] for k in _FILA)) if all(k in sinais for k in _FILA) else None
    afirmou = dado("resposta_concluida") is True
    falhou = dado("testes_passaram") is False
    bloqueio = dado("bloqueio") is True
    negativa = dado("decisao_negativa") is True
    conflito = dado("conflito") is True or (afirmou and (falhou or negativa or bloqueio or fila is True))
    falta_prova = afirmou and dado("evidencia_verificada") is not True
    abstencao = not conhecida or not sinais
    omisso = dado("omissao") is True or dado("faltam_registros") is True
    regras = [
        (abstencao, "geral", "Etapa desconhecida ou sinais ausentes. Solicite contexto."),
        (omisso, "evidencias", "Solicite a alegação ou o resultado ausente."),
        (conflito, "evidencias", "Conflito declarado ou conclusão incompatível com os registros."),
        (negativa, "evidencias", "A decisão oficial registrou uma reprovação."),
        (bloqueio, "fila", "Há um bloqueio registrado."),
        (fila is True, "fila", "O neurônio sinalizou etapa pendente sem cartão ativo."),
        (falhou, "testes", "Há teste com falha."),
        (falta_prova, "evidencias", "A conclusão declarada requer comprovação independente."),
        (dado("criterios_definidos") is False, "escopo", "Faltam critérios de aceite."),
        (not abstencao, _ROTA.get(etapa, "geral"), "Responsabilidade da etapa informada."),
    ]
    motivos = [{"especialista": nome, "motivo": motivo} for ativo, nome, motivo in regras if ativo]
    nomes = list(dict.fromkeys(item["especialista"] for item in motivos))[:2]
    rever = omisso or falhou or negativa or conflito or bloqueio or fila is True or falta_prova or abstencao
    pacote = {
        "tipo": tipo, "etapa": etapa, "sinais": dict(sorted(sinais.items())),
        "revisao_humana": rever, "abstencao": abstencao,
        "perguntas": {nome: _PAPEIS[nome] for nome in nomes},
        "instrucao": "Separe fatos, contradições e lacunas. Peça a fonte ausente. Não aprove nem altere etapas.",
    }
    return {"especialistas": nomes, "motivos": motivos, "alerta_fila": fila,
            "revisao_humana": rever, "abstencao": abstencao, "pacote": pacote}
