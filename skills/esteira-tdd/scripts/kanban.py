#!/usr/bin/env python3
"""kanban.py — kanban local + máquina de estados da esteira TDD.

Fonte da verdade: o bloco de estado dentro do arquivo da story
(.spec/sprints/<sprint>/story-NN-<slug>.md). O kanban (.spec/kanban/) é só a
fila local de onde Claude Code, Codex e dsh pegam trabalho; ele é reconstruível
a partir do estado (`publicar`). Só este script escreve o bloco de estado.

Só biblioteca padrão. Uso: python3 kanban.py <comando> --help
"""
import argparse
import fcntl
import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timezone

COLUNAS = ("a-fazer", "fazendo", "feito", "parado")
INI, FIM = "<!-- tdd:estado:inicio -->", "<!-- tdd:estado:fim -->"
FERRAMENTAS = os.path.join(".opennjord", "tools", "tdd")

# nó -> papel, skill do gate e nós que podem ser "donos" de uma falha dele
# (o primeiro é o padrão). Espelhado em contract/tdd-contract.yaml (lint).
NOS = {
    "red":          {"papel": "testador",      "skill": "tdd-red",               "donos": ["red"]},
    "green":        {"papel": "implementador", "skill": "tdd-green",             "donos": ["green", "red"]},
    "refactor":     {"papel": "implementador", "skill": "tdd-refactor",          "donos": ["refactor", "green"]},
    "complexidade": {"papel": "verificador",   "skill": "tdd-complexidade",      "donos": ["refactor"]},
    "mutacao":      {"papel": "verificador",   "skill": "tdd-mutacao",           "donos": ["red", "refactor"]},
    "entrega":      {"papel": "implementador", "skill": "tdd-entrega",           "donos": ["entrega", "green"]},
    "revisao":      {"papel": "revisor",       "skill": "tdd-fechamento-story",  "donos": ["revisao"]},
    "qa":           {"papel": "qa",            "skill": "tdd-fechamento-story",  "donos": ["qa"]},
    "seguranca":    {"papel": "seguranca",     "skill": "tdd-fechamento-story",  "donos": ["seguranca"]},
    "mutacao-completa": {"papel": "verificador", "skill": "tdd-fechamento-sprint", "donos": []},
}
NOS_TASK = ("red", "green", "refactor", "complexidade", "mutacao", "entrega")
NOS_STORY = ("revisao", "qa", "seguranca")
SEGUINTE = {"red": ["green"], "green": ["refactor"], "refactor": ["complexidade", "mutacao"]}
CHECAGENS = ("complexidade", "mutacao")
PASTAS_SKILLS = (os.path.join(".opennjord", "skills"), os.path.join(".agents", "skills"),
                 os.path.join(".claude", "skills"), os.path.join(".github", "skills"),
                 os.path.join(".cursor", "skills"))
PASTAS_SKILLS_GLOBAIS = (os.path.join(".claude", "skills"), os.path.join(".agents", "skills"),
                         os.path.join(".codex", "skills"), os.path.join(".copilot", "skills"),
                         os.path.join(".cursor", "skills"))
POR_MODELO = "modelo"   # executor multi-fornecedor: o fornecedor sai do nome do modelo


class Erro(Exception):
    pass


def agora():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------- arquivos
def recurso(nome):
    """Acha um arquivo de apoio: ao lado do script (instalado) ou em ../templates (fonte)."""
    aqui = os.path.dirname(os.path.abspath(__file__))
    for p in (os.path.join(aqui, nome), os.path.join(aqui, "..", "templates", nome)):
        if os.path.isfile(p):
            return p
    raise Erro(f"arquivo de apoio não encontrado: {nome}")


def dir_kanban(raiz):
    return os.path.join(raiz, ".spec", "kanban")


