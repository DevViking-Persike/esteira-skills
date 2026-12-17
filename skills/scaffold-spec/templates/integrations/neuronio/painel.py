"""Apresentação somente de leitura. Os campos vêm das fontes locais do projeto."""
from html import escape
from urllib.parse import quote
from pathlib import PurePosixPath


def esc(v):
    return escape(str(v if v is not None else '—'))


def link(f):
    if not f:return ''
    p=PurePosixPath(str(f))
    if p.is_absolute() or '..' in p.parts or not p.parts:return esc(f)
    return '<a href="../'+quote(str(p),safe='/')+'">'+esc(f)+'</a>'


def card(t):
    itens=[]
    if t.get('estado') in ('Construída · aguarda confirmação','Aguarda publicação'):
        itens.append('<p class="espera">'+esc(t['estado'])+'</p>')
    bloco=t.get('bloqueio')
    if bloco:itens.append('<p class="stop">'+esc(bloco)+'</p>')
    if t.get('pendentes'):itens.append('<p><b>Pendente</b> · '+esc(' / '.join(t['pendentes']))+'</p>')
    if t.get('executores'):itens.append('<p><b>Em execução</b> · '+esc(' / '.join(t['executores']))+'</p>')
    if t.get('commit'):itens.append('<p>Commit · '+esc(t['commit'])+'</p>')
    if t.get('evidencia'):itens.append('<p>'+link(t['evidencia'])+'</p>')
    for etapa,n in t.get('recorrencias',{}).items():
        itens.append(f'<p class="recorrencia">Histórico · {esc(etapa)} falhou {esc(n)} vezes</p>')
    hist=t.get('historico',[])
    if hist:
        itens.append('<details><summary>Histórico e evidências ('+str(len(hist))+')</summary>')
        for reg in reversed(hist):
            itens.append('<p><b>'+esc(reg.get('no'))+' · '+esc(reg.get('resultado'))+'</b><br>'+
                         esc(' · '.join(str(reg.get(k)) for k in ('executor','quando','dono','motivo','evidencia') if reg.get(k)))+'</p>')
        itens.append('</details>')
    return ('<article><small>'+esc(t['id'])+'</small><h3>'+esc(t['titulo'])+'</h3>'+
            '<p>'+esc(t.get('registro'))+'</p>'+''.join(itens)+'<div class="source">'+link(t.get('origem'))+'</div></article>')


def observacao(d):
    if not d:
        return ''
    linhas = []
    for modelo in d['modelos']:
        for metodo, titulo in [('taxa', 'Taxa por etapa'), ('rede', 'Rede de 17 neurônios')]:
            m = modelo[metodo]
            valores = [titulo + ' · ' + modelo['id'][:8], modelo['comparadas'],
                       m['detectadas'], m['perdidas'], m['falsos'], m['brier']]
            linhas.append('<tr>' + ''.join('<td>'+esc(v)+'</td>' for v in valores) + '</tr>')
    tabela = ''
    if linhas:
        tabela = ('<div style="overflow-x:auto"><table><thead><tr><th>Método e versão</th>'
                  '<th>Execuções</th><th>Detectadas</th><th>Perdidas</th><th>Falsos alertas</th>'
                  '<th>Erro de Brier ↓</th></tr></thead><tbody>' + ''.join(linhas) + '</tbody></table></div>')
    return ('<section><h2>Previsões em observação</h2><p>Sem desfecho ' + esc(d['sem_desfecho'])
            + ' · Excluídas ' + esc(d['excluidas']) + '</p>' + tabela +
            '<p>Somente previsões anteriores ao início, com limite de 50%. '
            'O resultado não altera a aprovação da tarefa.</p></section>')


