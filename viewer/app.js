'use strict';
const $ = id => document.getElementById(id);
const state = {games: [], game: null, path: '', ply: 0, view: 'board', flipped: false, timer: null, request: 0, listLimit: 100};
const names = {p:'pawn', r:'rook', n:'knight', b:'bishop', q:'queen', k:'king'};
// Original, self-contained SVG silhouettes. No third-party asset requests.
const shapes = {
 p:'<circle cx="24" cy="12" r="6"/><path d="M19 19h10l-2 9 6 7H15l6-7z"/><path d="M13 36h22v5H13z"/>',
 r:'<path d="M12 6h6v6h4V6h4v6h4V6h6v12l-5 4 1 12H16l1-12-5-4z"/><path d="M12 35h24v6H12z"/><path d="M17 24h14"/>',
 n:'<path d="M15 35l3-11-8 1-2-6L20 8l1-5 7 5c11 7 9 19 6 27z"/><path d="M12 36h25v5H12z"/><path d="M16 19l5-3m8-2c1 6-2 8-6 11"/><circle cx="24" cy="12" r="1.2" fill="currentColor"/>',
 b:'<path d="M24 4c-3 5-10 10-10 16 0 5 4 8 10 8s10-3 10-8c0-6-7-11-10-16z"/><path d="M26 11l-6 10m-2 8h12l3 6H15z"/><path d="M11 36h26v5H11z"/>',
 q:'<path d="M13 30L8 12l10 8 6-13 6 13 10-8-5 18z"/><circle cx="8" cy="9" r="3"/><circle cx="24" cy="5" r="3"/><circle cx="40" cy="9" r="3"/><path d="M15 31h18l2 5H13zM11 37h26v4H11z"/>',
 k:'<path d="M24 3v11m-5-6h10"/><path d="M16 29c0-5-7-8-7-13 0-7 10-7 15-1 5-6 15-6 15 1 0 5-7 8-7 13z"/><path d="M16 30h16l3 6H13zM11 37h26v4H11z"/>'
};
const el = (tag, cls, text) => {const node = document.createElement(tag); if(cls) node.className=cls; if(text!==undefined) node.textContent=text; return node;};
const isWhite = piece => piece !== '-' && piece === piece.toUpperCase();
const squareName = index => 'abcdefgh'[index%8] + (Math.floor(index/8)+1);
const squareIndex = name => 'abcdefgh'.indexOf(name[0]) + 8*(Number(name[1])-1);
const sideAt = ply => ply%2 ? 'white' : 'black';
const prettyMove = move => move ? `${move.slice(0,2)} → ${move.slice(2,4)}${move[4] ? ' = '+move[4].toUpperCase() : ''}` : 'Starting position';
function notify(text) {$('message').textContent=text;}
function resultText(result) {return {'1-0':'White wins','0-1':'Black wins','1/2-1/2':'Draw'}[result] || 'Unfinished';}
function clock(seconds) {if(!Number.isFinite(seconds)) return '—:—'; seconds=Math.max(0,Math.ceil(seconds)); return `${Math.floor(seconds/60)}:${String(seconds%60).padStart(2,'0')}`;}
function number(value, digits=0) {return Number.isFinite(value) ? value.toLocaleString(undefined,{maximumFractionDigits:digits}) : '—';}
function pieceSvg(piece) {return `<svg viewBox="0 0 48 48" aria-hidden="true" class="piece ${isWhite(piece)?'white':'black'}">${shapes[piece.toLowerCase()] || ''}</svg>`;}
function mayShowMove(ply) {return state.view==='board' || sideAt(ply)===state.view;}
function updateURL() {
 if(!state.path) return;
 const url=new URL(location.href);url.search='';url.searchParams.set('game',state.path);url.searchParams.set('ply',state.ply);url.searchParams.set('view',state.view);
 history.replaceState(null,'',url);
}
function stop() {clearInterval(state.timer);state.timer=null;$('play').textContent='▶';$('play').setAttribute('aria-label','Play replay');}
function play() {
 if(!state.game) return;
 if(state.timer) {stop();return;}
 if(state.ply===state.game.frames.length-1) setPly(0);
 $('play').textContent='Ⅱ';$('play').setAttribute('aria-label','Pause replay');
 state.timer=setInterval(()=>{if(state.ply>=state.game.frames.length-1)stop();else setPly(state.ply+1);},Number($('speed').value));
}
function setPly(ply) {
 if(!state.game) return;
 state.ply=Math.max(0,Math.min(state.game.frames.length-1,Number(ply)||0));
 renderPosition();updateURL();
 if(state.ply===state.game.frames.length-1)stop();
}
function setView(view) {
 state.view=view;
 if(view!=='board')state.flipped=view==='black';
 document.querySelectorAll('[data-view]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.view===view));
 $('vision').disabled=view!=='board';
 renderMoves();renderPosition();updateURL();
}
function renderBoard() {
 const frame=state.game?.frames[state.ply], board=$('board');board.replaceChildren();
 const squares=frame?.[state.view] || '-'.repeat(64);
 const last=frame?.move && mayShowMove(state.ply) ? [squareIndex(frame.move.slice(0,2)),squareIndex(frame.move.slice(2,4))] : [];
 for(let row=0;row<8;row++)for(let col=0;col<8;col++) {
  const file=state.flipped?7-col:col,rank=state.flipped?row:7-row,index=rank*8+file,piece=squares[index];
  const cell=el('div',`square ${(rank+file)%2?'light':'dark'}`);cell.dataset.square=squareName(index);
  if(piece==='?')cell.classList.add('fog');
  if(last.includes(index))cell.classList.add('last-move');
  if(piece!=='?' && piece!=='-') {const icon=el('span','piece-wrap');icon.innerHTML=pieceSvg(piece);cell.append(icon);}
  if(frame && state.view==='board' && $('vision').checked) {
   const hidden=piece==='-' ? frame.white[index]==='?'&&frame.black[index]==='?' : frame[isWhite(piece)?'black':'white'][index]==='?';
   if(hidden) {cell.classList.add('hidden-to-opponent');const dot=el('span','hidden-dot');dot.setAttribute('aria-hidden','true');cell.append(dot);}
  }
  if(col===0)cell.append(el('span','rank coordinate',rank+1));
  if(row===7)cell.append(el('span','file coordinate','abcdefgh'[file]));
  const detail=piece==='?'?'unknown':piece==='-'?'empty':`${isWhite(piece)?'White':'Black'} ${names[piece.toLowerCase()]}`;
  cell.title=`${squareName(index)} · ${detail}`;cell.setAttribute('aria-label',cell.title);board.append(cell);
 }
 const visible=[...squares].filter(x=>x!=='?').length;
 board.setAttribute('aria-label',`${state.view==='board'?'Full board':state.view+' observation'}, ply ${state.ply}, ${visible} visible squares`);
 $('view-note').textContent=state.view==='board' ? ($('vision').checked?'Dotted squares: piece hidden from its opponent, or empty square hidden from both.':'Full board · both players’ pieces are revealed.') : `${state.view==='white'?'White':'Black'} sees ${visible} / 64 squares. Shaded squares are unknown; opponent moves are concealed.`;
}
function renderPosition() {
 renderBoard();if(!state.game)return;
 const game=state.game,frame=game.frames[state.ply],total=game.frames.length-1;
 $('scrubber').max=total;$('scrubber').value=state.ply;$('ply').textContent=`${state.ply} / ${total} plies`;
 $('position').textContent=state.ply===0?'Starting position':mayShowMove(state.ply)?`${Math.ceil(state.ply/2)}${state.ply%2?'.':'…'} ${prettyMove(frame.move)}`:'Opponent moved';
 const sides=state.flipped?['white','black']:['black','white'];
 for(const [i,where] of ['top','bottom'].entries()) {
  const side=sides[i],index=side==='white'?0:1;
  $(where+'-name').textContent=game.meta?.[side] || game[side] || side;
  $(where+'-clock').textContent=clock(frame.clocks?.[index]);
  $(where+'-player').querySelector('.player-dot').className='player-dot '+side;
  const toMove=state.ply%2===index && (state.ply<total || game.result==='*');
  $(where+'-turn').textContent=toMove?'TO MOVE':'';$(where+'-clock').classList.toggle('active-clock',toMove);
 }
 $('first').disabled=$('previous').disabled=state.ply===0;
 $('last').disabled=$('next').disabled=state.ply===total;
 const old=$('moves').querySelector('.current');if(old){old.classList.remove('current');old.removeAttribute('aria-current');}
 const selected=$('moves').querySelector(`[data-ply="${state.ply}"]`);
 if(selected){selected.classList.add('current');selected.setAttribute('aria-current','step');const box=$('moves'); if(selected.offsetTop<box.scrollTop||selected.offsetTop+selected.offsetHeight>box.scrollTop+box.clientHeight)box.scrollTop=selected.offsetTop-box.clientHeight/2;}
 renderMetrics();
}
function renderMoves() {
 const box=$('moves');box.replaceChildren();if(!state.game)return;
 const frames=state.game.frames;
 for(let i=1;i<frames.length;i+=2) {
  const row=el('div','move-row');row.append(el('span','move-number',Math.ceil(i/2)));
  for(const ply of [i,i+1]) {
   if(ply>=frames.length){row.append(el('span'));continue;}
   const shown=mayShowMove(ply),text=shown?prettyMove(frames[ply].move):'Hidden move';
   const b=el('button',shown?'':'concealed',text);b.dataset.ply=ply;
   b.setAttribute('aria-label',`Go to ply ${ply}: ${text}`);b.addEventListener('click',()=>{stop();setPly(ply);});row.append(b);
  }
  box.append(row);
 }
 $('move-count').textContent=`${frames.length-1} plies`;
}
function renderMetrics() {
 $('metrics').replaceChildren();$('strategy').replaceChildren();$('metric-side').textContent='—';
 if(!state.ply){$('metric-note').textContent='Select a move to inspect its recorded search.';return;}
 const side=sideAt(state.ply),frame=state.game.frames[state.ply],metrics=state.game.metrics?.[side]?.[Math.floor((state.ply-1)/2)];
 if(state.view!=='board' && state.view!==side) {$('metric-note').textContent='Opponent decision details are hidden in this perspective.';return;}
 $('metric-side').textContent=side==='white'?'White':'Black';
 if(!metrics || (metrics.move && metrics.move!==frame.move)) {$('metric-note').textContent='No matching search statistics were saved for this move.';return;}
 $('metric-note').textContent=metrics.fallback?'Fallback move · the normal search was unavailable.':'Recorded at the decision, before the move.';
 for(const [label,value] of [['Decision time',number(metrics.decisionSeconds??metrics.searchSeconds,2)+' s'],['Possible boards',number(metrics.positions)],['Root worlds',number(metrics.rootWorlds)],['Expansions',number(metrics.expansions)]]) {
  const cell=el('div','metric');cell.append(el('span','muted small',label),el('strong','',value));$('metrics').append(cell);
 }
 if(metrics.strategy && typeof metrics.strategy==='object') {
  $('strategy').append(el('div','eyebrow','SEARCH MIX'));
  Object.entries(metrics.strategy).filter(([move,p])=>/^[a-h][1-8][a-h][1-8][qrbn]?$/.test(move)&&Number.isFinite(p)).sort((a,b)=>b[1]-a[1]).slice(0,4).forEach(([move,p])=>{
   const row=el('div','strategy-row');row.append(el('span','',prettyMove(move)));const bar=el('span','strategy-bar'),fill=el('i');fill.style.width=Math.max(0,Math.min(100,p*100))+'%';bar.append(fill);row.append(bar,el('span','',number(p*100,1)+'%'));$('strategy').append(row);
  });
 }
}
function validate(data) {
 if(!data || !Array.isArray(data.frames) || !data.frames.length)throw Error('This JSON does not contain replay frames.');
 for(const frame of data.frames)if(['board','white','black'].some(k=>typeof frame?.[k]!=='string'||! /^[prnbqkPRNBQK?\-]{64}$/.test(frame[k])) || (frame.move!=null&&!/^[a-h][1-8][a-h][1-8][qrbn]?$/.test(frame.move)))throw Error('The replay has an invalid board or move.');
 return data;
}
function showGame(data,path,ply=0) {
 stop();state.game=validate(data);state.path=path;state.ply=0;
 const meta=data.meta || {};
 $('collection').textContent=meta.group || 'IMPORTED REPLAY';
 $('match-title').textContent=meta.seed ? `Seed ${meta.seed} · ${meta.candidateColor==='white'?'candidate as White':'candidate as Black'}` : `${data.white} vs ${data.black}`;
 $('result').textContent=resultText(data.result);$('reason').textContent=data.reason || 'No termination reason recorded.';
 $('details').replaceChildren();
 for(const [label,value] of [['Result',`${data.result} · ${data.reason||''}`],['Time control',`${data.timeControl?.baseSeconds ?? '—'} + ${data.timeControl?.incrementSeconds ?? '—'} seconds`],['Source',path || 'Local file'],['Game ID',data.id || '—']])$('details').append(el('dt','',label),el('dd','',value));
 renderMoves();setPly(ply);renderLibrary();notify('');
}
async function loadGame(path,ply=0) {
 const request=++state.request;stop();notify('Loading replay…');
 try {const res=await fetch('/api/replay?path='+encodeURIComponent(path));const data=await res.json();if(!res.ok)throw Error(data.error||'Could not load replay');if(request!==state.request)return;showGame(data,path,ply);}
 catch(err){if(request===state.request)notify(err.message);}
}
function renderLibrary() {
 const query=$('search').value.toLowerCase(),group=$('group').value,outcome=$('outcome').value;
 const filtered=state.games.filter(g=>(!group||g.group===group)&&(!outcome||g.result===outcome)&&`${g.white} ${g.black} ${g.seed||''} ${g.group} ${g.reason} ${g.id}`.toLowerCase().includes(query));
 $('count').textContent=`${filtered.length} games`;$('games').replaceChildren();
 if(!filtered.length){$('games').append(el('p','empty','No games match. Try another collection or open a replay JSON.'));return;}
 for(const g of filtered.slice(0,state.listLimit)) {
  const b=el('button','game-card'+(state.path===g.path?' selected':''));b.setAttribute('aria-pressed',state.path===g.path);
  const head=el('div','game-card-head');head.append(el('span','',g.seed?`SEED ${g.seed}`:String(g.id).slice(0,10)),el('span','game-score',g.result==='1/2-1/2'?'½–½':g.result.replace('-','–')));b.append(head);
  for(const [side,name] of [['white',g.white],['black',g.black]]){const row=el('div','game-player');row.append(el('span','player-dot '+side),el('span','',name));b.append(row);}
  b.append(el('div','game-card-foot',`${g.plies} plies · ${g.reason}`));b.addEventListener('click',()=>loadGame(g.path));$('games').append(b);
 }
 if(filtered.length>state.listLimit){const more=el('button','load-more','Show more games');more.onclick=()=>{state.listLimit+=100;renderLibrary();};$('games').append(more);}
}
async function refresh(initial=false) {
 try {
  const res=await fetch('/api/games');if(!res.ok)throw Error('The local viewer is offline. Restart scripts/visualize.py to reload the library.');
  const data=await res.json();state.games=data.games;
  const previous=$('group').value,groups=[...new Set(data.games.map(g=>g.group))];$('group').replaceChildren(new Option('All collections',''));
  groups.forEach(g=>$('group').append(new Option(g,g)));$('group').value=groups.includes(previous)?previous:'';
  if(initial) {
   const params=new URLSearchParams(location.search),path=params.get('game');
   state.view=['white','black'].includes(params.get('view'))?params.get('view'):'board';state.flipped=state.view==='black';
   document.querySelectorAll('[data-view]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.view===state.view));$('vision').disabled=state.view!=='board';
   if(groups.includes('128-world confirmation'))$('group').value='128-world confirmation';
   if(path){const item=state.games.find(g=>g.path===path);$('group').value=item?.group||'';await loadGame(path,Number(params.get('ply'))||0);}
   else if(state.games.length)await loadGame((state.games.find(g=>g.group===$('group').value)||state.games[0]).path);
  }
  renderLibrary();
 }catch(err){notify(err.message||'Could not load the library.');}
}
document.querySelectorAll('[data-view]').forEach(b=>b.addEventListener('click',()=>setView(b.dataset.view)));
for(const [id,fn] of Object.entries({first:()=>setPly(0),previous:()=>setPly(state.ply-1),next:()=>setPly(state.ply+1),last:()=>setPly(state.game.frames.length-1)}))$(id).onclick=()=>{if(state.game){stop();fn();}};
$('play').onclick=play;$('flip').onclick=()=>{state.flipped=!state.flipped;renderPosition();};
$('scrubber').oninput=e=>{stop();setPly(e.target.value);};$('speed').onchange=()=>{if(state.timer){stop();play();}};
$('vision').onchange=renderBoard;
for(const id of ['search','group','outcome'])$(id).addEventListener(id==='search'?'input':'change',()=>{state.listLimit=100;renderLibrary();});
$('refresh').onclick=()=>refresh();
$('link').onclick=async()=>{if(!state.path){notify('Imported files are local to this tab. Open the same file in another tab to share it.');return;}try{await navigator.clipboard.writeText(location.href);notify('Position link copied.');}catch{notify('Copy the address from your browser to share this position locally.');}};
$('file').onchange=async e=>{const file=e.target.files[0];if(!file)return;try{if(file.size>50*1024*1024)throw Error('Choose a replay smaller than 50 MB.');const data=validate(JSON.parse(await file.text()));++state.request;showGame(data,'');history.replaceState(null,'',location.pathname);}catch(err){notify(err.message);}e.target.value='';};
document.addEventListener('keydown',e=>{if(['INPUT','SELECT','TEXTAREA','SUMMARY'].includes(e.target.tagName)||e.ctrlKey||e.metaKey||e.altKey||!state.game||(e.key===' '&&e.target.tagName==='BUTTON'))return;const actions={ArrowLeft:()=>{stop();setPly(state.ply-1);},ArrowRight:()=>{stop();setPly(state.ply+1);},Home:()=>{stop();setPly(0);},End:()=>{stop();setPly(state.game.frames.length-1);},' ':play,f:()=>{$('flip').click();}};if(actions[e.key]){e.preventDefault();actions[e.key]();}});
renderBoard();refresh(true);setInterval(()=>{if(!document.hidden)refresh();},20000);
