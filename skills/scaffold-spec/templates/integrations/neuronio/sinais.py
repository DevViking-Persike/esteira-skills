"""Sinais observáveis de um cartão TDD. Apenas contagens, sem textos do projeto."""
from functools import lru_cache
import math
import os
from pathlib import Path
import re
import subprocess

ETAPAS = ('red', 'green', 'refactor', 'complexidade', 'mutacao', 'entrega', 'revisao', 'qa')
CONTAGENS = ('arquivos', 'dependencias', 'falhas_tarefa', 'falhas_historia',
             'arquivos_recentes', 'desvios_js')
CAMPOS = ETAPAS + ('nova_rodada',) + CONTAGENS
# Escalas fixas. Não dependem de informações sobre execuções futuras.
ESCALAS = (8, 4, 4, 8, 8, 256)
DESVIOS = re.compile(rb'\b(?:if|for|while|case|catch)\b|&&|\|\|')


def vetor(etapa, nova_rodada, contagens):
    if etapa not in ETAPAS:
        raise ValueError('Etapa sem modelo.')
    x = [int(etapa == e) for e in ETAPAS] + [int(nova_rodada)]
    for nome, escala in zip(CONTAGENS, ESCALAS):
        x.append(min(1.0, math.log1p(contagens[nome]) / math.log1p(escala)))
    return x


def git(raiz, *args):
    # Nunca baixa objetos de um clone parcial. Não usa o conteúdo da story como comando.
    return subprocess.check_output(
        ['git', '--no-pager', '--no-replace-objects', '-C', str(raiz), *args],
        stderr=subprocess.DEVNULL, timeout=10,
        env=dict(os.environ, GIT_NO_LAZY_FETCH='1', GIT_TERMINAL_PROMPT='0',
                 GIT_OPTIONAL_LOCKS='0'))


@lru_cache(maxsize=128)
def fotografia(raiz, sha):
    if not re.fullmatch(r'[a-f0-9]{40,64}', sha):
        raise ValueError('O identificador do commit precisa ser completo.')
    arquivos = {}
    for linha in git(raiz, 'ls-tree', '-rlz', sha).split(b'\0'):
        if not linha:
            continue
        meta, nome = linha.split(b'\t', 1)
        modo, tipo, oid, tamanho = meta.split()
        if tipo == b'blob' and modo in (b'100644', b'100755'):
            arquivos[os.fsdecode(nome)] = (oid.decode(), int(tamanho))
    recentes = set()
    for item in git(raiz, 'log', '-5', '--first-parent', '--no-renames',
                    '--no-ext-diff', '--no-textconv', '--format=', '--name-only',
                    '-z', sha, '--').split(b'\0'):
        if item:
            recentes.add(os.fsdecode(item))
    return arquivos, recentes


@lru_cache(maxsize=4096)
def desvios(raiz, oid):
    return len(DESVIOS.findall(git(raiz, 'cat-file', 'blob', oid)))


def contexto(raiz, sha, tarefa, falhas_tarefa, falhas_historia):
    # O escopo é o planejado no momento da consulta, não o diff final da tarefa.
    previsto = set(tarefa.get('escopo', []))
    if not all(isinstance(f, str) for f in previsto):
        raise ValueError('Escopo inválido.')
    arquivos, recentes = fotografia(str(Path(raiz).resolve()), sha)
    total = 0
    for nome in previsto:
        if nome in arquivos and nome.endswith(('.js', '.mjs', '.cjs')) and not nome.startswith(('test/', 'tests/')):
            oid, tamanho = arquivos[nome]
            if tamanho <= 1024 * 1024:
                total += desvios(str(Path(raiz).resolve()), oid)
    return dict(arquivos=len(previsto), dependencias=len(set(tarefa.get('depende_de', []))),
                falhas_tarefa=falhas_tarefa, falhas_historia=falhas_historia,
                arquivos_recentes=len(previsto & recentes), desvios_js=total)
