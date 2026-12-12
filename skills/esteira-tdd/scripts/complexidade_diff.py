#!/usr/bin/env python3
"""complexidade_diff.py — complexidade ciclomática das funções tocadas pela task.

Recebe a medição de uma ferramenta e reprova se alguma função tocada pelo diff
da task passar do teto (padrão 10). Formatos aceitos em --formato:

  eslint-json  saída `-f json` do ESLint com a regra `complexity` em 0
               (assim toda função é reportada com o seu número)
  lizard-csv   saída `lizard --csv`
  tsv          arquivo<TAB>função<TAB>linha_ini<TAB>linha_fim<TAB>cc

Catraca para legado: com --antes (mesma medição feita na versão da base), uma
função que JÁ estava acima do teto passa se não piorou; fica listada como débito.
Função nova, ou que estava dentro do teto, tem de ficar ≤ teto.

Saída: 0 = passou · 1 = reprovou · 2 = erro.
"""
import argparse
import csv
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tdd_diff  # noqa: E402


def ler(caminho):
    if caminho == "-":
        return sys.stdin.read()
    with open(caminho, encoding="utf-8") as f:
        return f.read()


def parse(formato, texto, raiz):
    regs = []
    if formato == "eslint-json":
        for arq in json.loads(texto):
            for m in arq.get("messages", []):
                if m.get("ruleId") != "complexity":
                    continue
                mm = re.search(r"^(.*?) has a complexity of (\d+)", m.get("message", ""))
                if mm:
                    ini = m.get("line", 0)
                    regs.append({"arquivo": tdd_diff.relativo(raiz, arq["filePath"]),
                                 "funcao": mm.group(1).strip(), "ini": ini,
                                 "fim": m.get("endLine") or ini, "cc": int(mm.group(2))})
    elif formato == "lizard-csv":
        # nloc,ccn,token,param,length,location,file,function,long_name,start,end
        for linha in csv.reader(texto.splitlines()):
            if len(linha) < 11 or not linha[1].strip().isdigit():
                continue
            regs.append({"arquivo": tdd_diff.relativo(raiz, linha[6]), "funcao": linha[7],
                         "ini": int(linha[9]), "fim": int(linha[10]), "cc": int(linha[1])})
    else:
        for linha in texto.splitlines():
            p = linha.split("\t")
            if len(p) >= 5 and p[4].strip().isdigit():
                regs.append({"arquivo": tdd_diff.relativo(raiz, p[0]), "funcao": p[1],
                             "ini": int(p[2]), "fim": int(p[3]), "cc": int(p[4])})
    return regs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--raiz", default=".")
    ap.add_argument("--formato", required=True, choices=("eslint-json", "lizard-csv", "tsv"))
    ap.add_argument("--entrada", required=True, help="arquivo da medição atual, ou -")
    ap.add_argument("--antes", help="medição da base (mesmo formato) — habilita a catraca do legado")
    ap.add_argument("--base", default="HEAD")
    ap.add_argument("--teto", type=int)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    try:
        raiz = tdd_diff.raiz_projeto(a.raiz)
        cfg_p = os.path.join(raiz, ".spec", "tdd", "config.json")
        cfg = json.load(open(cfg_p, encoding="utf-8")) if os.path.isfile(cfg_p) else {}
        teto = a.teto if a.teto is not None else int(cfg.get("teto_complexidade", 10))
        depois = parse(a.formato, ler(a.entrada), raiz)
        antes = {}
        if a.antes:
            repetidos = set()
            for r in parse(a.formato, ler(a.antes), raiz):
                chave = (r["arquivo"], r["funcao"])
                if chave in antes:
                    repetidos.add(chave)      # nome ambíguo (ex.: "Arrow function"): sem catraca
                antes[chave] = r["cc"]
            for chave in repetidos:
                del antes[chave]
        diff = tdd_diff.linhas_alteradas(raiz, a.base)
    except (RuntimeError, OSError, ValueError) as e:
        print(f"erro: {e}", file=sys.stderr)
        return 2

    tocadas, reprovadas, debito = [], [], []
    for r in depois:
        faixas = diff.get(r["arquivo"])
        if not faixas or not tdd_diff.toca(faixas, r["ini"], r["fim"]):
            continue
        tocadas.append(r)
        if r["cc"] <= teto:
            continue
        era = antes.get((r["arquivo"], r["funcao"]))
        if era is not None and era > teto and r["cc"] <= era:
            debito.append(dict(r, antes=era))
        else:
            reprovadas.append(dict(r, antes=era))

    resultado = "fail" if reprovadas else "pass"
    saida = {"resultado": resultado, "teto": teto, "funcoes_tocadas": len(tocadas),
             "maior": max((r["cc"] for r in tocadas), default=0),
             "reprovadas": reprovadas, "debito_legado": debito}
    if a.json:
        print(json.dumps(saida, ensure_ascii=False, indent=2))
    else:
        print(f"COMPLEXIDADE: {resultado.upper()} — {len(tocadas)} função(ões) tocada(s), "
              f"maior={saida['maior']}, teto={teto}")
        for r in reprovadas:
            era = f" (antes {r['antes']})" if r["antes"] is not None else ""
            print(f"  ACIMA {r['arquivo']}:{r['ini']} {r['funcao']} cc={r['cc']}{era}")
        for r in debito:
            print(f"  DÉBITO {r['arquivo']}:{r['ini']} {r['funcao']} cc={r['cc']} (antes {r['antes']}, não piorou)")
    return 0 if resultado == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
