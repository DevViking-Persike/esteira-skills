#!/usr/bin/env bash
# tdd-selftest.sh — exercita kanban.py e os medidores num repositório git descartável.
#
# Não chama nenhuma CLI de agente: faz o papel dos executores chamando
# `pegar`/`concluir` direto. Uso: bash contract/tdd-selftest.sh  (exit 0 = verde)
set -uo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export TDD_SCRIPTS="$(dirname "$SCRIPT_DIR")/skills/esteira-tdd/scripts"
export PYTHONDONTWRITEBYTECODE=1

python3 - <<'PYEOF'
import json, os, re, shutil, subprocess, sys, tempfile

SCRIPTS = os.environ["TDD_SCRIPTS"]
ok = 0

def sh(cwd, *cmd, entrada=None):
    return subprocess.run(list(cmd), cwd=cwd, capture_output=True, text=True, input=entrada)

def k(raiz, *args, entrada=None, rc=0):
    """Roda o kanban instalado no projeto e confere o código de saída."""
    r = sh(raiz, sys.executable, ".opennjord/tools/tdd/kanban.py", *args, entrada=entrada)
    if r.returncode != rc:
        raise AssertionError(f"kanban {' '.join(args)}: rc={r.returncode} (esperado {rc})\n{r.stdout}\n{r.stderr}")
    try:
        return json.loads(r.stdout)
    except ValueError:
        return r.stdout + r.stderr

def check(cond, msg):
    global ok
    if not cond:
        raise AssertionError(msg)
    ok += 1

def novo_projeto():
    raiz = tempfile.mkdtemp(prefix="tdd-selftest-")
    for c in (["git", "init", "-q"], ["git", "config", "user.email", "t@t"], ["git", "config", "user.name", "t"]):
        sh(raiz, *c)
    os.makedirs(os.path.join(raiz, "src")); os.makedirs(os.path.join(raiz, "test"))
    open(os.path.join(raiz, "src/a.js"), "w").write("function a(x) {\n  return x;\n}\n")
    sh(raiz, "git", "add", "-A"); sh(raiz, "git", "commit", "-qm", "base")
    r = sh(raiz, sys.executable, os.path.join(SCRIPTS, "kanban.py"), "init")
    assert r.returncode == 0, r.stderr
    return raiz

def secoes(story, ids):
    txt = open(story).read()
    corpo = "".join(f"### {i} — task {i}\n**Aceite**\n- [ ] Dado x quando y então z\n\n#### Documentação\n\n" for i in ids)
    txt = re.sub(r"### T01 — <título>.*?(?=## Estado)", lambda _: corpo, txt, flags=re.S)
    open(story, "w").write(txt)

def story_nova(raiz, slug, tasks, toca=None, sem_secao=False):
    rel = k(raiz, "nova-story", "--sprint", "sprint-01-teste", "--slug", slug, "--titulo", slug).strip()
    if not sem_secao:
        secoes(os.path.join(raiz, rel), [t["id"] for t in tasks])
    k(raiz, "tasks", rel, "--de", "-", entrada=json.dumps({"toca": toca or {}, "tasks": tasks}))
    return rel

def estado(raiz, rel):
    return k(raiz, "estado", rel, "--json")

def passa(raiz, executor, no, extra=(), rc=0):
    card = k(raiz, "pegar", "--executor", executor, "--no", no)
    return card, k(raiz, "concluir", card["id"], "--no", no, "--resultado", "pass", "--evidencia", "ok", *extra, rc=rc)

def teste(raiz, nome, conteudo="t"):
    open(os.path.join(raiz, "test", nome), "w").write(conteudo)
    return f"test/{nome}"

# =========================================================== A. modo grafo
raiz = novo_projeto()
T = [{"id": "T01", "titulo": "um", "depende_de": []}, {"id": "T02", "titulo": "dois", "depende_de": ["T01"]}]
rel = story_nova(raiz, "sem-secao", T, sem_secao=True)
check("falta a seção" in k(raiz, "aprovar", rel, "--por", "dono", rc=3), "task sem seção na story tem de ser recusada")
vazia = k(raiz, "nova-story", "--sprint", "sprint-01-teste", "--slug", "vazia", "--titulo", "v").strip()
check("vira duas" in k(raiz, "aprovar", vazia, "--por", "dono", rc=3), "story sem lista tem de ser recusada")
shutil.rmtree(raiz)