def gerar(d,intervalo=None):
    cursor=d['cursor']
    recarregar=f'<meta http-equiv="refresh" content="{int(intervalo)}">' if intervalo else ''
    topo=''.join('<div><small>'+titulo+'</small><strong>'+esc(cursor.get(c) or '—')+'</strong></div>'
        for c,titulo in [('sprint_ativa','Sprint'),('etapa','Etapa'),('tentativa','Tentativa'),
                         ('veredito','Último veredito'),('awaiting','Em espera'),('atualizado','Último registro')])
    processo='<section class="cursor">'+topo+'</section>' if cursor else ''
    alertas=''.join('<p class="stop">'+esc(a)+'</p>' for a in d['avisos'])
    board=''
    for grupo,estados in [('Aguardando',('Na fila','Construída · aguarda confirmação','Aguarda publicação')),('Em andamento',('Em andamento',)),('Precisa de atenção',('Bloqueado','Conferir')),('Concluído',('Concluído',))]:
        tasks=[item for item in d['tarefas'] if item.get('estado') in estados]
        board+='<section'+(' class="emptycol"' if not tasks else '')+'><h2>'+grupo+' <b>'+str(len(tasks))+'</b></h2>'+(''.join(card(t) for t in tasks) or '<p class="empty">Sem tarefas</p>')+'</section>'
    pedidos=''.join(roteiro(x) for x in d.get('pedidos',[]))
    if pedidos:
        pedidos='<h2>Pedido inicial e evidências por etapa</h2><p>Abra cada etapa para conferir os critérios. A cobertura conta itens com referência entre os aplicáveis. O veredito oficial continua na esteira.</p>'+pedidos
    contagem = ''
    if d['tarefas']:
        grupos = [
            ('Na fila', ('Na fila',)),
            ('Em andamento', ('Em andamento',)),
            ('Atenção', ('Bloqueado', 'Conferir')),
            ('Concluído', ('Concluído',)),
            ('Aguarda confirmação', ('Construída · aguarda confirmação',)),
            ('Aguarda publicação', ('Aguarda publicação',)),
        ]
        for i, (rotulo, estados) in enumerate(grupos):
            total = sum(t['estado'] in estados for t in d['tarefas'])
            if i < 4 or total:
                contagem += f'<span>{rotulo} <b>{total}</b></span>'
    fontes=''.join('<li>'+link(s['fonte'])+' · '+esc(s['estado'])+'</li>' for s in d['fontes'])
    if fontes:fontes='<h2>Fontes da esteira</h2><ul>'+fontes+'</ul>'
    simulacao="""<details class="sim"><summary>Como o neurônio identifica uma pendência sem cartão?</summary>
<p>Simule os sinais do kanban sem modificar tarefas. A regra manual procura uma etapa em execução com pendência, sem cartão ativo e sem uma parada que explique a espera.</p>
<div id="sinais"><label><input type="checkbox" checked> Em execução</label><label><input type="checkbox" checked> Etapa pendente</label><label><input type="checkbox"> Cartão ativo</label><label><input type="checkbox"> Parada registrada</label></div>
<p id="conta"></p><strong id="alerta" role="status"></strong>
<script>
const caixas=Array.from(document.querySelectorAll('#sinais input'));
function simular(){
 const [a,b,c,d]=caixas.map(e=>Number(e.checked));
 const z=a+b-c-d-1,y=Math.max(0,z);
 document.getElementById('conta').textContent='ReLU('+a+' + '+b+' − '+c+' − '+d+' − 1) = '+y;
 document.getElementById('alerta').textContent=y?'1 · Conferir a fila antes de prosseguir.':'0 · Esta regra não encontrou uma pendência sem cartão.';
}
for(const caixa of caixas)caixa.addEventListener('change',simular);
simular();
</script></details>"""
    return """<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">"""+recarregar+"""<title>Andamento da esteira</title>
<style>
.sim{margin:18px 0;padding:15px 18px;border-radius:12px;background:#e3f0ec;font-size:14px}.sim summary{font-weight:650}.sim label{display:inline-flex;gap:4px;padding:9px 12px 9px 0;align-items:center}.sim input{accent-color:#087667}.sim #conta{font:15px ui-monospace,monospace;margin:12px 0}
table{width:100%;border-collapse:collapse;font-size:13px}td,th{padding:10px 7px;border-bottom:1px solid #e2ebea;text-align:right;white-space:nowrap}td:first-child,th:first-child{min-width:220px;white-space:normal;text-align:left}td details{margin:0;font-size:14px}td li{font-size:13px;white-space:normal;max-width:55ch}
*{box-sizing:border-box}body{font:14px/1.5 system-ui;background:#f1f5f4;color:#17323a;max-width:1440px;margin:30px auto;padding:0 3%}
h1{font-size:clamp(25px,4vw,39px);letter-spacing:-.045em;margin:6px 0}h2{font-size:16px;display:flex;justify-content:space-between;align-items:center;margin:22px 0 12px;gap:5px}h2 b{color:#155a53;background:#dae9e4;padding:2px 10px;border-radius:14px}h3{font-size:17px;line-height:1.3;margin:8px 0}
p{color:#506970;margin:7px 0}small{color:#076955;font-weight:650;letter-spacing:.04em}
a{color:#006a60;text-underline-offset:3px}.cursor,main{display:grid;gap:16px;grid-template-columns:repeat(4,minmax(0,1fr))}.cursor{grid-template-columns:repeat(auto-fit,minmax(150px,1fr));margin:20px 0;background:#18373e;color:white;padding:17px;border-radius:14px}.cursor small{color:#a2e5d7;display:block}.cursor strong{display:block;font-size:15px;margin-top:4px}
.recorrencia{color:#644507;border-left:3px solid #e2b05c;padding-left:8px}.espera{font-weight:650;color:#116451;background:#e6f4ea;padding:8px 10px;border-radius:7px}
article,.empty{background:white;border:1px solid #d5e2de;border-radius:14px;margin:0 0 13px;padding:16px;overflow-wrap:anywhere}.empty{background:transparent;color:#5b7379;font-size:13px;border-style:dashed}.stop{background:#fff1df;color:#82370f;border-radius:8px;padding:10px 12px}
.source,details{font-size:12px;margin-top:10px}summary{cursor:pointer;color:#056753}li,.cursor{overflow-wrap:anywhere}main{grid-template-columns:repeat(auto-fit,minmax(min(100%,265px),1fr))}
.emptycol{display:none}.counts{display:flex;gap:10px;flex-wrap:wrap;margin-top:18px}.counts span{padding:7px 13px;background:#deebe6;border-radius:8px}.counts span b{margin-left:10px}.counts span:nth-child(3){background:#f8e7d7}
main:has(.emptycol:nth-child(1)):has(.emptycol:nth-child(2))>section:nth-child(4){display:grid;grid-template-columns:repeat(2,minmax(0,1fr));column-gap:12px}
main>section:nth-child(4)>h2{grid-column:1/-1}
@media(max-width:780px){main:has(.emptycol:nth-child(1)):has(.emptycol:nth-child(2))>section:nth-child(4){display:block}}
section:nth-child(3) h2 b{color:#973b10;background:#ffe9d3}article p{font-size:13px}
@media(max-width:900px){main{grid-template-columns:repeat(2,minmax(0,1fr))}}@media(max-width:540px){main{display:block}}
</style><small>ESTEIRA &nbsp; / &nbsp; ACOMPANHAMENTO LOCAL</small><h1>Andamento do trabalho</h1><a style="display:inline-block;padding:10px 16px;border-radius:9px;background:#16554b;color:white;text-decoration:none;margin:8px 0" href="novo.html">+ Preparar pedido inicial</a> &nbsp; <a href="revisao.html">Revisão com três especialistas →</a><p>Leitura de """+esc(d['leitura'])+""" · Somente leitura</p>"""+processo+alertas+observacao(d.get('observacao'))+('<div class="counts">'+contagem+'</div>' if contagem else '')+('<main>'+board+'</main>' if d['tarefas'] else '')+simulacao+pedidos+fontes+"""<p>O quadro acompanha o que foi registrado. Uma tarefa na fila ainda não tem executor ativo. Consulte as fontes antes de decidir se a etapa pode avançar.</p></html>"""


