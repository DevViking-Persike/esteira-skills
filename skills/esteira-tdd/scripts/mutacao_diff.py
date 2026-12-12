#!/usr/bin/env python3
"""mutacao_diff.py — nota de mutação só das linhas alteradas pela task.

Lê um relatório no formato mutation-testing-report-schema (o `mutation.json`
do StrykerJS / Stryker.NET / Stryker4s) e calcula a nota considerando apenas
os mutantes que caem nas linhas do diff da task (árvore de trabalho × base).

  nota = (Killed + Timeout) / (Killed + Timeout + Survived + NoCoverage)

Saída: 0 = passou (nota ≥ piso) · 1 = reprovou · 2 = erro/inconclusivo.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tdd_diff  # noqa: E402

MORTOS = {"Killed", "Timeout"}
VIVOS = {"Survived", "NoCoverage"}


def carregar_cfg(raiz):
    p = os.path.join(raiz, ".spec", "tdd", "config.json")
    if os.path.isfile(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return {}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--raiz", default=".")
    ap.add_argument("--relatorio", help="mutation.json (padrão: comandos.relatorio_mutacao do config)")
    ap.add_argument("--base", default="HEAD")
    ap.add_argument("--piso", type=float, help="nota mínima em %% (padrão: piso_mutacao do config, 80)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    try:
        raiz = tdd_diff.raiz_projeto(a.raiz)
        cfg = carregar_cfg(raiz)
        piso = a.piso if a.piso is not None else float(cfg.get("piso_mutacao", 80))
        rel_path = a.relatorio or cfg.get("comandos", {}).get("relatorio_mutacao")
        if not rel_path:
            raise RuntimeError("informe --relatorio ou comandos.relatorio_mutacao no config")
        caminho = rel_path if os.path.isabs(rel_path) else os.path.join(raiz, rel_path)
        with open(caminho, encoding="utf-8") as f:
            rel = json.load(f)
        diff = tdd_diff.linhas_alteradas(raiz, a.base)
    except (RuntimeError, OSError, ValueError) as e:
        print(f"erro: {e}", file=sys.stderr)
        return 2

    fontes = cfg.get("fontes", [])
    testes = cfg.get("testes", [])
    arquivos_rel = {tdd_diff.relativo(raiz, k): v for k, v in rel.get("files", {}).items()}

    cont = {"Killed": 0, "Timeout": 0, "Survived": 0, "NoCoverage": 0, "outros": 0}
    vivos, fora = [], []
    for arq, faixas in sorted(diff.items()):
        if tdd_diff.casa(arq, testes):
            continue
        if arq not in arquivos_rel:
            if fontes and tdd_diff.casa(arq, fontes):
                fora.append(arq)
            continue
        for m in arquivos_rel[arq].get("mutants", []):
            ini = m["location"]["start"]["line"]
            fim = m["location"]["end"]["line"]
            if not tdd_diff.toca(faixas, ini, fim):
                continue
            st = m.get("status")
            if st in cont:
                cont[st] += 1
            else:
                cont["outros"] += 1
            if st in VIVOS:
                vivos.append({"arquivo": arq, "linha": ini, "mutador": m.get("mutatorName"),
                              "status": st, "troca": m.get("replacement")})

    mortos = cont["Killed"] + cont["Timeout"]
    total = mortos + cont["Survived"] + cont["NoCoverage"]
    nota = None if total == 0 else round(100.0 * mortos / total, 2)
    if fora:
        resultado, motivo = "fail", "arquivo de produção alterado que o relatório de mutação não cobre"
    elif nota is None:
        resultado, motivo = "pass", "nenhum mutante nas linhas alteradas"
    elif nota >= piso:
        resultado, motivo = "pass", f"nota {nota}% ≥ piso {piso}%"
    else:
        resultado, motivo = "fail", f"nota {nota}% < piso {piso}%"

    saida = {"resultado": resultado, "motivo": motivo, "nota": nota, "piso": piso,
             "contagem": cont, "sobreviventes": vivos, "fora_do_relatorio": fora,
             "arquivos_no_diff": sorted(diff)}
    if a.json:
        print(json.dumps(saida, ensure_ascii=False, indent=2))
    else:
        print(f"MUTACAO: {resultado.upper()} — {motivo}")
        print(f"  mortos={mortos} sobreviventes={cont['Survived']} sem_cobertura={cont['NoCoverage']} "
              f"outros={cont['outros']}")
        for v in vivos:
            print(f"  VIVO {v['arquivo']}:{v['linha']} {v['mutador']} [{v['status']}] → {v['troca']}")
        for f in fora:
            print(f"  FORA DO RELATÓRIO {f}")
    return 0 if resultado == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