raiz = novo_projeto()
rel = story_nova(raiz, "login", T, toca={"auth": True})
check(k(raiz, "aprovar", rel, "--por", "dono")["status"] == "aprovada", "aprovação")
check("escolha o modo" in k(raiz, "publicar", rel, rc=3), "publicar sem modo tem de falhar")
k(raiz, "modo", rel, "loop", "--motivo", "teste")
check(k(raiz, "modo", rel, "grafo", "--motivo", "G2: toca auth", "--criterio", "G2")["trocado_de"] == "loop",
      "trocar o modo antes de publicar")
pub = k(raiz, "publicar", rel)
check(len(pub["cards"]) == 1 and pub["cards"][0].endswith("T01-red"), f"só o red da T01 é publicado: {pub}")
check("antes de publicar" in k(raiz, "modo", rel, "loop", "--motivo", "x", rc=3), "modo travado depois de publicar")

# red: não passa sem travar testes
card = k(raiz, "pegar", "--executor", "claude")
check(card["no"] == "red" and card["modelo"] == "sonnet" and card["skill"] == "tdd-red", f"card red: {card}")
check("travados" in k(raiz, "concluir", card["id"], "--no", "red", "--resultado", "pass", rc=3), "red exige trava")
t1 = teste(raiz, "a.test.js")
k(raiz, "travar-testes", rel, "T01", t1)
r = k(raiz, "concluir", card["id"], "--no", "red", "--resultado", "pass", "--evidencia", "2 falhando por assertiva")
check(r["proximos"] == ["green"], f"red → green: {r}")

# green: teste alterado é recusado
card = k(raiz, "pegar", "--executor", "codex")
check(card["no"] == "green" and card["modelo"] == "gpt-6.2-astra", f"card green do codex: {card}")
teste(raiz, "a.test.js", "expectativa mexida")
check("alterados" in k(raiz, "concluir", card["id"], "--no", "green", "--resultado", "pass", rc=3),
      "green com teste alterado tem de ser recusado")
teste(raiz, "a.test.js")
check(k(raiz, "concluir", card["id"], "--no", "green", "--resultado", "pass")["proximos"] == ["refactor"], "green → refactor")
_, r = passa(raiz, "codex", "refactor")
check(sorted(r["proximos"]) == ["complexidade", "mutacao"], f"refactor → complexidade ∥ mutacao: {r}")
check(len(r["cards"]) == 2, "dois cards em paralelo")

# complexidade falha → volta ao refactor; a mutação da rodada antiga é descartada
cc = k(raiz, "pegar", "--executor", "claude", "--no", "complexidade")
mu = k(raiz, "pegar", "--executor", "dsh", "--no", "mutacao")
check(cc["modelo"] == "haiku" and mu["modelo"] == "perfil", "modelos do verificador")
r = k(raiz, "concluir", cc["id"], "--no", "complexidade", "--resultado", "fail", "--evidencia", "f cc=14")
check(r["dono"] == "refactor" and r["volta"] == 1 and r["proximos"] == ["refactor"], f"complexidade → refactor: {r}")
r = k(raiz, "concluir", mu["id"], "--no", "mutacao", "--resultado", "pass")
check("descartado" in r, f"mutação de rodada antiga tem de ser descartada: {r}")
passa(raiz, "codex", "refactor")
passa(raiz, "claude", "complexidade")
check(estado(raiz, rel)["tasks"]["T01"]["pendentes"] == ["mutacao"], "entrega só depois das duas checagens")

