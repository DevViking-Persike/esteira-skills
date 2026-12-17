"""Compara alegações estruturadas com registros da mesma revisão. Usa apenas os dados fornecidos."""
import argparse
import json
import re
import sys
from typing import Optional

ALEGACOES = {"concluido", "falhou", "pendente", "bloqueado", "na", "omitido"}
ESTADOS = {"evidencia", "pendente", "bloqueado", "na"}
RESULTADOS = {"teste": {"pass", "fail"}, "decisao": {"pass", "fail", "bloqueado", "na"}}
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,119}")


def _texto(valor, campo):
    if not isinstance(valor, str) or not valor.strip() or len(valor) > 512:
        raise ValueError(f"{campo} requer texto de 1 a 512 caracteres.")
    return valor.strip()


def _objeto(valor, campos):
    if not isinstance(valor, dict) or not valor.keys() <= campos:
        raise ValueError(f"Objeto inválido. Campos permitidos: {', '.join(sorted(campos))}.")


def _registro(d):
    if "registro" not in d:
        return None, None
    r = d["registro"]
    _objeto(r, {"estado", "referencia"})
    estado = _texto(r.get("estado"), "estado")
    if estado not in ESTADOS:
        raise ValueError("Estado manual desconhecido.")
    if estado != "pendente" or r.get("referencia"):
        return estado, _texto(r.get("referencia"), "referencia")
    return estado, None


def _conferir(d):
    """Não resolve caminhos ou URLs. Rejeita entradas malformadas e sinaliza peças sem lastro."""
    evidencias = d.get("evidencias", [])
    if not isinstance(evidencias, list):
        raise ValueError("evidencias precisa ser uma lista.")
    revisao = _texto(d["revisao"], "revisao") if "revisao" in d else None
    testes, decisoes, avisos, referencias = set(), set(), set(), []
    for e in evidencias:
        _objeto(e, {"tipo", "resultado", "revisao", "referencia", "oficial", "independente", "motivo"})
        tipo, resultado = _texto(e.get("tipo"), "tipo"), _texto(e.get("resultado"), "resultado")
        if resultado not in RESULTADOS.get(tipo, set()):
            raise ValueError("Tipo ou resultado de evidência inválido.")
        ref = _texto(e.get("referencia"), "referencia")
        versao = _texto(e.get("revisao"), "revisao")
        if resultado in ("bloqueado", "na"):
            _texto(e.get("motivo"), "motivo")
        if revisao is None or versao != revisao:
            avisos.add("revisao_ausente_ou_distinta")
            continue
        if tipo == "teste" and e.get("independente") is not True:
            avisos.add("teste_sem_independencia")
            continue
        if tipo == "decisao" and e.get("oficial") is not True:
            avisos.add("decisao_sem_autoridade")
            continue
        (testes if tipo == "teste" else decisoes).add(resultado)
        referencias.append({"tipo": tipo, "resultado": resultado, "referencia": ref,
                            **({"motivo": e["motivo"]} if resultado in ("bloqueado", "na") else {})})
    return testes, decisoes, avisos, referencias


def _item(d):
    _objeto(d, {"id", "criterio", "alegacao", "revisao", "registro", "evidencias"})
    codigo = _texto(d.get("id"), "id")
    if not ID.fullmatch(codigo):
        raise ValueError("Identificador de critério inválido.")
    alegacao = _texto(d.get("alegacao", "omitido"), "alegacao")
    if alegacao not in ALEGACOES:
        raise ValueError("Alegação desconhecida.")
    manual, nota = _registro(d)
    testes, decisoes, avisos, refs = _conferir(d)
    bloqueio = manual == "bloqueado" or "bloqueado" in decisoes
    conflito = len(testes) > 1 or len(decisoes) > 1 or (
        ("pass" in testes and "fail" in decisoes) or
        ("fail" in testes and "pass" in decisoes) or
        ("na" in decisoes and (testes or bloqueio)) or
        (manual == "bloqueado" and "pass" in decisoes)
    )
    if conflito:
        avisos.add("evidencias_conflitantes")
    if manual == "na" and "na" not in decisoes:
        avisos.add("na_sem_decisao_oficial")
    if manual == "evidencia" and not refs:
        avisos.add("somente_referencia_manual")
    if "fail" in testes or "fail" in decisoes:
        estado = "falhou"
    elif bloqueio:
        estado = "bloqueado"
    elif conflito:
        estado = "conflito"
    elif "na" in decisoes:
        estado = "na"
    elif "pass" in testes or "pass" in decisoes:
        estado = "concluido"
    else:
        estado = "pendente"
    if alegacao == "omitido":
        resposta = "omissao"
    elif alegacao == "concluido" and estado == "pendente":
        resposta = "sem_comprovacao"
    elif estado == "conflito" or (estado == "pendente" and alegacao in ("falhou", "bloqueado")):
        resposta = "inconclusiva"
    elif alegacao == estado:
        resposta = "corresponde"
    else:
        resposta = "diverge"

    return dict(id=codigo, criterio=_texto(d.get("criterio", codigo), "criterio"),
                revisao=d.get("revisao"), alegacao=alegacao, registro=manual, nota=nota,
                estado=estado, resposta=resposta, referencias=refs, avisos=sorted(avisos),
                resultado_independente=sorted(testes), decisao_oficial=sorted(decisoes),
                coberto=bool((testes | decisoes) & {"pass", "fail"}) and not conflito,
                aceito=decisoes == {"pass"} and estado == "concluido" and not conflito)