def roteiro(pedido):
    linhas=[]
    for etapa in pedido['etapas']:
        v=etapa['percentual']
        pct='N/A' if v is None else (f'{v:g}%').replace('.',',')
        itens=''.join('<li>'+esc(item['criterio'])+' · '+esc(item['estado'])+
                       (' · '+esc(item['referencia']) if item.get('referencia') else '')+'</li>'
                       for item in etapa['itens'])
        linhas.append('<tr><td><details><summary>'+esc(etapa['id'])+' · '+esc(etapa['titulo'])+
                      '</summary><ol>'+itens+'</ol></details></td><td>'+str(etapa['evidencia'])+' / '+
                      str(etapa['aplicaveis'])+'</td><td>'+str(etapa['pendente'])+'</td><td>'+
                      str(etapa['bloqueado'])+'</td><td>'+str(etapa['na'])+'</td><td><b>'+pct+'</b></td></tr>')
    return ('<h2>'+esc(pedido['id'])+' · '+esc(pedido['tipo'])+' · '+esc(pedido['titulo'])+'</h2>'+
            '<article style="overflow:auto"><table><thead><tr><th>Etapa e critérios</th><th>Com referência</th><th>Pendentes</th>'+
            '<th>Bloqueados</th><th>N/A</th><th>Cobertura</th></tr></thead><tbody>'+''.join(linhas)+
            '</tbody></table></article>')
