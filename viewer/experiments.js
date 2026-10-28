'use strict';
const $=id=>document.getElementById(id);
const state={data:null,selected:new URLSearchParams(location.search).get('experiment')||'',filter:'all',query:'',tab:'games',busy:false,noteRequest:0};
const fmt=n=>Number.isInteger(n)?String(n):Number(n).toFixed(1);
const date=t=>t?new Date(typeof t==='number'?t*1000:t).toLocaleString([], {month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}):'—';
const el=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e;};
const warnings=new Set(['Stopped','Below gate','Interrupted','Needs review','Status unknown']);
const neutral=new Set(['Recorded','Scouting','Demonstration','Pending']);
function badge(status){return 'badge'+(warnings.has(status)?' warning':neutral.has(status)?' neutral':'');}
function setSelected(id,scroll=false){state.selected=id;const url=new URL(location.href);url.searchParams.set('experiment',id);history.replaceState(null,'',url);renderTable();renderDetail();if(scroll)$('experiment-detail').scrollIntoView({behavior:'instant',block:'start'});}
function renderTable(){
 const all=state.data.experiments;
 const rows=all.filter(r=>(state.filter==='all'||(state.filter==='research'?['current','research'].includes(r.category):r.category===state.filter))&&`${r.title} ${r.subtitle} ${r.status}`.toLowerCase().includes(state.query));
 const fragment=document.createDocumentFragment();
 for(const r of rows){
  const tr=el('tr',r.id===state.selected?'selected':'');
  const name=el('td'),button=el('button','experiment-button');button.type='button';button.setAttribute('aria-pressed',String(r.id===state.selected));button.append(el('strong','',r.title),el('span','',r.subtitle));button.onclick=()=>setSelected(r.id);name.append(button);tr.append(name);
  tr.append(el('td','num',`${r.games}${r.planned?' / '+r.planned:''}`));
  const score=el('td','num');if(r.points!==null){const labels=el('div','score-label');labels.append(el('span','',`${fmt(r.points)} / ${r.scoredGames}`),el('span','',`${(100*r.points/r.scoredGames).toFixed(1)}%`));const bar=el('div','bar'),fill=el('span');fill.style.width=`${100*r.points/r.scoredGames}%`;bar.append(fill);score.append(labels,bar);}else score.append(el('span','muted','Not scored'));tr.append(score);
  tr.append(el('td','num',r.scoredGames?`${r.wins} · ${r.draws} · ${r.losses}`:'—'));
  const status=el('td');status.append(el('span',badge(r.status),r.status));tr.append(status);fragment.append(tr);
 }
 $('experiment-rows').replaceChildren(fragment);$('empty').hidden=!!rows.length;$('count').textContent=`${rows.length} of ${all.length} experiments · ${rows.reduce((n,r)=>n+r.games,0)} saved games`;
}
function renderRunner(){
 const r=state.data.experiments.find(r=>r.activeJob);
 $('runner').hidden=!r;if(!r)return;
 $('runner').classList.toggle('attention',warnings.has(r.status));
 $('runner-title').textContent=`${r.title} · ${r.status.toLowerCase()} · ${r.games}/${r.planned} games saved`;
 const a=r.activity;let detail=r.activeJob;
 if(a){const age=Math.max(0,Math.round(Date.now()/1000-a.updatedAt));detail+=` · candidate ${a.candidateColor} · last move ${a.move||'—'} · activity ${age<60?age+'s':Math.floor(age/60)+'m'} ago`;if(Number.isFinite(a.clockAtPrompt))detail+=` · ${a.clockAtPrompt.toFixed(1)}s before that move`;}
 if(a&&Number.isInteger(a.evalDepth))detail+=` · Stockfish depth ${a.evalDepth}`;
 if(r.status==='Interrupted')detail+=' · recorded runner process is no longer present';if(r.error)detail+=` · ${r.error}`;
 $('runner-detail').textContent=detail;$('runner-select').onclick=e=>{e.preventDefault();setSelected(r.id,true);};
}
function renderDetail(){
 const r=state.data.experiments.find(r=>r.id===state.selected);$('experiment-detail').hidden=!r;if(!r)return;
 $('detail-title').textContent=r.title;$('detail-kind').textContent=r.category==='scouting'?'Scouting collection':'Experiment record';$('detail-status').textContent=r.status;$('detail-status').className=badge(r.status);$('hypothesis').textContent=r.hypothesis;$('criterion').textContent=r.criterion;
 const settings=[];if(r.planned)settings.push(`${r.games}/${r.planned} games`);else settings.push(`${r.games} saved games`);
 if(r.scoredGames)settings.push(`${r.wins} wins · ${r.draws} draws · ${r.losses} losses`);
 const c=r.settings;if(c.worlds)settings.push(`${c.worlds} candidate worlds`);if(c.opponent_worlds)settings.push(`${c.opponent_worlds} opponent worlds`);if(c.base_time!==undefined)settings.push(`${c.base_time}+${c.increment||0} clock`);if(c.seconds!==undefined)settings.push(`${c.seconds}s search ${r.id.startsWith('clock')?'ceiling':'setting'}`);
 if(c.opponent)settings.push(`Opponent: ${c.opponent}`);settings.push('Updated '+date(r.updatedAt));$('settings').replaceChildren(...settings.map(s=>el('span','setting',s)));
 $('audit').hidden=r.auditedGames===null&&r.candidateForfeits===null;
 const audit=[];
 if(r.auditedGames!==null){audit.push(`${r.auditedGames} games audited in completed pairs`);audit.push(`${r.clockAnomalies} clock anomalies`);if(r.auditedForfeits!==undefined)audit.push(`${r.auditedForfeits} candidate forfeits in audited games`);if(r.games>r.auditedGames)audit.push(`${r.games-r.auditedGames} finished game(s) awaiting pair audit`);if(Number.isFinite(r.meanDecisionSeconds))audit.push(`${r.meanDecisionSeconds.toFixed(2)}s mean charged decision time`);if(r.fallbacks!==undefined)audit.push(`${r.fallbacks} fallback decisions`);}else if(r.candidateForfeits!==null)audit.push(`${r.candidateForfeits} candidate forfeits recorded`);
 $('audit').textContent=audit.join(' · ');$('audit').classList.toggle('warn',!!r.clockAnomalies);
 $('detail-game-count').textContent=r.games;
 const fragment=document.createDocumentFragment();for(const g of r.entries){const a=el('a','game');a.href='/?game='+encodeURIComponent(g.path)+'&ply=0&view=board';a.target='_blank';a.rel='noopener';const top=el('div','game-top');const letter=g.score===1?'W':g.score===0?'L':g.score===.5?'D':'—';top.append(el('span','num',g.seed??'Arena game'),el('span','game-result'+(g.score===0?' loss':''),letter));a.append(top,el('small','',`${g.candidateColor?'Candidate '+g.candidateColor:g.result} · ${g.plies} plies`));a.title=g.reason;a.setAttribute('aria-label',`${g.seed??'Arena'} ${g.candidateColor??''}, ${g.score===1?'candidate won':g.score===0?'candidate lost':g.score===.5?'draw':g.result}. Open replay`);fragment.append(a);}$('games').replaceChildren(fragment);$('games-empty').hidden=!!r.entries.length;
 $('note-links').replaceChildren(...(r.notes.length?r.notes.map(noteButton):[el('p','small muted','No specific report is linked to this run. Browse the notes below.')]));$('all-note-links').replaceChildren(...state.data.notes.map(noteButton));
 const events=state.data.events.filter(e=>e.experiment===r.id);$('events').replaceChildren(...(events.length?events.map(e=>{const line=el('div','event');line.append(el('time','',date(e.at)),el('span','',e.message));return line;}):[el('p','empty','No structured run log is linked to this experiment. The games and research notes remain available.')]));
}
function noteButton(name){const b=el('button','note-link',name.replace(/\.md$/,'').replaceAll('-',' '));b.type='button';b.onclick=()=>openNote(name);return b;}
async function openNote(name){const request=++state.noteRequest;$('note-title').textContent=name;$('note-body').textContent='Loading…';if(!$('note-dialog').open)$('note-dialog').showModal();try{const response=await fetch('/api/note?name='+encodeURIComponent(name));const data=await response.json();if(!response.ok)throw Error(data.error||'Could not read note');if(request===state.noteRequest)$('note-body').textContent=data.text;}catch(e){if(request===state.noteRequest)$('note-body').textContent=e.message;}}
function setTab(name){state.tab=name;for(const tab of ['games','notes','log']){$(tab+'-tab').setAttribute('aria-selected',String(tab===name));$(tab+'-panel').hidden=tab!==name;}}
async function refresh(){if(state.busy)return;state.busy=true;$('refresh').disabled=true;try{const response=await fetch('/api/experiments');const data=await response.json();if(!response.ok)throw Error(data.error||'Could not read experiments');state.data=data;if(!data.experiments.some(r=>r.id===state.selected))state.selected=data.experiments[0]?.id||'';renderTable();renderDetail();renderRunner();$('connection-error').hidden=true;$('freshness').textContent='Updated '+new Date(data.generatedAt).toLocaleTimeString([],{hour:'numeric',minute:'2-digit',second:'2-digit'});}catch(e){$('connection-error').hidden=false;$('connection-error').textContent='Could not refresh local evidence. '+e.message+(state.data?' Showing the last loaded results.':' Start the local viewer and try again.');$('freshness').textContent='Refresh unavailable';}finally{state.busy=false;$('refresh').disabled=false;}}
$('refresh').onclick=refresh;$('search').oninput=e=>{state.query=e.target.value.trim().toLowerCase();if(state.data)renderTable();};document.querySelectorAll('[data-filter]').forEach(b=>b.onclick=()=>{state.filter=b.dataset.filter;document.querySelectorAll('[data-filter]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));if(state.data)renderTable();});for(const name of ['games','notes','log']){$(name+'-tab').onclick=()=>setTab(name);$(name+'-tab').onkeydown=e=>{const tabs=['games','notes','log'];if(['ArrowRight','ArrowLeft','Home','End'].includes(e.key)){e.preventDefault();const index=e.key==='Home'?0:e.key==='End'?2:(tabs.indexOf(name)+(e.key==='ArrowRight'?1:2))%3;setTab(tabs[index]);$(tabs[index]+'-tab').focus();}};}
$('close-note').onclick=()=>$('note-dialog').close();$('note-dialog').addEventListener('click',e=>{if(e.target===$('note-dialog')){const box=$('note-dialog').getBoundingClientRect();if(e.clientX<box.left||e.clientX>box.right||e.clientY<box.top||e.clientY>box.bottom)$('note-dialog').close();}});
window.addEventListener('popstate',()=>{state.selected=new URLSearchParams(location.search).get('experiment')||'clock screen';if(state.data){renderTable();renderDetail();}});document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh();});setInterval(()=>{if(!document.hidden)refresh();},20000);refresh();