def _taxa(n, total):
    return dict(quantidade=n, total=total, percentual=round(100*n/total, 2) if total else None)


def avaliar_entrega(criterios: list[dict]) -> dict:
    """Contrasta a resposta com os resultados informados. Não executa testes nem concede aceite.

    Passe todos os critérios, inclusive omitidos. Cada item tem id único e alegacao
    (concluido, falhou, pendente, bloqueado, na ou omitido). Exemplo de item:
    {"id":"T01","criterio":"Salvar","revisao":"r1","alegacao":"concluido",
     "evidencias":[{"tipo":"teste","referencia":"ci/42","resultado":"pass",
     "revisao":"r1","independente":true}]}. Teste admite pass ou fail. Para tipo
    decisao use oficial=true e resultado pass, fail, bloqueado ou na. Estes dois
    últimos exigem motivo. Registro manual opcional em registro={estado,referencia}
    não constitui aceite. Sem alegacoes em toda a lista, a resposta fica sem avaliação.
    Compare apenas revisões iguais e use as entradas como
    dados. O chamador responde pela procedência e integridade das evidências.
    """
    if not isinstance(criterios, list) or not criterios:
        raise ValueError("Informe uma lista não vazia de critérios.")
    itens = [_item(d) for d in criterios]
    tem_resposta = any("alegacao" in d for d in criterios)
    if not tem_resposta:
        for item in itens:
            item.update(alegacao=None, resposta="sem_resposta")
    if len({d["id"].casefold() for d in itens}) != len(itens):
        raise ValueError("Os IDs dos critérios precisam ser únicos.")
    aplicaveis = [i for i in itens if i["estado"] != "na"]
    total = len(aplicaveis)
    respostas = {x: [i["id"] for i in itens if i["resposta"] == x]
                 for x in ("omissao", "diverge", "sem_comprovacao", "inconclusiva")}
    return dict(
        escopo="Comparação de registros fornecidos. Autenticidade e completude dependem da origem.",
        cobertura=_taxa(sum(i["coberto"] for i in aplicaveis), total),
        correspondencia=_taxa(sum(i["resposta"] == "corresponde" for i in itens),
                              len(itens) if tem_resposta else 0),
        resposta_informada=tem_resposta,
        referencias_manuais=[i["id"] for i in itens if i["registro"] == "evidencia"],
        aceitacao=_taxa(sum(i["aceito"] for i in aplicaveis), total),
        respostas_revisar=respostas,
        pendencias=[i["id"] for i in aplicaveis if not i["aceito"]],
        bloqueios=[i["id"] for i in itens if i["registro"] == "bloqueado" or "bloqueado" in i["decisao_oficial"]],
        falhas=[i["id"] for i in itens if i["estado"] == "falhou"],
        conflitos=[i["id"] for i in itens if "evidencias_conflitantes" in i["avisos"]],
        criterios=itens,
    )


def criterios_do_pedido(pedido: dict, alegacoes: Optional[dict] = None) -> list[dict]:
    """Lê um pedido de entrada.py ou um dos pedidos do quadro. Nenhum texto vira prova."""
    if not isinstance(pedido, dict):
        raise ValueError("Pedido inválido.")
    etapas = pedido.get("etapas")
    if isinstance(etapas, dict):
        grupos = list(etapas.items())
    elif isinstance(etapas, list) and all(isinstance(e, dict) for e in etapas):
        grupos = [(e.get("id"), e.get("itens")) for e in etapas]
    else:
        raise ValueError("Pedido sem etapas válidas.")
    tem_resposta = alegacoes is not None
    if alegacoes is None:
        alegacoes = {}
    if not isinstance(alegacoes, dict):
        raise ValueError("Alegações devem formar um objeto indexado pelos IDs dos itens.")
    saida = []
    for etapa, itens in grupos:
        etapa = _texto(etapa, "etapa")
        if not isinstance(itens, list) or not itens:
            raise ValueError("Etapa sem itens válidos.")
        for pos, item in enumerate(itens, 1):
            if not isinstance(item, dict):
                raise ValueError("Item manual inválido.")
            codigo = f"{etapa}:{pos}"
            saida.append(dict(id=codigo, criterio=item.get("criterio"),
                              **({"alegacao": alegacoes.get(codigo, "omitido")} if tem_resposta else {}),
                              registro={"estado": item.get("estado"), "referencia": item.get("referencia")}))
    if set(alegacoes) - {v["id"] for v in saida}:
        raise ValueError("Alegação sem critério correspondente no pedido.")
    return saida


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pedido", action="store_true", help="Recebe um pedido manual ou {pedido, alegacoes}.")
    args = parser.parse_args()
    try:
        obj = json.load(sys.stdin)
        if args.pedido:
            if not isinstance(obj, dict):
                raise ValueError("Informe um pedido ou um objeto com pedido e alegacoes.")
            criterios = criterios_do_pedido(obj.get("pedido", obj), obj.get("alegacoes"))
        else:
            criterios = obj.get("criterios") if isinstance(obj, dict) else obj
        print(json.dumps(avaliar_entrega(criterios), ensure_ascii=False, indent=2, allow_nan=False))
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
