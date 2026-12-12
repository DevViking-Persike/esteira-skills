#!/usr/bin/env bash
# tdd-lint.sh — trava a deriva entre as skills da esteira TDD e o contrato.
#
# Confere `contract/tdd-contract.yaml` contra: os SKILL.md de `esteira-tdd` e
# `tdd-*` (cabeçalho: name, model, metadata.papel), os `agents/openai.yaml`, a
# tabela de nós do `kanban.py` e o config padrão (`templates/config.json`).
#
# Uso: bash contract/tdd-lint.sh   (exit 0 = verde; 1 = violação)
set -uo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export TDD_LINT_DIR="$SCRIPT_DIR"

python3 - <<'PYEOF'
import importlib.util, json, os, re, sys

DIR  = os.environ["TDD_LINT_DIR"]
ROOT = os.path.dirname(DIR)
MAX_LINHAS_GATE = 120          # instrução de gate curta: o agente carrega só a do seu gate
fails = []

def fail(tag, msg):
    fails.append(f"[FAIL {tag}] {msg}")

def read(rel):
    try:
        with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None

# ---- contrato (parser mínimo do yaml) ------------------------------------
txt = read("contract/tdd-contract.yaml") or ""
nos, limites, secao, atual = [], {}, None, None
for ln in txt.splitlines():
    if re.match(r"^[a-z_]+:\s*$", ln):
        secao = ln.split(":")[0]; atual = None; continue
    if secao == "limites":
        m = re.match(r"^\s+([a-z_]+):\s*(\d+)", ln)
        if m: limites[m.group(1)] = int(m.group(2))
    if secao == "nos":
        m = re.match(r"^\s*-\s*id:\s*(\S+)", ln)
        if m:
            atual = {"id": m.group(1)}; nos.append(atual); continue
        m = re.match(r"^\s+([a-z_]+):\s*(.*?)\s*(?:#.*)?$", ln)
        if m and atual is not None:
            v = m.group(2)
            if v.startswith("["):
                v = [x.strip() for x in v.strip("[]").split(",") if x.strip()]
            atual[m.group(1)] = v
if not nos:
    fail("contrato", "nenhum nó lido de contract/tdd-contract.yaml")

# ---- kanban.py × contrato -------------------------------------------------
spec = importlib.util.spec_from_file_location(
    "kanban", os.path.join(ROOT, "skills/esteira-tdd/scripts/kanban.py"))
kanban = importlib.util.module_from_spec(spec); spec.loader.exec_module(kanban)
contrato = {n["id"]: n for n in nos}
for no, d in kanban.NOS.items():
    c = contrato.get(no)
    if c is None:
        fail("nos", f"kanban.py tem o nó `{no}` que o contrato não declara"); continue
    for campo, chave in (("papel", "papel"), ("skill", "skill"), ("donos", "falha_volta_para")):
        if d[campo] != c.get(chave):
            fail("nos", f"nó `{no}`: {campo} no kanban.py = {d[campo]!r}, no contrato = {c.get(chave)!r}")
for n in nos:
    if n["id"] not in kanban.NOS and n["id"] not in ("entrada", "refinamento"):
        fail("nos", f"contrato declara `{n['id']}` que o kanban.py não conhece")
print(f"nos: {len(kanban.NOS)} nós do kanban.py conferidos contra o contrato")

# ---- config padrão × contrato ----------------------------------------------
cfg = json.loads(read("skills/esteira-tdd/templates/config.json") or "{}")
entrada_txt = read("skills/esteira-tdd/SKILL.md") or ""
for k, v in limites.items():
    if cfg.get(k) != v:
        fail("limites", f"{k}: config padrão = {cfg.get(k)!r}, contrato = {v}")
papeis = cfg.get("papeis", {})
print(f"limites: {limites}")