# mutação falha → red em reforço → direto para as checagens
mu = k(raiz, "pegar", "--executor", "claude", "--no", "mutacao")
r = k(raiz, "concluir", mu["id"], "--no", "mutacao", "--resultado", "fail", "--dono", "red", "--evidencia", "a.js:2 vivo")
check(r["reforco"] is True and r["proximos"] == ["red"], f"mutação → red reforço: {r}")
card = k(raiz, "pegar", "--executor", "claude", "--no", "red")
check(card["reforco"] is True, "card de reforço")
t1b = teste(raiz, "a2.test.js")
k(raiz, "travar-testes", rel, "T01", t1b)
r = k(raiz, "concluir", card["id"], "--no", "red", "--resultado", "pass")
check(sorted(r["proximos"]) == ["complexidade", "mutacao"], f"reforço pula green/refactor: {r}")
passa(raiz, "claude", "complexidade")
_, r = passa(raiz, "claude", "mutacao")
check(r["proximos"] == ["entrega"], f"duas checagens verdes → entrega: {r}")
card = k(raiz, "pegar", "--executor", "codex", "--no", "entrega")
check("--commit" in k(raiz, "concluir", card["id"], "--no", "entrega", "--resultado", "pass", rc=3), "entrega exige commit")
r = k(raiz, "concluir", card["id"], "--no", "entrega", "--resultado", "pass", "--commit", "abc123")
check(r["cards"] and r["cards"][0].endswith("T02-red"), f"T02 entra sozinha depois da T01: {r}")
st = estado(raiz, rel)
check(st["tasks"]["T01"]["status"] == "entregue" and st["tasks"]["T01"]["commit"] == "abc123", "T01 entregue")

# reconstrução: card apagado volta com `publicar`
for f in os.listdir(os.path.join(raiz, ".spec/kanban/a-fazer")):
    os.remove(os.path.join(raiz, ".spec/kanban/a-fazer", f))
check(k(raiz, "publicar", rel)["cards"][0].endswith("T02-red"), "kanban é reconstruído do estado")

# limite de voltas: 3 voltas ok, a 4ª para
for i in range(1, 5):
    card = k(raiz, "pegar", "--executor", "claude", "--no", "red")
    r = k(raiz, "concluir", card["id"], "--no", "red", "--resultado", "fail", "--evidencia", f"tentativa {i}")
    if i < 4:
        check(r["volta"] == i and "parada" not in r, f"volta {i} dentro do limite")
check("parada" in r and r["story_status"] == "parada", f"4ª volta estoura o limite: {r}")
check(k(raiz, "pegar", "--executor", "claude", rc=4)["card"] is None, "story parada não tem card")
check(len(os.listdir(os.path.join(raiz, ".spec/kanban/parado"))) == 1, "card em parado")
r = k(raiz, "retomar", rel, "--por", "dono", "--motivo", "aceite esclarecido")
check(r["status"] == "em_execucao" and len(r["cards"]) == 1, f"retomar reabre o nó: {r}")
card = k(raiz, "pegar", "--executor", "codex", "--no", "red")
k(raiz, "travar-testes", rel, "T02", teste(raiz, "b.test.js"))
k(raiz, "concluir", card["id"], "--no", "red", "--resultado", "pass")
for no in ("green", "refactor", "complexidade", "mutacao"):
    passa(raiz, "codex", no)
_, r = passa(raiz, "codex", "entrega", extra=("--commit", "def456"))
check(r["story_status"] == "fechamento" and r["cards"][0].endswith("story-revisao"), f"fechamento abre revisão: {r}")

# revisão cruzada: o fornecedor que mais fez green (openai) não pega o card
check(k(raiz, "pegar", "--executor", "codex", rc=4)["card"] is None, "codex não revisa o próprio trabalho")
check(k(raiz, "pegar", "--executor", "dsh", rc=4)["card"] is None, "dsh não tem papel de revisor")
rev = k(raiz, "pegar", "--executor", "claude")
check(rev["no"] == "revisao" and rev["modelo"] == "opus", f"claude revisa: {rev}")
r = k(raiz, "concluir", rev["id"], "--no", "revisao", "--resultado", "fail", "--evidencia", "1 bloqueante")
check(r["story_status"] == "correcao", f"revisão reprovada → correção: {r}")
check("sem task nova" in k(raiz, "aprovar", rel, "--por", "revisao", rc=3), "correção exige task nova")
story = os.path.join(raiz, rel)
txt = open(story).read().replace("## Estado", "### T03 — correção\n**Aceite**\n- [ ] Dado a quando b então c\n\n## Estado")
open(story, "w").write(txt)
check("não foi afetada" in k(raiz, "tasks", rel, "--de", "-", rc=3,
      entrada=json.dumps({"tasks": [{"id": "T01", "titulo": "mexer em entregue"}]})), "task entregue não muda")