@contextmanager
def trava(raiz):
    os.makedirs(dir_kanban(raiz), exist_ok=True)
    with open(os.path.join(dir_kanban(raiz), ".lock"), "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def escrever(caminho, texto):
    tmp = f"{caminho}.tmp{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(texto)
    os.replace(tmp, caminho)


def carregar_config(raiz):
    p = os.path.join(raiz, ".spec", "tdd", "config.json")
    if not os.path.isfile(p):
        raise Erro("sem .spec/tdd/config.json — rode `kanban.py init`")
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def carregar_story(caminho):
    if not os.path.isfile(caminho):
        raise Erro(f"story não encontrada: {caminho}")
    with open(caminho, encoding="utf-8") as f:
        texto = f.read()
    m = re.search(re.escape(INI) + r"\s*```json\n(.*?)\n```\s*" + re.escape(FIM), texto, re.S)
    if not m:
        raise Erro(f"{caminho}: bloco de estado ausente (crie a story com `nova-story`)")
    return texto, json.loads(m.group(1))


def salvar_story(caminho, texto, st):
    bloco = f"{INI}\n```json\n{json.dumps(st, ensure_ascii=False, indent=2)}\n```\n{FIM}"
    novo = re.sub(re.escape(INI) + r".*?" + re.escape(FIM), lambda _: bloco, texto, flags=re.S)
    escrever(caminho, novo)


def rel(raiz, caminho):
    return os.path.relpath(os.path.abspath(caminho), os.path.abspath(raiz))


def sha(caminho):
    with open(caminho, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


# ------------------------------------------------------------------- cards
def proxima_seq(raiz):
    p = os.path.join(dir_kanban(raiz), ".seq")
    n = 0
    if os.path.isfile(p):
        with open(p) as f:
            n = int(f.read().strip() or 0)
    n += 1
    escrever(p, str(n))
    return n


def listar_cards(raiz, coluna):
    d = os.path.join(dir_kanban(raiz), coluna)
    if not os.path.isdir(d):
        return []
    saida = []
    for nome in sorted(os.listdir(d)):
        if nome.endswith(".json"):
            with open(os.path.join(d, nome), encoding="utf-8") as f:
                saida.append(json.load(f))
    return saida


def achar_card(raiz, card_id):
    for col in COLUNAS:
        p = os.path.join(dir_kanban(raiz), col, card_id + ".json")
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                return col, json.load(f)
    raise Erro(f"card não encontrado: {card_id}")


def gravar_card(raiz, coluna, card):
    escrever(os.path.join(dir_kanban(raiz), coluna, card["id"] + ".json"),
             json.dumps(card, ensure_ascii=False, indent=2) + "\n")


def mover_card(raiz, card, de, para, **extra):
    card.update(extra)
    gravar_card(raiz, de, card)
    os.replace(os.path.join(dir_kanban(raiz), de, card["id"] + ".json"),
               os.path.join(dir_kanban(raiz), para, card["id"] + ".json"))


def modelos_do_papel(cfg, papel):
    return {e: m for e, m in cfg["papeis"].get(papel, {}).items() if m}


def criar_card(raiz, cfg, st, story_arq, no, task=None, rodada=0, **extra):
    papel = "implementador" if no == "*" else NOS[no]["papel"]
    skill = "esteira-tdd" if no == "*" else NOS[no]["skill"]
    seq = proxima_seq(raiz)
    alvo = task or "story"
    card = {
        "id": f"{seq:05d}-{st['story']}-{alvo}-{'loop' if no == '*' else no}",
        "sprint": st["sprint"], "story": st["story"], "story_arquivo": story_arq,
        "task": task, "no": no, "papel": papel, "skill": skill,
        "modelos": modelos_do_papel(cfg, papel), "rodada": rodada,
        "nao_fornecedor": [], "criado": agora(), "executor": None, "devolucoes": 0,
    }
    card.update(extra)
    gravar_card(raiz, "a-fazer", card)
    return card


def remover_pendentes(raiz, story, task=None, nos=None):
    """Tira de a-fazer os cards de uma task (ou do fechamento) — rodada invalidada."""
    d = os.path.join(dir_kanban(raiz), "a-fazer")
    for c in listar_cards(raiz, "a-fazer"):
        if c["story"] == story and c["task"] == task and (nos is None or c["no"] in nos):
            os.remove(os.path.join(d, c["id"] + ".json"))


def cards_ativos(raiz, story):
    return [c for col in ("a-fazer", "fazendo") for c in listar_cards(raiz, col) if c["story"] == story]


# ------------------------------------------------------------------ estado
def nova_task(t):
    return {
        "titulo": t["titulo"], "depende_de": t.get("depende_de", []),
        "escopo": t.get("escopo", []), "status": "pendente", "rodada": 0,
        "pendentes": [], "voltas": {}, "reforco": False, "nos": {},
        "testes_travados": {}, "commit": None, "historico": [],
    }


def secao_task(texto, tid):
    m = re.search(rf"(?m)^###\s+{re.escape(tid)}\b.*?(?=^###\s|^##\s|{re.escape(INI)})", texto, re.S)
    return m.group(0) if m else None


def validar_lista(texto, st):
    tasks = st["tasks"]
    if not tasks:
        raise Erro("story sem lista de tasks — sem lista, a story vira duas (refine de novo)")
    for tid, t in tasks.items():
        sec = secao_task(texto, tid)
        if sec is None:
            raise Erro(f"{tid}: falta a seção `### {tid}` no arquivo da story")
        if not re.search(r"(?m)^\s*- \[[ xX]\]", sec):
            raise Erro(f"{tid}: sem critério de aceite (`- [ ] Dado … quando … então …`)")
        for d in t["depende_de"]:
            if d not in tasks:
                raise Erro(f"{tid}: depende de task inexistente {d}")
    visto, pilha = set(), set()

    def visita(x):
        if x in pilha:
            raise Erro(f"ciclo de dependência passando por {x}")
        if x in visto:
            return
        pilha.add(x)
        for d in tasks[x]["depende_de"]:
            visita(d)
        pilha.discard(x)
        visto.add(x)
    for tid in tasks:
        visita(tid)


def dependentes(st, tid):
    """Task + dependentes transitivos ainda não entregues."""
    afet, fila = {tid}, [tid]
    while fila:
        x = fila.pop()
        for outro, t in st["tasks"].items():
            if x in t["depende_de"] and outro not in afet and t["status"] != "entregue":
                afet.add(outro)
                fila.append(outro)
    return sorted(afet)


def verificar_travas(raiz, t):
    mudou = []
    for arq, h in t["testes_travados"].items():
        p = os.path.join(raiz, arq)
        if not os.path.isfile(p) or sha(p) != h:
            mudou.append(arq)
    return mudou


def fornecedor(cfg, executor, modelo=None):
    """Fornecedor do modelo que o executor roda.

    Executor de um fornecedor só declara o nome (`anthropic`, `openai`…). Executor que roda
    modelos de vários fornecedores declara `"fornecedor": "modelo"`: aí o fornecedor sai do
    nome do modelo, pelo primeiro padrão de `fornecedores_modelo` que casar. Sem casar → None.
    """
    f = (cfg["executores"].get(executor) or {}).get("fornecedor")
    if f != POR_MODELO:
        return f or None
    nome = str(modelo or "").lower()
    for padrao, forn in (cfg.get("fornecedores_modelo") or {}).items():
        if fnmatch.fnmatchcase(nome, padrao.lower()):
            return forn
    return None


def conferir_fornecedores(cfg, executor):
    """Falha fechado: sem fornecedor conhecido a revisão cruzada não teria como valer."""
    sem = sorted({str(m) for papel in cfg["papeis"]
                  for e, m in modelos_do_papel(cfg, papel).items()
                  if e == executor and not fornecedor(cfg, e, m)})
    if sem:
        raise Erro(f"executor `{executor}`: sem fornecedor conhecido para {', '.join(sem)} — declare "
                   f"`executores.{executor}.fornecedor` ou um padrão em `fornecedores_modelo` do config")


def parar(st, alvo, no, motivo, tipo="voltas"):
    alvo["status"] = "parada"
    st["status"] = "parada"
    st["parada"] = {"no": no, "motivo": motivo, "quando": agora(), "tipo": tipo}


def devolver_card(raiz, card, motivo):
    """Devolve o card à fila. Na terceira devolução estaciona o card e para a story:
    ninguém conseguiu executar o nó, e só uma decisão humana (`retomar`) reabre."""
    card["devolucoes"] = card.get("devolucoes", 0) + 1
    destino = "parado" if card["devolucoes"] > 2 else "a-fazer"
    mover_card(raiz, card, "fazendo", destino, executor=None, ultima_devolucao=motivo)
    if destino == "parado":
        arq = os.path.join(raiz, card["story_arquivo"])
        texto, st = carregar_story(arq)
        alvo = st["tasks"][card["task"]] if card["task"] else st["fechamento"]
        if card["no"] == "*" or card.get("rodada") == alvo["rodada"]:      # card de rodada antiga não para nada
            no = (alvo["pendentes"] or ["red"])[0] if card["no"] == "*" else card["no"]
            parar(st, alvo, no, f"card {card['id']} devolvido {card['devolucoes']} vezes sem concluir "
                                f"(último motivo: {motivo})", tipo="devolucao")
            remover_pendentes(raiz, st["story"], task=card["task"])
            salvar_story(arq, texto, st)
    return destino


def avancar_story(raiz, cfg, st, story_arq):
    """Publica o que estiver pronto e reconstrói cards que faltam. Devolve cards criados."""
    criados = []
    if st["status"] not in ("em_execucao", "fechamento"):
        return criados
    modo = st["modo"]["valor"]
    ativos = cards_ativos(raiz, st["story"])

    def tem(task, no):
        return any(c["task"] == task and c["no"] == no for c in ativos)

    if st["status"] == "em_execucao":
        em_exec = [tid for tid, t in st["tasks"].items() if t["status"] == "em_execucao"]
        if not em_exec:
            for tid in sorted(st["tasks"]):
                t = st["tasks"][tid]
                if t["status"] == "pendente" and all(
                        st["tasks"][d]["status"] == "entregue" for d in t["depende_de"]):
                    t["status"], t["pendentes"] = "em_execucao", ["red"]
                    em_exec = [tid]
                    break
        for tid in em_exec:
            t = st["tasks"][tid]
            if modo == "loop":
                if not tem(tid, "*"):
                    criados.append(criar_card(raiz, cfg, st, story_arq, "*", task=tid, rodada=t["rodada"]))
            else:
                for no in t["pendentes"]:
                    if not tem(tid, no):
                        criados.append(criar_card(raiz, cfg, st, story_arq, no, task=tid,
                                                  rodada=t["rodada"], reforco=t["reforco"]))
        if not em_exec and all(t["status"] == "entregue" for t in st["tasks"].values()):
            st["status"] = "fechamento"
            f = st["fechamento"]
            f["rodada"] += 1
            f["pendentes"], f["nos"] = ["revisao"], {}
    if st["status"] == "fechamento":
        f = st["fechamento"]
        autores = {}
        for t in st["tasks"].values():
            green = t["nos"].get("green") or {}
            forn = green.get("fornecedor") or fornecedor(cfg, green.get("executor"), green.get("modelo"))
            if forn:
                autores[forn] = autores.get(forn, 0) + 1
        principal = sorted(autores, key=lambda k: (-autores[k], k))[:1]
        for no in f["pendentes"]:
            if not tem(None, no):
                criados.append(criar_card(raiz, cfg, st, story_arq, no, rodada=f["rodada"],
                                          nao_fornecedor=principal if no == "revisao" else []))
    return criados


# ---------------------------------------------------------------- comandos
def cmd_init(a):
    raiz = a.raiz
    for col in COLUNAS + ("tmp",):
        os.makedirs(os.path.join(dir_kanban(raiz), col), exist_ok=True)
    gi = os.path.join(dir_kanban(raiz), ".gitignore")
    if not os.path.isfile(gi):
        escrever(gi, "# fila local; a verdade está no bloco de estado de cada story\n*\n!.gitignore\n")
    os.makedirs(os.path.join(raiz, ".spec", "tdd"), exist_ok=True)
    cfg = os.path.join(raiz, ".spec", "tdd", "config.json")
    criou_cfg = not os.path.isfile(cfg)
    if criou_cfg:
        shutil.copyfile(recurso("config.json"), cfg)
    destino = os.path.join(raiz, FERRAMENTAS)
    os.makedirs(destino, exist_ok=True)
    aqui = os.path.dirname(os.path.abspath(__file__))
    copiados = []
    if os.path.abspath(destino) != aqui:
        for nome in ("kanban.py", "tdd_diff.py", "mutacao_diff.py", "complexidade_diff.py"):
            shutil.copyfile(os.path.join(aqui, nome), os.path.join(destino, nome))
            copiados.append(nome)
        for nome in ("story.md", "config.json"):
            shutil.copyfile(recurso(nome), os.path.join(destino, nome))
    print(json.dumps({"kanban": rel(raiz, dir_kanban(raiz)), "config": rel(raiz, cfg),
                      "config_criada": criou_cfg, "ferramentas": rel(raiz, destino),
                      "copiados": copiados}, ensure_ascii=False))


def cmd_nova_story(a):
    raiz = a.raiz
    d = os.path.join(raiz, ".spec", "sprints", a.sprint)
    os.makedirs(d, exist_ok=True)
    n = len([x for x in os.listdir(d) if re.match(r"story-\d+-.*\.md$", x)]) + 1
    nome = f"story-{n:02d}-{a.slug}"
    caminho = os.path.join(d, nome + ".md")
    if os.path.exists(caminho):
        raise Erro(f"já existe: {caminho}")
    cfg = carregar_config(raiz)
    st = {
        "schema": 1, "sprint": a.sprint, "story": nome, "status": "refinamento",
        "modo": None, "publicada": False, "limite_voltas": cfg.get("limite_voltas", 3),
        "toca": {"tela": False, "auth": False, "dados": False}, "aprovacoes": [],
        "tasks": {}, "fechamento": {"rodada": 0, "pendentes": [], "voltas": {}, "nos": {}, "historico": []},
        "parada": None,
    }
    with open(recurso("story.md"), encoding="utf-8") as f:
        texto = f.read().replace("{{TITULO}}", a.titulo).replace("{{STORY}}", nome).replace("{{SPRINT}}", a.sprint)
    escrever(caminho, texto)
    salvar_story(caminho, texto, st)
    print(rel(raiz, caminho))


def cmd_tasks(a):
    raiz = a.raiz
    dados = json.load(sys.stdin if a.de == "-" else open(a.de, encoding="utf-8"))
    with trava(raiz):
        texto, st = carregar_story(a.story)
        if st["status"] not in ("refinamento", "replanejando", "correcao"):
            raise Erro(f"lista só muda em refinamento/replanejando/correcao (status: {st['status']})")
        if "toca" in dados:
            if st["publicada"] and dados["toca"] != st["toca"]:
                # ampliar é permitido (mais gates); reduzir depois de publicada não.
                for k, v in st["toca"].items():
                    if v and not dados["toca"].get(k):
                        raise Erro(f"não dá para desmarcar toca.{k} depois de publicada")
            st["toca"] = {k: bool(dados["toca"].get(k)) for k in ("tela", "auth", "dados")}
        for tid in dados.get("remover", []):
            t = st["tasks"].get(tid)
            if t is None:
                raise Erro(f"remover: {tid} não existe")
            if t["status"] not in ("pendente", "replanejar"):
                raise Erro(f"remover: {tid} está {t['status']} — só pendente/replanejar sai da lista")
            del st["tasks"][tid]
        for t in dados.get("tasks", []):
            tid = t["id"]
            if not re.match(r"^T\d{2,}$", tid):
                raise Erro(f"id de task inválido: {tid} (use T01, T02…)")
            atual = st["tasks"].get(tid)
            if atual is None:
                st["tasks"][tid] = nova_task(t)
            elif atual["status"] == "replanejar" or st["status"] == "refinamento":
                atual.update({"titulo": t["titulo"], "depende_de": t.get("depende_de", []),
                              "escopo": t.get("escopo", [])})
            else:
                raise Erro(f"{tid} está {atual['status']} e não foi afetada — o reajuste só mexe "
                           "nas tasks marcadas `replanejar` (ou acrescenta novas)")
        salvar_story(a.story, texto, st)
    print(json.dumps({"tasks": sorted(st["tasks"]), "toca": st["toca"]}, ensure_ascii=False))


def cmd_aprovar(a):
    raiz = a.raiz
    with trava(raiz):
        texto, st = carregar_story(a.story)
        if st["status"] not in ("refinamento", "replanejando", "correcao"):
            raise Erro(f"nada a aprovar (status: {st['status']})")
        validar_lista(texto, st)
        antes = st["status"]
        if antes == "correcao" and not any(t["status"] == "pendente" for t in st["tasks"].values()):
            raise Erro("correção sem task nova — acrescente as tasks de correção antes de aprovar")
        for t in st["tasks"].values():
            if t["status"] == "replanejar":
                t.update({"status": "pendente", "pendentes": [], "nos": {}, "voltas": {},
                          "reforco": False, "testes_travados": {}})
        st["status"] = "aprovada" if antes == "refinamento" else "em_execucao"
        st["parada"] = None
        st["aprovacoes"].append({"por": a.por, "quando": agora(), "de": antes,
                                 "tasks": sorted(st["tasks"])})
        criados = []
        if st["status"] == "em_execucao":
            criados = avancar_story(raiz, carregar_config(raiz), st, rel(raiz, a.story))
        salvar_story(a.story, texto, st)
    print(json.dumps({"status": st["status"], "cards": [c["id"] for c in criados]}, ensure_ascii=False))


def cmd_modo(a):
    raiz = a.raiz
    with trava(raiz):
        texto, st = carregar_story(a.story)
        if st["status"] != "aprovada" or st["publicada"]:
            raise Erro("o modo só é escolhido/trocado com a story aprovada e antes de publicar")
        st["modo"] = {"valor": a.valor, "motivo": a.motivo, "criterios": a.criterio or [],
                      "por": a.por, "quando": agora(),
                      "trocado_de": (st["modo"] or {}).get("valor")}
        salvar_story(a.story, texto, st)
    print(json.dumps(st["modo"], ensure_ascii=False))


def cmd_publicar(a):
    raiz = a.raiz
    cfg = carregar_config(raiz)
    with trava(raiz):
        texto, st = carregar_story(a.story)
        if st["status"] == "aprovada":
            if not st["modo"]:
                raise Erro("escolha o modo antes (`kanban.py modo <story> grafo|loop --motivo …`)")
            st["status"], st["publicada"] = "em_execucao", True
        if st["status"] not in ("em_execucao", "fechamento"):
            raise Erro(f"nada a publicar (status: {st['status']})")
        criados = avancar_story(raiz, cfg, st, rel(raiz, a.story))
        salvar_story(a.story, texto, st)
    print(json.dumps({"status": st["status"], "cards": [c["id"] for c in criados]}, ensure_ascii=False))


def elegivel(cfg, card, executor, papel=None, story=None, no=None):
    modelos = modelos_do_papel(cfg, card["papel"])              # config atual, não o do card
    if executor not in modelos:
        return False
    if fornecedor(cfg, executor, modelos[executor]) in card["nao_fornecedor"]:
        return False
    if papel and card["papel"] != papel:
        return False
    if story and card["story"] != story:
        return False
    if no and card["no"] != no:
        return False
    return True


def caminho_skill(raiz, nome):
    """Arquivo da skill, para a ferramenta que não carrega skills pelo nome. Projeto antes do global."""
    casa = os.path.expanduser("~")
    for base, pasta in ((raiz, p) for p in PASTAS_SKILLS):
        if os.path.isfile(os.path.join(base, pasta, nome, "SKILL.md")):
            return os.path.join(pasta, nome, "SKILL.md")
    for pasta in PASTAS_SKILLS_GLOBAIS:
        p = os.path.join(casa, pasta, nome, "SKILL.md")
        if os.path.isfile(p):
            return p
    return None


def onde_skill(raiz, nome):
    arq = caminho_skill(raiz, nome)
    if arq:
        return f"a skill `{nome}` (se a sua ferramenta não carrega skills pelo nome, leia `{arq}`)"
    return f"a skill `{nome}` (arquivo não encontrado no projeto nem no global — sem ela, devolva o card)"


def instrucao(card, raiz):
    tool = f"python3 {FERRAMENTAS}/kanban.py"
    if card["no"] == "*":
        gates = ", ".join(f"`{caminho_skill(raiz, s) or s}`" for s in
                          ("tdd-red", "tdd-green", "tdd-refactor", "tdd-complexidade", "tdd-mutacao", "tdd-entrega"))
        return (f"Modo loop: carregue {onde_skill(raiz, 'esteira-tdd')}, seção Loop linear, e execute a task "
                f"{card['task']} de {card['story_arquivo']} nó a nó, uma skill de gate por vez ({gates}). "
                f"Registre cada nó com "
                f"`{tool} concluir {card['id']} --no <nó> --resultado pass|fail …` e siga os `proximos`.")
    alvo = f"a task {card['task']}" if card["task"] else "o fechamento"
    return (f"Carregue só {onde_skill(raiz, card['skill'])} e execute somente o nó `{card['no']}` para {alvo} "
            f"de {card['story_arquivo']}. Ao terminar: `{tool} concluir {card['id']} --no {card['no']} "
            f"--resultado pass|fail --evidencia \"…\"`. Não execute outros nós.")


def pegar(raiz, cfg, executor, papel=None, story=None, no=None):
    os.makedirs(os.path.join(dir_kanban(raiz), "tmp"), exist_ok=True)   # rascunho dos medidores
    for card in listar_cards(raiz, "a-fazer"):
        if not elegivel(cfg, card, executor, papel, story, no):
            continue
        modelo = modelos_do_papel(cfg, card["papel"])[executor]
        mover_card(raiz, card, "a-fazer", "fazendo", executor=executor, modelo=modelo,
                   fornecedor=fornecedor(cfg, executor, modelo), pego_em=agora())
        card["instrucao"] = instrucao(card, raiz)
        return card
    return None


def cmd_pegar(a):
    raiz = a.raiz
    cfg = carregar_config(raiz)
    if a.executor not in cfg["executores"]:
        raise Erro(f"executor desconhecido: {a.executor} (config: {sorted(cfg['executores'])})")
    conferir_fornecedores(cfg, a.executor)
    with trava(raiz):
        card = pegar(raiz, cfg, a.executor, a.papel, a.story, a.no)
    if card is None:
        print(json.dumps({"card": None, "motivo": "nenhum card elegível em a-fazer"}, ensure_ascii=False))
        return 4
    print(json.dumps(card, ensure_ascii=False, indent=2))


def registrar(alvo, no, resultado, card, a, rodada, dono=None):
    reg = {"no": no, "resultado": resultado, "executor": card.get("executor"),
           "modelo": card.get("modelo"), "fornecedor": card.get("fornecedor"), "evidencia": a.evidencia or "", "quando": agora(),
           "rodada": rodada}
    if dono:
        reg["dono"] = dono
    if a.motivo:
        reg["motivo"] = a.motivo
    alvo["nos"][no] = reg
    alvo["historico"].append(reg)
    return reg


def concluir_task(raiz, cfg, st, card, a):
    tid, no, modo_loop = card["task"], a.no, card["no"] == "*"
    t = st["tasks"][tid]
    saida = {"task": tid, "no": no, "resultado": a.resultado, "proximos": []}
    if not modo_loop and card["rodada"] != t["rodada"]:
        saida["descartado"] = "rodada antiga — outro nó da mesma task já falhou e reabriu o ciclo"
        return saida, "feito"
    if no not in t["pendentes"]:
        raise Erro(f"{tid}: nó `{no}` não está pendente (pendentes: {t['pendentes']})")

    if a.resultado == "replanejar":
        if not a.motivo:
            raise Erro("replanejar exige --motivo (o que mudou no plano)")
        registrar(t, no, "replanejar", card, a, t["rodada"])
        afetadas = dependentes(st, tid)
        for x in afetadas:
            tx = st["tasks"][x]
            tx.update({"status": "replanejar", "pendentes": []})
            tx["rodada"] += 1
            remover_pendentes(raiz, st["story"], task=x)
        st["status"] = "replanejando"
        saida["afetadas"] = afetadas
        return saida, "feito"

    if a.resultado == "pass":
        if no == "red" and not t["testes_travados"]:
            raise Erro("red só passa com testes travados (`kanban.py travar-testes …`)")
        if no in ("green", "refactor", "entrega"):
            mudou = verificar_travas(raiz, t)
            if mudou:
                raise Erro(f"testes travados foram alterados: {mudou}. Restaure-os, ou conclua como "
                           "`--resultado fail --dono red` se o teste estiver errado.")
        if no == "entrega" and not a.commit:
            raise Erro("entrega exige --commit <sha> (1 task = 1 commit)")
        registrar(t, no, "pass", card, a, t["rodada"])
        t["pendentes"].remove(no)
        if no == "red":
            prox = list(CHECAGENS) if t["reforco"] else ["green"]
            t["reforco"] = False
        elif no in SEGUINTE:
            prox = list(SEGUINTE[no])
        elif no in CHECAGENS:
            ok = all((t["nos"].get(c) or {}).get("resultado") == "pass"
                     and t["nos"][c]["rodada"] == t["rodada"] for c in CHECAGENS)
            prox = ["entrega"] if ok and not t["pendentes"] else []
        else:  # entrega
            t["status"], t["commit"] = "entregue", a.commit
            prox = []
        t["pendentes"] += prox
        saida["proximos"] = prox
        return saida, ("fazendo" if modo_loop and t["status"] != "entregue" else "feito")

    # fail: volta ao nó dono, com limite de voltas
    dono = a.dono or NOS[no]["donos"][0]
    if dono not in NOS[no]["donos"]:
        raise Erro(f"dono inválido para falha de `{no}`: {dono} (aceitos: {NOS[no]['donos']})")
    registrar(t, no, "fail", card, a, t["rodada"], dono=dono)
    t["voltas"][dono] = t["voltas"].get(dono, 0) + 1
    t["rodada"] += 1
    t["pendentes"] = []
    remover_pendentes(raiz, st["story"], task=tid)
    if t["voltas"][dono] > st["limite_voltas"]:
        parar(st, t, dono, f"{tid}: nó `{dono}` estourou o limite de {st['limite_voltas']} voltas "
                           f"(última falha em `{no}`)")
        saida["parada"] = st["parada"]
        return saida, "parado"
    t["reforco"] = (no == "mutacao" and dono == "red")
    t["pendentes"] = [dono]
    saida.update({"dono": dono, "volta": t["voltas"][dono], "limite": st["limite_voltas"],
                  "reforco": t["reforco"], "proximos": [dono]})
    return saida, ("fazendo" if modo_loop else "feito")


def concluir_fechamento(raiz, st, card, a):
    no, f = a.no, st["fechamento"]
    saida = {"no": no, "resultado": a.resultado, "proximos": []}
    if card["rodada"] != f["rodada"]:
        saida["descartado"] = "rodada antiga do fechamento"
        return saida, "feito"
    if no not in f["pendentes"]:
        raise Erro(f"fechamento: nó `{no}` não está pendente (pendentes: {f['pendentes']})")
    if a.resultado == "replanejar":
        raise Erro("fechamento não replaneja: conclua como fail e abra tasks de correção")
    registrar(f, no, a.resultado, card, a, f["rodada"])
    if a.resultado == "pass":
        f["pendentes"].remove(no)
        if no == "revisao":
            toca = st["toca"]
            if toca["tela"] or toca["dados"]:
                f["pendentes"].append("qa")
            if toca["auth"] or toca["dados"]:
                f["pendentes"].append("seguranca")
        saida["proximos"] = list(f["pendentes"])
        if not f["pendentes"]:
            st["status"] = "construida"
        return saida, "feito"
    f["voltas"][no] = f["voltas"].get(no, 0) + 1
    f["pendentes"] = []
    remover_pendentes(raiz, st["story"], task=None, nos=NOS_STORY)
    if f["voltas"][no] > st["limite_voltas"]:
        parar(st, f, no, f"fechamento: `{no}` estourou o limite de {st['limite_voltas']} voltas")
        saida["parada"] = st["parada"]
        return saida, "parado"
    st["status"] = "correcao"
    saida.update({"volta": f["voltas"][no], "limite": st["limite_voltas"],
                  "acao": "acrescente tasks de correção (`tasks`), aprove (`aprovar`) — o fechamento roda de novo"})
    return saida, "feito"


def cmd_concluir(a):
    raiz = a.raiz
    cfg = carregar_config(raiz)
    with trava(raiz):
        col, card = achar_card(raiz, a.card)
        if col != "fazendo":
            raise Erro(f"card está em `{col}` — só card em `fazendo` é concluído (pegue antes)")
        if a.no not in NOS:
            raise Erro(f"nó desconhecido: {a.no}")
        if card["no"] != "*" and card["no"] != a.no:
            raise Erro(f"este card é do nó `{card['no']}`, não `{a.no}`")
        if a.no == "mutacao-completa":
            if a.resultado != "pass":
                raise Erro("mutação completa é relatório, não gate: conclua com pass e a evidência")
            mover_card(raiz, card, "fazendo", "feito", resultado="relatorio",
                       evidencia=a.evidencia or "", concluido=agora())
            print(json.dumps({"no": a.no, "resultado": "relatorio"}, ensure_ascii=False))
            return
        story_arq = os.path.join(raiz, card["story_arquivo"])
        texto, st = carregar_story(story_arq)
        if a.no in NOS_TASK:
            if not card["task"]:
                raise Erro(f"nó `{a.no}` é de task, mas o card é de fechamento")
            saida, destino = concluir_task(raiz, cfg, st, card, a)
        else:
            if card["task"]:
                raise Erro(f"nó `{a.no}` é de fechamento, mas o card é de task")
            saida, destino = concluir_fechamento(raiz, st, card, a)
        if destino != "fazendo":
            mover_card(raiz, card, "fazendo", destino, resultado=a.resultado,
                       evidencia=a.evidencia or "", concluido=agora())
        criados = avancar_story(raiz, cfg, st, card["story_arquivo"])
        salvar_story(story_arq, texto, st)
    saida.update({"story_status": st["status"], "cards": [c["id"] for c in criados]})
    print(json.dumps(saida, ensure_ascii=False, indent=2))


def cmd_devolver(a):
    raiz = a.raiz
    with trava(raiz):
        col, card = achar_card(raiz, a.card)
        if col != "fazendo":
            raise Erro(f"card está em `{col}`, não em `fazendo`")
        destino = devolver_card(raiz, card, a.motivo)
    print(json.dumps({"card": card["id"], "coluna": destino, "devolucoes": card["devolucoes"]},
                     ensure_ascii=False))


def cmd_travar(a):
    raiz = a.raiz
    with trava(raiz):
        texto, st = carregar_story(a.story)
        t = st["tasks"].get(a.task)
        if t is None:
            raise Erro(f"task inexistente: {a.task}")
        if "red" not in t["pendentes"]:
            raise Erro("testes só são travados pelo nó red (red não está pendente nesta task)")
        for arq in a.arquivos:
            p = os.path.join(raiz, arq)
            if not os.path.isfile(p):
                raise Erro(f"arquivo de teste não existe: {arq}")
            t["testes_travados"][rel(raiz, p)] = sha(p)
        salvar_story(a.story, texto, st)
    print(json.dumps({"task": a.task, "travados": sorted(t["testes_travados"])}, ensure_ascii=False))


def cmd_verificar(a):
    _, st = carregar_story(a.story)
    t = st["tasks"].get(a.task)
    if t is None:
        raise Erro(f"task inexistente: {a.task}")
    mudou = verificar_travas(a.raiz, t)
    print(json.dumps({"task": a.task, "travados": len(t["testes_travados"]), "alterados": mudou},
                     ensure_ascii=False))
    return 1 if mudou else 0


def cmd_retomar(a):
    """Depois de uma parada (limite de voltas ou card devolvido 3 vezes): decisão humana reabre o nó."""
    raiz = a.raiz
    cfg = carregar_config(raiz)
    with trava(raiz):
        texto, st = carregar_story(a.story)
        if st["status"] != "parada":
            raise Erro("a story não está parada")
        no = st["parada"]["no"]
        if st["parada"].get("tipo") == "devolucao":       # ninguém executou: reabre o que estava pendente
            if no in NOS_STORY:
                st["fechamento"].pop("status", None)
                st["status"] = "fechamento"
            else:
                tid = next(k for k, t in st["tasks"].items() if t["status"] == "parada")
                st["tasks"][tid]["status"] = "em_execucao"
                st["status"] = "em_execucao"
        elif no in NOS_STORY:
            f = st["fechamento"]
            f["voltas"][no] = 0
            f.pop("status", None)
            f["rodada"] += 1
            f["pendentes"], f["nos"] = ["revisao"], {}
            st["status"] = "fechamento"
        else:
            tid = next(k for k, t in st["tasks"].items() if t["status"] == "parada")
            t = st["tasks"][tid]
            t["voltas"][no] = 0
            t["status"], t["pendentes"] = "em_execucao", [no]
            st["status"] = "em_execucao"
        st["aprovacoes"].append({"por": a.por, "quando": agora(), "de": "parada", "motivo": a.motivo})
        st["parada"] = None
        for c in listar_cards(raiz, "parado"):
            if c["story"] == st["story"]:
                mover_card(raiz, c, "parado", "feito", resultado="parada-resolvida")
        criados = avancar_story(raiz, cfg, st, rel(raiz, a.story))
        salvar_story(a.story, texto, st)
    print(json.dumps({"status": st["status"], "cards": [c["id"] for c in criados]}, ensure_ascii=False))


def cmd_pronta(a):
    with trava(a.raiz):
        texto, st = carregar_story(a.story)
        if st["status"] != "construida":
            raise Erro(f"só story `construida` vira `pronta` (status: {st['status']})")
        st["status"] = "pronta"
        st["aprovacoes"].append({"por": a.por, "quando": agora(), "de": "construida"})
        salvar_story(a.story, texto, st)
    print(json.dumps({"status": "pronta"}))


def cmd_fechar_sprint(a):
    raiz = a.raiz
    cfg = carregar_config(raiz)
    d = os.path.join(raiz, ".spec", "sprints", a.sprint)
    if not os.path.isdir(d):
        raise Erro(f"sprint não encontrada: {d}")
    stories = sorted(x for x in os.listdir(d) if re.match(r"story-\d+-.*\.md$", x))
    if not stories:
        raise Erro("sprint sem stories")
    abertas = []
    for s in stories:
        _, st = carregar_story(os.path.join(d, s))
        if st["status"] not in ("construida", "pronta"):
            abertas.append(f"{s} ({st['status']})")
    if abertas:
        raise Erro(f"stories ainda abertas: {abertas}")
    with trava(raiz):
        seq = proxima_seq(raiz)
        card = {"id": f"{seq:05d}-{a.sprint}-sprint-mutacao-completa", "sprint": a.sprint,
                "story": None, "story_arquivo": None, "task": None, "no": "mutacao-completa",
                "papel": "verificador", "skill": NOS["mutacao-completa"]["skill"],
                "modelos": modelos_do_papel(cfg, "verificador"), "rodada": 0,
                "nao_fornecedor": [], "criado": agora(), "executor": None, "devolucoes": 0,
                "relatorio": f".spec/sprints/{a.sprint}/relatorio-mutacao.md"}
        gravar_card(raiz, "a-fazer", card)
    print(json.dumps({"card": card["id"], "relatorio": card["relatorio"]}, ensure_ascii=False))


def cmd_quadro(a):
    for col in COLUNAS:
        cards = [c for c in listar_cards(a.raiz, col) if not a.story or c["story"] == a.story]
        if col == "feito" and not a.tudo:
            print(f"{col}: {len(cards)} card(s)")
            continue
        print(f"{col}:")
        for c in cards:
            quem = f" ← {c['executor']} ({c.get('modelo')})" if c.get("executor") else ""
            print(f"  {c['id']}  [{c['papel']}]{quem}")


def cmd_estado(a):
    _, st = carregar_story(a.story)
    if a.json:
        print(json.dumps(st, ensure_ascii=False, indent=2))
        return
    modo = st["modo"]["valor"] if st["modo"] else "—"
    print(f"{st['story']}  status={st['status']}  modo={modo}  limite_voltas={st['limite_voltas']}")
    for tid in sorted(st["tasks"]):
        t = st["tasks"][tid]
        nos = " ".join(f"{n}={(t['nos'].get(n) or {}).get('resultado') or '·'}" for n in NOS_TASK)
        print(f"  {tid} {t['status']:<12} {nos}  voltas={t['voltas'] or '{}'}  commit={t['commit'] or '—'}")
    f = st["fechamento"]
    print("  fechamento: " + " ".join(f"{n}={(f['nos'].get(n) or {}).get('resultado') or '·'}"
                                      for n in NOS_STORY))
    if st["parada"]:
        print(f"  PARADA: {st['parada']['motivo']}")


def cmd_trabalhar(a):
    """Laço de um executor: pega card, chama a CLI sem interação, confere se concluiu."""
    raiz = a.raiz
    cfg = carregar_config(raiz)
    exe = cfg["executores"].get(a.executor)
    if not exe:
        raise Erro(f"executor desconhecido: {a.executor}")
    conferir_fornecedores(cfg, a.executor)
    feitos = 0
    while True:
        with trava(raiz):
            card = pegar(raiz, cfg, a.executor, a.papel, a.story)
        if card is None:
            if a.esperar and feitos < a.max:
                time.sleep(a.esperar)
                continue
            break
        prompt = (f"Você é o executor `{a.executor}` da esteira TDD (papel: {card['papel']}). "
                  f"Card {card['id']}. {card['instrucao']}")
        cmd = [x.replace("{prompt}", prompt).replace("{modelo}", str(card["modelo"])) for x in exe["comando"]]
        print(f"[trabalhar] {card['id']} → {cmd[0]} ({card['modelo']})", file=sys.stderr)
        # stdin fechado: CLI que lê a entrada padrão (ex.: `codex exec`) não fica esperando o terminal
        rc = subprocess.run(cmd, cwd=raiz, stdin=subprocess.DEVNULL).returncode
        col, _ = achar_card(raiz, card["id"])
        if col == "fazendo":
            with trava(raiz):
                _, c = achar_card(raiz, card["id"])
                destino = devolver_card(raiz, c, f"executor saiu (rc={rc}) sem concluir")
            print(f"[trabalhar] {card['id']} não foi concluído → {destino}", file=sys.stderr)
        feitos += 1
        if a.uma or feitos >= a.max:
            break
    print(json.dumps({"executor": a.executor, "cards_processados": feitos}))


# -------------------------------------------------------------------- main
def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--raiz", default=os.getcwd(), help="raiz do projeto (padrão: diretório atual)")
    s = p.add_subparsers(dest="cmd", required=True)

    s.add_parser("init", help="cria .spec/kanban, .spec/tdd/config.json e instala as ferramentas").set_defaults(f=cmd_init)

    x = s.add_parser("nova-story", help="cria o arquivo da story (status refinamento)")
    x.add_argument("--sprint", required=True); x.add_argument("--slug", required=True)
    x.add_argument("--titulo", required=True); x.set_defaults(f=cmd_nova_story)

    x = s.add_parser("tasks", help="grava/reajusta a lista de tasks no estado")
    x.add_argument("story"); x.add_argument("--de", required=True, help="JSON ou - (stdin)")
    x.set_defaults(f=cmd_tasks)

    x = s.add_parser("aprovar", help="aprova story + lista (ou o reajuste das afetadas)")
    x.add_argument("story"); x.add_argument("--por", required=True); x.set_defaults(f=cmd_aprovar)

    x = s.add_parser("modo", help="grava grafo|loop e o motivo (antes de publicar)")
    x.add_argument("story"); x.add_argument("valor", choices=("grafo", "loop"))
    x.add_argument("--motivo", required=True); x.add_argument("--criterio", action="append")
    x.add_argument("--por", default="esteira-tdd"); x.set_defaults(f=cmd_modo)

    x = s.add_parser("publicar", help="publica as tasks prontas no kanban (e reconstrói cards)")
    x.add_argument("story"); x.set_defaults(f=cmd_publicar)

    x = s.add_parser("pegar", help="pega (atômico) o próximo card elegível")
    x.add_argument("--executor", required=True); x.add_argument("--papel")
    x.add_argument("--story"); x.add_argument("--no"); x.set_defaults(f=cmd_pegar)

    x = s.add_parser("concluir", help="registra o resultado de um nó e avança o fluxo")
    x.add_argument("card"); x.add_argument("--no", required=True)
    x.add_argument("--resultado", required=True, choices=("pass", "fail", "replanejar"))
    x.add_argument("--dono"); x.add_argument("--evidencia"); x.add_argument("--commit")
    x.add_argument("--motivo"); x.set_defaults(f=cmd_concluir)

    x = s.add_parser("devolver", help="devolve um card pego sem contar volta")
    x.add_argument("card"); x.add_argument("--motivo", required=True); x.set_defaults(f=cmd_devolver)

    x = s.add_parser("travar-testes", help="red: trava os arquivos de teste da task (sha256)")
    x.add_argument("story"); x.add_argument("task"); x.add_argument("arquivos", nargs="+")
    x.set_defaults(f=cmd_travar)

    x = s.add_parser("verificar-testes", help="confere se os testes travados continuam intactos")
    x.add_argument("story"); x.add_argument("task"); x.set_defaults(f=cmd_verificar)

    x = s.add_parser("retomar", help="decisão humana depois de estourar o limite de voltas")
    x.add_argument("story"); x.add_argument("--por", required=True)
    x.add_argument("--motivo", required=True); x.set_defaults(f=cmd_retomar)

    x = s.add_parser("pronta", help="humano marca a story construída como pronta")
    x.add_argument("story"); x.add_argument("--por", required=True); x.set_defaults(f=cmd_pronta)

    x = s.add_parser("fechar-sprint", help="publica o card da mutação completa (relatório)")
    x.add_argument("sprint"); x.set_defaults(f=cmd_fechar_sprint)

    x = s.add_parser("quadro", help="mostra as colunas")
    x.add_argument("--story"); x.add_argument("--tudo", action="store_true"); x.set_defaults(f=cmd_quadro)

    x = s.add_parser("estado", help="resumo do estado de uma story")
    x.add_argument("story"); x.add_argument("--json", action="store_true"); x.set_defaults(f=cmd_estado)

    x = s.add_parser("trabalhar", help="laço de executor: pega card e chama a CLI sem interação")
    x.add_argument("--executor", required=True); x.add_argument("--papel"); x.add_argument("--story")
    x.add_argument("--uma", action="store_true", help="processa um card e sai")
    x.add_argument("--max", type=int, default=50); x.add_argument("--esperar", type=int, default=0,
                                                                  help="segundos entre tentativas quando a fila esvazia")
    x.set_defaults(f=cmd_trabalhar)

    a = p.parse_args(argv)
    a.raiz = os.path.abspath(a.raiz)
    for campo in ("story",):
        v = getattr(a, campo, None)
        if v and a.cmd not in ("pegar", "quadro", "trabalhar") and not os.path.isabs(v):
            setattr(a, campo, os.path.join(a.raiz, v))
    try:
        return a.f(a) or 0
    except Erro as e:
        print(f"erro: {e}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
