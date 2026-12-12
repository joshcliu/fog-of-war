'use strict';

const byId = id => document.getElementById(id);
const node = (tag, content, cls) => {
  const e = document.createElement(tag);
  if (content !== undefined) e.textContent = content;
  if (cls) e.className = cls;
  return e;
};
const num = value => Number(value || 0).toLocaleString();
const timeLabel = stamp => stamp ? new Date(stamp).toLocaleString([], {month:'short',day:'numeric',hour:'numeric',minute:'2-digit',second:'2-digit'}) : 'unknown';
const percent = (a,b) => b ? (100 * (a || 0) / b).toFixed(1) + '%' : '—';
const names = new Map();
function badge(state) {
  const lower = state.toLowerCase();
  const category = lower.includes('queued') ? 'queued' : lower.includes('failed') || lower.includes('stopped') ? 'failed' : lower;
  const label = category === 'queued' ? 'Queued' : state.charAt(0).toUpperCase() + state.slice(1);
  return node('span', label, 'badge ' + category.split(' ')[0]);
}
function card(study, online) {
  const box = node('article',undefined,'card ' + (online && study.state === 'running' ? 'running' : ''));
  const head = node('div',undefined,'head');
  head.append(node('h2',study.title),badge(!online && study.state === 'running' ? 'Last seen running' : study.state));
  box.append(head,node('p',study.description,'sub'));
  const total = study.target ? study.target * 2 : null;
  const line = node('div',undefined,'progress-label');
  line.append(node('strong', num(study.games) + (total ? ' / ' + num(total) : '') + ' games'),node('span',percent(study.games,total) + ' complete'));
  const bar = node('div',undefined,'track');
  const fill = node('i'); fill.style.width = (total ? Math.min(100,100*study.games/total) : 0) + '%'; bar.append(fill);
  box.append(line,bar);
  if (study.queuedAfter) box.append(node('p','Waiting for ' + (names.get(study.queuedAfter) || study.queuedAfter) + ' to release the compute slot.','queued-msg'));
  if (study.games) {
    const wrapper = node('div',undefined,'table-scroll');
    const table = node('table');
    table.setAttribute('aria-label',study.title+' scores against v7');
    const header = table.createTHead().insertRow();
    for (const text of ['Bot','Games','Points','Score','W · D · L','Forfeits¹','Reply prepared²']) header.append(node('th',text));
    const body = table.createTBody();
    for (const [mode,label] of Object.entries(study.labels)) {
      const a = study.arms[mode] || {};
      const r = body.insertRow();
      const th = node('th',label); th.scope='row'; r.append(th);
      for (const value of [num(a.games),num(a.points),percent(a.points,a.games),
          [a.wins,a.draws,a.losses].map(num).join(' · '),num(a.forfeits),percent(a.responseHit,a.opportunities)]) {
        r.append(node('td',value));
      }
      r.cells[2].className='score';
    }
    wrapper.append(table); box.append(wrapper);
    const sign = study.pairedPoints > 0 ? '+' : '';
    const pair = study.pairs ? sign + num(study.pairedPoints) + ' challenger points across ' + num(study.pairs) + ' matched openings and seats.' : 'Waiting for both bots to finish a matching opening and seat.';
    box.append(node('p',pair,'footnote'));
    box.append(node('p','¹ Either side.  ² The previous search already contained a response to the next private observation.','footnote'));
  }
  if (study.errors) box.append(node('p',num(study.errors)+' worker errors recorded.','queued-msg'));
  if (study.ledgerAt) box.append(node('p','Latest scored game · '+timeLabel(study.ledgerAt),'footnote'));
  return box;
}
function draw(data) {
  for (const s of data.studies) names.set(s.id,s.title);
  byId('runs').replaceChildren(...data.studies.map(s=>card(s,data.online)));
  byId('sync').textContent = data.online ? 'Last synced '+timeLabel(data.checkedAt) : data.refreshing ? 'Checking Sketch5…' : 'Cached · '+timeLabel(data.checkedAt);
  const note = data.message || (!data.online && !data.refreshing ? 'Viewing saved results. Live scores require the shared Sketch5 session.' : '');
  byId('notice').textContent=note; byId('notice').hidden=!note;
  byId('recent').replaceChildren(...data.recent.map(job=>{
    const li=node('li'); const tag=node('span',names.get(job.id) || job.id.replace(/^sketch5-/, ''));
    tag.append(node('small','Started '+timeLabel(job.startedAt)));
    li.append(tag,badge(!data.online && job.status==='running'?'Last seen running':job.status)); return li;
  }));
}
let next, loading=false;
async function refresh() {
  if (loading) return;
  clearTimeout(next); loading=true; byId('refresh').disabled=true;
  let delay=30000;
  try {
    const response=await fetch('/api/live',{cache:'no-store'});
    if (!response.ok) throw Error('Unavailable');
    const data=await response.json(); draw(data);
    if (data.refreshing) delay=1800;
  } catch {
    byId('notice').textContent='Could not reach the local viewer. Start it with make viewer.';
    byId('notice').hidden=false;
    byId('sync').textContent='Viewer offline';
  } finally {
    loading=false;byId('refresh').disabled=false;
    if(!document.hidden) next=setTimeout(refresh,delay);
  }
}
document.addEventListener('visibilitychange',()=>{clearTimeout(next); if(!document.hidden) refresh();});
byId('refresh').onclick=refresh;
refresh();