# ---- executores do config padrão: comando, fornecedor e modelo por papel ----
executores = cfg.get("executores", {})
for nome, exe in executores.items():
    cmd = exe.get("comando") or []
    if not cmd or "{prompt}" not in " ".join(cmd):
        fail("executor", f"`{nome}`: `comando` precisa existir e levar `{{prompt}}`")
    if not exe.get("fornecedor"):
        fail("executor", f"`{nome}`: sem `fornecedor` (a revisão cruzada depende dele)")
    if nome not in entrada_txt:
        fail("entrada", f"esteira-tdd/SKILL.md não cita o executor `{nome}`")
for papel, mapa in papeis.items():
    for nome, modelo in mapa.items():
        if nome not in executores:
            fail("executor", f"papel `{papel}` cita o executor `{nome}`, que não está em `executores`")
        elif modelo and not kanban.fornecedor(cfg, nome, modelo):
            fail("executor", f"papel `{papel}`: modelo `{modelo}` de `{nome}` não casa com nenhum padrão de `fornecedores_modelo`")
    for nome in executores:
        if nome not in mapa:
            fail("executor", f"papel `{papel}` não diz o modelo de `{nome}` (use null se ele não pega esse papel)")
print(f"executores: {sorted(executores)} com comando, fornecedor e modelo por papel")

# ---- skills: cabeçalho, modelo por papel, agents/openai.yaml ---------------
entrada = read("skills/esteira-tdd/SKILL.md") or ""
vistos = set()
for n in nos:
    sk = n["skill"]
    md = read(f"skills/{sk}/SKILL.md")
    if md is None:
        fail("skill", f"skills/{sk}/SKILL.md não existe (nó `{n['id']}`)"); continue
    if read(f"skills/{sk}/agents/openai.yaml") is None:
        fail("skill", f"skills/{sk}/agents/openai.yaml não existe")
    m = re.match(r"^---\n(.*?)\n---\n", md, re.S)
    cab = m.group(1) if m else ""
    nome   = re.search(r"(?m)^name:\s*(\S+)", cab)
    modelo = re.search(r"(?m)^model:\s*(\S+)", cab)
    papel  = re.search(r"(?m)^\s+papel:\s*(\S+)", cab)
    if not nome or nome.group(1) != sk:
        fail("cabecalho", f"{sk}: `name:` ausente ou diferente da pasta")
    if not modelo:
        fail("cabecalho", f"{sk}: sem `model:` no cabeçalho")
    if not papel:
        fail("cabecalho", f"{sk}: sem `metadata.papel` no cabeçalho")
    if sk in vistos:
        continue          # skill compartilhada por mais de um nó: o cabeçalho é o do primeiro
    vistos.add(sk)
    if modelo and n.get("modelo") and modelo.group(1) != n["modelo"]:
        fail("modelo", f"{sk}: cabeçalho diz `{modelo.group(1)}`, contrato diz `{n['modelo']}`")
    if papel and papel.group(1) != n["papel"]:
        fail("papel", f"{sk}: cabeçalho diz `{papel.group(1)}`, contrato diz `{n['papel']}`")
    if n["papel"] != "orquestrador":
        padrao = papeis.get(n["papel"], {}).get("claude")
        if n.get("modelo") and padrao != n["modelo"]:
            fail("modelo", f"papel `{n['papel']}`: config padrão (claude) = {padrao!r}, contrato = {n['modelo']!r}")
    if sk != "esteira-tdd":
        if f"`{sk}`" not in entrada and f"/{sk}" not in entrada:
            fail("entrada", f"esteira-tdd/SKILL.md não cita a skill `{sk}`")
        linhas = md.count("\n") + 1
        if linhas > MAX_LINHAS_GATE:
            fail("tamanho", f"{sk}/SKILL.md tem {linhas} linhas (máx {MAX_LINHAS_GATE})")
for p in papeis:
    if p not in entrada:
        fail("entrada", f"esteira-tdd/SKILL.md não cita o papel `{p}`")
print(f"skills: {len(vistos)} skills com cabeçalho (name/model/papel) e agents/openai.yaml")

print()
if fails:
    print("tdd-lint: FALHOU\n"); print("\n".join(fails)); sys.exit(1)
print("tdd-lint: OK — skills TDD coerentes com o contrato")
PYEOF