k(raiz, "tasks", rel, "--de", "-", entrada=json.dumps({"tasks": [{"id": "T03", "titulo": "correção"}]}))
check(k(raiz, "aprovar", rel, "--por", "revisao: achado 1")["cards"][0].endswith("T03-red"), "correção vira task")
card = k(raiz, "pegar", "--executor", "codex", "--no", "red")
k(raiz, "travar-testes", rel, "T03", teste(raiz, "c.test.js"))
k(raiz, "concluir", card["id"], "--no", "red", "--resultado", "pass")
for no in ("green", "refactor", "complexidade", "mutacao"):
    passa(raiz, "codex", no)
passa(raiz, "codex", "entrega", extra=("--commit", "777"))
_, r = passa(raiz, "claude", "revisao")
check(r["proximos"] == ["seguranca"], f"toca auth → só segurança, sem QA: {r}")
_, r = passa(raiz, "claude", "seguranca")
check(r["story_status"] == "construida", f"fechamento completo: {r}")
check(k(raiz, "pronta", rel, "--por", "dono")["status"] == "pronta", "dono marca pronta")

# sprint: mutação completa é relatório
fs = k(raiz, "fechar-sprint", "sprint-01-teste")
check(fs["relatorio"].endswith("relatorio-mutacao.md"), "card da sprint")
card = k(raiz, "pegar", "--executor", "claude", "--no", "mutacao-completa")
check("relatório, não gate" in k(raiz, "concluir", card["id"], "--no", "mutacao-completa", "--resultado", "fail", rc=3),
      "mutação completa não reprova")
k(raiz, "concluir", card["id"], "--no", "mutacao-completa", "--resultado", "pass", "--evidencia", "nota 71%")
shutil.rmtree(raiz)

# ============================================= B. modo loop + replanejamento
raiz = novo_projeto()
T = [{"id": "T01", "titulo": "um"}, {"id": "T02", "titulo": "dois", "depende_de": ["T01"]}, {"id": "T03", "titulo": "três"}]
rel = story_nova(raiz, "relatorio", T)
k(raiz, "aprovar", rel, "--por", "dono")
k(raiz, "modo", rel, "loop", "--motivo", "3 tasks, um executor")
pub = k(raiz, "publicar", rel)
check(pub["cards"][0].endswith("T01-loop"), f"loop: um card por task: {pub}")
card = k(raiz, "pegar", "--executor", "claude")
check(card["no"] == "*" and card["skill"] == "esteira-tdd", f"card de loop: {card}")
cid = card["id"]
check("não está pendente" in k(raiz, "concluir", cid, "--no", "green", "--resultado", "pass", rc=3), "loop respeita a ordem")
k(raiz, "travar-testes", rel, "T01", teste(raiz, "a.test.js"))
k(raiz, "concluir", cid, "--no", "red", "--resultado", "pass")
r = k(raiz, "concluir", cid, "--no", "green", "--resultado", "replanejar", "--motivo", "falta contrato X")
check(r["afetadas"] == ["T01", "T02"] and r["story_status"] == "replanejando", f"replanejar afeta T01 e dependentes: {r}")
check("não foi afetada" in k(raiz, "tasks", rel, "--de", "-", rc=3,
      entrada=json.dumps({"tasks": [{"id": "T03", "titulo": "mexer na não afetada"}]})), "reajuste só nas afetadas")
k(raiz, "tasks", rel, "--de", "-", entrada=json.dumps({"tasks": [{"id": "T01", "titulo": "um (reajustada)"}]}))
r = k(raiz, "aprovar", rel, "--por", "dono")
check(r["status"] == "em_execucao" and r["cards"][0].endswith("T01-loop"), f"reaprovado → volta ao kanban: {r}")
cid = k(raiz, "pegar", "--executor", "claude")["id"]
k(raiz, "travar-testes", rel, "T01", "test/a.test.js")
for no in ("red", "green", "refactor"):
    k(raiz, "concluir", cid, "--no", no, "--resultado", "pass")
r = k(raiz, "concluir", cid, "--no", "mutacao", "--resultado", "fail", "--dono", "refactor")
check(r["proximos"] == ["refactor"] and os.path.exists(os.path.join(raiz, ".spec/kanban/fazendo", cid + ".json")),
      f"loop: falha volta ao dono no mesmo card: {r}")
for no in ("refactor", "complexidade", "mutacao"):
    k(raiz, "concluir", cid, "--no", no, "--resultado", "pass")
