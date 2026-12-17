"""Guarda previsões antes do início de um cartão. Só o terminal pode ativar a gravação."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

if __package__:
    from .leitura import BLOCO, candidatos
    from .sinais import CAMPOS, ETAPAS, contexto, git, vetor
else:
    from leitura import BLOCO, candidatos
    from sinais import CAMPOS, ETAPAS, contexto, git, vetor


def instante(texto):
    t = datetime.fromisoformat(texto.replace('Z', '+00:00'))
    if t.tzinfo is None:
        raise ValueError('Fuso horário ausente.')
    return t


def carregar_modelo(caminho):
    if caminho.stat().st_size > 100_000:
        raise ValueError('Arquivo de pesos acima do limite.')
    blob = caminho.read_bytes()
    m = json.loads(blob)
    if m['versao'] != 1 or m['campos'] != list(CAMPOS):
        raise ValueError('Modelo incompatível com os sinais desta versão.')
    def validar(a, dimensoes):
        if not dimensoes:
            if type(a) not in (int, float) or not -1000 <= a <= 1000:
                raise ValueError('Peso inválido.')
        elif isinstance(a, list) and len(a) == dimensoes[0]:
            for x in a:
                validar(x, dimensoes[1:])
        else:
            raise ValueError('Dimensões incorretas.')
    formas = [(len(CAMPOS),8),(8,),(8,8),(8,),(8,1),(1,)]
    if len(m['pesos']) != len(formas):
        raise ValueError('Número de camadas inválido.')
    for a, forma in zip(m['pesos'], formas):
        validar(a, forma)
    for etapa in ETAPAS:
        erros, n = m['taxas'][etapa]
        if type(erros) != int or type(n) != int or not 0 <= erros <= n:
            raise ValueError('Contagens inválidas.')
    m['id'] = sha256(blob).hexdigest()
    return m


def prever(m, etapa, repetida, sinais):
    erros, n = m['taxas'][etapa]
    x = vetor(etapa, repetida, sinais)
    for i in (0, 2, 4):
        w, b = m['pesos'][i:i+2]
        x = [v + math.fsum(a * r[j] for a, r in zip(x, w)) for j,v in enumerate(b)]
        if i < 4:
            x = [math.tanh(z) for z in x]
    return (erros + 1)/(n + 2), 1/(1 + math.exp(-max(-700, min(700, x[0]))))


def ler_stories(raiz):
    st = {}
    for p in candidatos(raiz, '.spec/sprints/*/story-*.md'):
        bloco = BLOCO.search(p.read_text(encoding='utf8'))
        if bloco:
            d = json.loads(bloco[1])
            if d['schema'] == 1:
                chave = (d['sprint'], d['story'])
                if chave in st:
                    raise ValueError('Mais de uma story com a mesma identificação.')
                st[chave] = d
    return st


def chave(c):
    valores = [c[k] for k in ('sprint','story','task','no','rodada','id','criado')]
    return sha256(json.dumps(valores).encode()).hexdigest()


def pasta(raiz):
    d = raiz/'.acompanhamento'/'previsoes'
    if d.is_symlink() or d.parent.is_symlink():
        raise ValueError('Diretório de observação inválido.')
    return d


def armazenar(arq, dados):
    # A primeira previsão é definitiva, inclusive se houver dois observadores.
    arq.parent.parent.mkdir(mode=0o700, exist_ok=True)
    arq.parent.mkdir(mode=0o700, exist_ok=True)
    ignorar = arq.parent/'.gitignore'
    try:
        with ignorar.open('x') as f:
            f.write('*\n')
    except FileExistsError:
        pass
    with tempfile.NamedTemporaryFile('w', dir=arq.parent, delete=False) as f:
        json.dump(dados, f, allow_nan=False)
    try:
        os.link(f.name, arq)
        return True
    except FileExistsError:
        return False
    finally:
        os.unlink(f.name)


def alvo(st, c):
    return st['tasks'][c['task']] if c['task'] else st['fechamento']


def elegivel(c, st):
    if (not st or c.get('no') not in ETAPAS or c.get('pego_em') or c.get('resultado')
            or c.get('executor') or c.get('devolucoes') or st.get('parada')
            or st['status'] not in ('em_execucao','fechamento')):
        return False
    t = alvo(st, c)
    return (c['rodada'] == t['rodada'] and c['no'] in t['pendentes']
            and not any(h['no']==c['no'] and h['rodada']==c['rodada'] for h in t['historico']))


def registrar(raiz, modelo):
    """Só lê a-fazer. Não transforma execuções já iniciadas em previsões."""
    destino = pasta(raiz)
    stories = ler_stories(raiz)
    criadas = 0
    for p in candidatos(raiz, '.spec/kanban/a-fazer/*.json'):
        try:
            c = json.loads(p.read_text(encoding='utf8'))
        except FileNotFoundError:
            continue
        st = stories.get((c.get('sprint'), c.get('story')))
        if not elegivel(c, st):
            continue
        arq = destino / (chave(c) + '.json')
        if arq.exists():
            continue
        t = alvo(st, c)
        def falhas(item):
            return sum(h['resultado']=='fail' for h in item['historico'])
        anteriores = sum(falhas(i) for i in [*st['tasks'].values(), st['fechamento']])
        sha = git(raiz, 'rev-parse', '--verify', 'HEAD').decode().strip()
        sinais = contexto(raiz, sha, t if c['task'] else {}, falhas(t), anteriores)
        repetida = c['rodada'] > int(c['task'] is None)
        taxa, rede = prever(modelo, c['no'], repetida, sinais)
        # A fila pode mudar durante a leitura do Git.
        try:
            if json.loads(p.read_text(encoding='utf8')) != c:
                continue
        except FileNotFoundError:
            continue
        agora = datetime.now(timezone.utc)
        if instante(c['criado']) > agora:
            continue
        dados = dict(versao=1, modelo=modelo['id'], quando=agora.isoformat(), etapa=c['no'],
                     nova_rodada=repetida, sinais=sinais, taxa=taxa, rede=rede)
        criadas += int(armazenar(arq, dados))
    return criadas


def avaliar(registros, metodo):
    tp = fp = fn = 0
    erros = []
    for item, falha in registros:
        p = item[metodo]
        tp += int(p >= .5 and falha)
        fp += int(p >= .5 and not falha)
        fn += int(p < .5 and falha)
        erros.append((p - int(falha)) ** 2)
    return dict(detectadas=tp, falsos=fp, perdidas=fn,
                brier=round(sum(erros)/len(erros), 6) if erros else None)


def resultado(stories, c, item):
    if (not instante(c['criado']) <= instante(item['quando']) < instante(c['pego_em'])
            <= instante(c['concluido']) or item['etapa'] != c['no'] or c.get('devolucoes')):
        return None
    t = alvo(stories[(c['sprint'],c['story'])], c)
    eventos = [h for h in t['historico'] if h['no']==c['no'] and h['rodada']==c['rodada']]
    if len(eventos) != 1:
        return None
    e = eventos[0]
    if e['resultado'] not in ('pass','fail'):
        return None
    if not instante(c['pego_em']) <= instante(e['quando']) <= instante(c['concluido']):
        return None
    if c['resultado'] != e['resultado'] and (c['resultado'],e['resultado']) != ('parada-resolvida','fail'):
        return None
    return e['resultado']=='fail'


def resumo(raiz):
    """Compara os mesmos eventos, sem reunir versões diferentes de pesos."""
    previsoes = {}
    invalidas = 0
    destino = pasta(raiz)
    if destino.is_dir():
        for p in candidatos(raiz, '.acompanhamento/previsoes/*.json'):
            try:
                d = json.loads(p.read_text(encoding='utf8'))
                if (p.is_symlink() or d['versao']!=1 or not re.fullmatch('[a-f0-9]{64}', d['modelo'])
                        or not all(type(d[k]) in (float,int) and 0 <= d[k] <= 1 for k in ('rede','taxa'))):
                    raise ValueError('Registro incompatível.')
                previsoes[p.stem] = d
            except (ValueError, KeyError, TypeError, OSError):
                invalidas += 1
    por_modelo = defaultdict(list)
    if previsoes:
        stories = ler_stories(raiz)
        for arq in candidatos(raiz, '.spec/kanban/feito/*.json'):
            try:
                c = json.loads(arq.read_text(encoding='utf8'))
                d = previsoes.pop(chave(c), None)
                if d is None:
                    continue
                y = resultado(stories,c,d)
                if y is None:
                    invalidas += 1
                else:
                    por_modelo[d['modelo']].append((d,y))
            except (ValueError, KeyError, TypeError, OSError, AttributeError):
                invalidas += 1
    return dict(sem_desfecho=len(previsoes), excluidas=invalidas, modelos=[
        dict(id=k, comparadas=len(v), taxa=avaliar(v, 'taxa'), rede=avaliar(v, 'rede'))
        for k,v in sorted(por_modelo.items())])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--raiz', type=Path, default=Path.cwd())
    cli.add_argument('--registrar', action='store_true', help='Capturar cartões ainda não iniciados.')
    cli.add_argument('--modelo', type=Path)
    cli.add_argument('--observar', type=int, help='Repetir a cada 2 a 300 segundos em primeiro plano.')
    args = cli.parse_args()
    raiz = args.raiz.resolve()
    if not raiz.is_dir() or args.registrar != bool(args.modelo):
        cli.error('Use uma raiz válida. A gravação exige --registrar e --modelo juntos.')
    if args.observar is not None and not 2 <= args.observar <= 300:
        cli.error('Use um intervalo de 2 a 300 segundos.')
    try:
        m = carregar_modelo(args.modelo) if args.registrar else None
        anterior = None
        while True:
            n = registrar(raiz, m) if m else 0
            atual = resumo(raiz)
            if n or atual != anterior:
                print(json.dumps(dict(novas=n, **atual), ensure_ascii=False), flush=True)
            if args.observar is None:
                return
            anterior = atual
            time.sleep(args.observar)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as erro:
        cli.error(str(erro))
    except KeyboardInterrupt:
        return


if __name__ == '__main__':
    main()
