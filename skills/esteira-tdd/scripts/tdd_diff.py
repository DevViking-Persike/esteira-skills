#!/usr/bin/env python3
"""tdd_diff.py — linhas alteradas da task (árvore de trabalho × base) e globs.

Como 1 task = 1 commit e as tasks anteriores já estão commitadas, o diff da
task é a árvore de trabalho contra HEAD, mais os arquivos novos não rastreados.
"""
import os
import re
import subprocess


def git(raiz, *args):
    r = subprocess.run(["git", "-C", raiz, *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout


def raiz_projeto(caminho="."):
    """Raiz do projeto (onde fica .spec/); precisa estar dentro de um repositório git.
    Todos os caminhos do diff saem relativos a ela (`--relative`)."""
    raiz = os.path.abspath(caminho)
    git(raiz, "rev-parse", "--git-dir")
    return raiz


def linhas_alteradas(raiz, base="HEAD"):
    """{arquivo: [(ini, fim), …]} com as linhas novas/alteradas; arquivo novo = tudo."""
    alteradas = {}
    atual = None
    for ln in git(raiz, "diff", "-U0", "--no-color", "--no-ext-diff", "--relative", base, "--", ".").splitlines():
        if ln.startswith("+++ "):
            alvo = ln[4:].strip()
            atual = None if alvo == "/dev/null" else re.sub(r"^b/", "", alvo)
            if atual is not None:
                alteradas.setdefault(atual, [])
        elif ln.startswith("@@") and atual is not None:
            m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", ln)
            if m:
                ini, qtd = int(m.group(1)), int(m.group(2) or 1)
                if qtd > 0:
                    alteradas[atual].append((ini, ini + qtd - 1))
    for arq in git(raiz, "ls-files", "--others", "--exclude-standard").splitlines():
        if arq:
            alteradas[arq] = [(1, 10 ** 9)]
    return {a: r for a, r in alteradas.items() if r}


def toca(faixas, ini, fim):
    return any(ini <= b and fim >= a for a, b in faixas)


def glob_regex(padrao):
    """`**/` = qualquer profundidade (inclusive nenhuma), `*` não cruza `/`."""
    out, i = "", 0
    while i < len(padrao):
        if padrao.startswith("**/", i):
            out += "(?:.*/)?"
            i += 3
        elif padrao.startswith("**", i):
            out += ".*"
            i += 2
        elif padrao[i] == "*":
            out += "[^/]*"
            i += 1
        elif padrao[i] == "?":
            out += "[^/]"
            i += 1
        else:
            out += re.escape(padrao[i])
            i += 1
    return re.compile("^" + out + "$")


def casa(caminho, padroes):
    return any(glob_regex(p).match(caminho) for p in padroes or [])


def relativo(raiz, caminho):
    """Normaliza caminho de relatório (absoluto ou relativo) para relativo à raiz do projeto."""
    if os.path.isabs(caminho):
        return os.path.relpath(os.path.realpath(caminho), os.path.realpath(raiz))
    return os.path.normpath(caminho)