r = k(raiz, "concluir", cid, "--no", "entrega", "--resultado", "pass", "--commit", "111")
check(os.path.exists(os.path.join(raiz, ".spec/kanban/feito", cid + ".json")) and r["cards"][0].endswith("T02-loop"),
      f"loop: card fecha na entrega e a próxima task entra: {r}")

# trabalhar: executor que sai sem concluir tem o card devolvido
cfg_p = os.path.join(raiz, ".spec/tdd/config.json")
cfg = json.load(open(cfg_p))
cfg["executores"]["mudo"] = {"fornecedor": "teste", "comando": [sys.executable, "-c", "pass", "{prompt}", "{modelo}"]}
cfg["papeis"]["implementador"]["mudo"] = "nenhum"
json.dump(cfg, open(cfg_p, "w"))
r = k(raiz, "trabalhar", "--executor", "mudo", "--uma")
if isinstance(r, str):
    r = json.loads(r.strip().splitlines()[-1]) if r.strip().startswith("{") else json.loads(r[r.index("{"):r.rindex("}") + 1])
check(r["cards_processados"] == 1, f"trabalhar processou um card: {r}")
af = os.listdir(os.path.join(raiz, ".spec/kanban/a-fazer"))
check(len(af) == 1 and json.load(open(os.path.join(raiz, ".spec/kanban/a-fazer", af[0])))["devolucoes"] == 1,
      "card devolvido a a-fazer com 1 devolução")
k(raiz, "trabalhar", "--executor", "mudo", "--max", "2")
est = estado(raiz, rel)
check(est["status"] == "parada" and est["parada"]["tipo"] == "devolucao", f"3ª devolução para a story: {est['parada']}")
check(len(os.listdir(os.path.join(raiz, ".spec/kanban/parado"))) == 1 and not os.listdir(os.path.join(raiz, ".spec/kanban/a-fazer")),
      "card estacionado em parado e fila vazia")
antes = estado(raiz, rel)["tasks"]
pend = {t: v["pendentes"] for t, v in antes.items() if v["status"] == "parada"}
check("nada a publicar" in k(raiz, "publicar", rel, rc=3), "publicar não contorna a parada")
r = k(raiz, "retomar", rel, "--por", "dono", "--motivo", "executor corrigido")
tid = next(iter(pend))
check(r["status"] == "em_execucao" and len(r["cards"]) == 1 and estado(raiz, rel)["tasks"][tid]["pendentes"] == pend[tid],
      f"retomar reabre o mesmo nó pendente: {r}")
shutil.rmtree(raiz)

# ======================================================== C. medidores
raiz = novo_projeto()
open(os.path.join(raiz, "src/a.js"), "w").write(
    "function a(x) {\n  if (x > 1) {\n    return x + 1;\n  }\n  return x;\n}\n")          # linhas 2-4 novas
open(os.path.join(raiz, "src/novo.js"), "w").write("function n() {\n  return 1;\n}\n")   # arquivo novo
def mut(linha, status):
    return {"id": "x", "mutatorName": "M", "replacement": "r", "status": status,
            "location": {"start": {"line": linha, "column": 1}, "end": {"line": linha, "column": 9}}}
def relatorio(mutantes_a, com_novo=True):
    files = {os.path.join(raiz, "src/a.js"): {"mutants": mutantes_a}}
    if com_novo:
        files["src/novo.js"] = {"mutants": [mut(2, "Killed")]}
    os.makedirs(os.path.join(raiz, "reports/mutation"), exist_ok=True)
    json.dump({"schemaVersion": "1", "files": files}, open(os.path.join(raiz, "reports/mutation/mutation.json"), "w"))
def nota(*args):
    r = sh(raiz, sys.executable, ".opennjord/tools/tdd/mutacao_diff.py", "--json", *args)
    return r.returncode, json.loads(r.stdout)

# 4 mutantes nas linhas alteradas de a.js (3 mortos, 1 vivo) + 1 morto no novo = 4/5 = 80%.
# O sobrevivente da linha 5 (não alterada) fica fora da conta.
relatorio([mut(2, "Killed"), mut(2, "Timeout"), mut(3, "Killed"), mut(3, "Survived"), mut(5, "Survived")])
rc, n = nota()
check(rc == 0 and n["nota"] == 80.0 and len(n["sobreviventes"]) == 1, f"80% no diff passa no piso 80: {n}")
rc, n = nota("--piso", "81")
check(rc == 1, "abaixo do piso reprova")
relatorio([mut(2, "Killed"), mut(3, "NoCoverage"), mut(3, "Survived")], com_novo=False)
rc, n = nota()
check(rc == 1 and n["nota"] == 33.33, f"sem cobertura conta como vivo: {n}")
cfg_p = os.path.join(raiz, ".spec/tdd/config.json")
cfg = json.load(open(cfg_p)); cfg["fontes"] = ["src/**/*.js"]; json.dump(cfg, open(cfg_p, "w"))
relatorio([mut(2, "Killed")], com_novo=False)
rc, n = nota()
check(rc == 1 and n["fora_do_relatorio"] == ["src/novo.js"], f"arquivo de produção fora do relatório reprova: {n}")

def medir(depois, antes=None, fmt="tsv"):
    open(os.path.join(raiz, "d.txt"), "w").write(depois)
    args = ["--formato", fmt, "--entrada", "d.txt", "--json"]
    if antes is not None:
        open(os.path.join(raiz, "a.txt"), "w").write(antes); args += ["--antes", "a.txt"]
    r = sh(raiz, sys.executable, ".opennjord/tools/tdd/complexidade_diff.py", *args)
    return r.returncode, json.loads(r.stdout)
rc, m = medir("src/a.js\ta\t1\t6\t10\nsrc/novo.js\tn\t1\t3\t1\nsrc/outro.js\tz\t1\t9\t40\n")
check(rc == 0 and m["funcoes_tocadas"] == 2 and m["maior"] == 10, f"no teto passa; função não tocada é ignorada: {m}")
rc, m = medir("src/a.js\ta\t1\t6\t11\n")
check(rc == 1 and m["reprovadas"][0]["cc"] == 11, f"acima do teto reprova: {m}")
rc, m = medir("src/a.js\ta\t1\t6\t30\n", antes="src/a.js\ta\t1\t3\t31\n")
check(rc == 0 and m["debito_legado"][0]["antes"] == 31, f"legado que não piorou passa como débito: {m}")
rc, m = medir("src/a.js\ta\t1\t6\t32\n", antes="src/a.js\ta\t1\t3\t31\n")
check(rc == 1, "legado que piorou reprova")
rc, m = medir("src/a.js\ta\t1\t6\t12\n", antes="src/a.js\ta\t1\t3\t8\n")
check(rc == 1, "função que estava dentro do teto não usa a catraca")
rc, m = medir("src/a.js\tArrow function\t1\t6\t20\n", antes="src/a.js\tArrow function\t1\t3\t25\nsrc/a.js\tArrow function\t8\t9\t2\n")
check(rc == 1, "nome ambíguo na base não usa a catraca")
eslint = json.dumps([{"filePath": os.path.join(raiz, "src/a.js"), "messages": [
    {"ruleId": "complexity", "message": "Function 'a' has a complexity of 12. Maximum allowed is 0.", "line": 1, "endLine": 6},
    {"ruleId": "semi", "message": "x", "line": 2}]}])
rc, m = medir(eslint, fmt="eslint-json")
check(rc == 1 and m["reprovadas"][0]["funcao"] == "Function 'a'", f"formato eslint-json: {m}")
lizard = "5,4,30,1,6,\"a@1-6@src/a.js\",\"src/a.js\",\"a\",\"a( x )\",1,6\n"
rc, m = medir(lizard, fmt="lizard-csv")
check(rc == 0 and m["maior"] == 4, f"formato lizard-csv: {m}")
shutil.rmtree(raiz)

# ============================== D. executor que roda modelos de vários fornecedores
raiz = novo_projeto()
cfg_p = os.path.join(raiz, ".spec/tdd/config.json")
def config(mudar):
    cfg = json.load(open(cfg_p)); mudar(cfg); json.dump(cfg, open(cfg_p, "w"))
def multi(cfg):
    cfg["executores"]["multi"] = {"fornecedor": "modelo", "comando": [sys.executable, "-c", "pass", "{prompt}", "{modelo}"]}
    for papel in cfg["papeis"]:
        cfg["papeis"][papel]["multi"] = "claude-qualquer"
config(multi)
rel = story_nova(raiz, "multi", [{"id": "T01", "titulo": "um"}])
k(raiz, "aprovar", rel, "--por", "dono")
k(raiz, "modo", rel, "grafo", "--motivo", "teste")
k(raiz, "publicar", rel)
os.makedirs(os.path.join(raiz, ".opennjord/skills/tdd-red"))
open(os.path.join(raiz, ".opennjord/skills/tdd-red/SKILL.md"), "w").write("x")
card = k(raiz, "pegar", "--executor", "multi", "--no", "red")
check(card["fornecedor"] == "anthropic", f"fornecedor sai do nome do modelo: {card}")
check(".opennjord/skills/tdd-red/SKILL.md" in card["instrucao"], f"instrução aponta o arquivo da skill: {card['instrucao']}")
k(raiz, "travar-testes", rel, "T01", teste(raiz, "m.test.js"))
k(raiz, "concluir", card["id"], "--no", "red", "--resultado", "pass")
for no in ("green", "refactor", "complexidade", "mutacao"):
    passa(raiz, "multi", no)
_, r = passa(raiz, "multi", "entrega", extra=("--commit", "aaa111"))
check(r["story_status"] == "fechamento", f"multi entrega a task: {r}")
check(estado(raiz, rel)["tasks"]["T01"]["nos"]["green"]["fornecedor"] == "anthropic", "estado guarda o fornecedor do green")
check(k(raiz, "pegar", "--executor", "claude", rc=4)["card"] is None, "claude não revisa green feito com modelo da Anthropic")
check(k(raiz, "pegar", "--executor", "multi", rc=4)["card"] is None, "multi com modelo da Anthropic também não revisa")
config(lambda c: c["papeis"]["revisor"].update(multi="auto"))
check("sem fornecedor conhecido" in k(raiz, "pegar", "--executor", "multi", rc=3), "modelo sem fornecedor conhecido é recusado")
check("sem fornecedor conhecido" in k(raiz, "trabalhar", "--executor", "multi", "--uma", rc=3), "trabalhar também recusa")
config(lambda c: c["papeis"]["revisor"].update(multi="gpt-qualquer"))
rev = k(raiz, "pegar", "--executor", "multi")
check(rev["no"] == "revisao" and rev["fornecedor"] == "openai", f"o mesmo executor revisa com modelo de outro fornecedor: {rev}")
config(lambda c: c["executores"]["multi"].pop("fornecedor"))
check("sem fornecedor conhecido" in k(raiz, "pegar", "--executor", "multi", rc=3), "executor sem fornecedor declarado é recusado")
shutil.rmtree(raiz)

# ===================================== E. copilot e cursor como vêm no config padrão
raiz = novo_projeto()
rel = story_nova(raiz, "copilot", [{"id": "T01", "titulo": "um"}])
k(raiz, "aprovar", rel, "--por", "dono")
k(raiz, "modo", rel, "grafo", "--motivo", "teste")
k(raiz, "publicar", rel)
check(k(raiz, "pegar", "--executor", "cursor", rc=4)["card"] is None, "cursor vem desligado: sem modelo, não pega card")
card = k(raiz, "pegar", "--executor", "copilot", "--no", "red")
check(card["modelo"] == "claude-sonnet-5.5" and card["fornecedor"] == "anthropic", f"copilot pega o red: {card}")
k(raiz, "travar-testes", rel, "T01", teste(raiz, "c.test.js"))
k(raiz, "concluir", card["id"], "--no", "red", "--resultado", "pass")
for no in ("green", "refactor", "complexidade", "mutacao"):
    passa(raiz, "copilot", no)
passa(raiz, "copilot", "entrega", extra=("--commit", "bbb222"))
check(k(raiz, "pegar", "--executor", "claude", rc=4)["card"] is None, "claude não revisa o que o copilot fez com modelo da Anthropic")
rev = k(raiz, "pegar", "--executor", "copilot")
check(rev["no"] == "revisao" and rev["modelo"] == "gpt-6.2-sol" and rev["fornecedor"] == "openai",
      f"copilot revisa com modelo de outro fornecedor: {rev}")
shutil.rmtree(raiz)

print(f"tdd-selftest: OK — {ok} verificações")
PYEOF
