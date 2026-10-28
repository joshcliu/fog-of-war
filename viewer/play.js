import {pieceSvg} from './pieces.js';
const $ = id => document.getElementById(id);
let game=null, selected=null, promotion=[], busy=false, revealed=false, boardKey='';
const square = i => 'abcdefgh'[i%8]+(Math.floor(i/8)+1);
const names={p:'pawn',n:'knight',b:'bishop',r:'rook',q:'queen',k:'king'};
const clock = n => `${Math.floor(Math.max(0,Math.ceil(n))/60)}:${String(Math.max(0,Math.ceil(n))%60).padStart(2,'0')}`;
const resultLabel = g => g.result==='1/2-1/2'?'Draw':g.result==='*'?(g.thinking?'Bot is thinking…':'Your move'):((g.result==='1-0')===(g.side==='white')?'You won':'Bot won');
function element(tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;}
function renderBoard(force=false){
 const side=game?.side||$('side').value, key=[game?.id,game?.ply,side,revealed,selected,busy].join(':');
 if(key===boardKey&&!force)return;boardKey=key;
 const initial='RNBQKBNRPPPPPPPP----------------????????????????????????????????';
 const board=game?(revealed?game.revealedBoard:game.view):(side==='white'?initial:'????????????????????????----------------pppppppprnbqkbnr');
 const legal=game?.yourTurn&&!busy?game.moves:[],targets=new Set(legal.filter(m=>m.slice(0,2)===selected).map(m=>m.slice(2,4)));
 const node=$('board');node.replaceChildren();node.classList.toggle('locked',!game?.yourTurn||busy);
 for(let r=0;r<8;r++)for(let c=0;c<8;c++){
  const rank=side==='white'?7-r:r,file=side==='white'?c:7-c,i=rank*8+file,sq=square(i),p=board[i];
  const b=element('button',`square ${(rank+file)%2?'light':'dark'}${p==='?'?' fog':''}${selected===sq?' selected':''}${targets.has(sq)?' destination':''}`);b.type='button';b.dataset.square=sq;
  const detail=p==='?'?'unknown':p==='-'?'empty':`${p===p.toUpperCase()?'White':'Black'} ${names[p.toLowerCase()]}`;
  b.setAttribute('aria-label',`${sq}, ${detail}${targets.has(sq)?', legal destination':''}`);b.setAttribute('aria-disabled',String(!game?.yourTurn||busy));
  if(p!=='?'&&p!=='-'){const wrap=element('span','piece-wrap');wrap.innerHTML=pieceSvg(p);b.append(wrap);}
  if(c===0)b.append(element('span','rank coordinate',rank+1));if(r===7)b.append(element('span','file coordinate','abcdefgh'[file]));
  b.onclick=()=>choose(sq);node.append(b);
 }
}
function render(){
 const active=game?.result==='*',side=game?.side||$('side').value,white=side==='white';
 document.querySelector('.play-layout').classList.toggle('is-active',!!active);
 $('human-name').textContent=`You · ${white?'White':'Black'}`;$('human-dot').className='player-dot '+side;$('bot-dot').className='player-dot '+(white?'black':'white');
 $('human-clock').textContent=game?.timed?clock(game.clocks[white?0:1]):'Untimed';$('bot-clock').textContent=game?clock(game.clocks[white?1:0]):'3:00';
 $('human-clock').classList.toggle('active-clock',!!game?.yourTurn);$('bot-clock').classList.toggle('active-clock',!!game?.thinking);
 $('human-turn').textContent=game?.yourTurn?'YOUR MOVE':'';$('bot-turn').textContent=game?.thinking?'THINKING':'';
 $('status').textContent=game?resultLabel(game):'Ready when you are';
 $('start').disabled=!!active||busy;$('side').disabled=$('mode').disabled=!!active||busy;
 $('start').replaceChildren(document.createTextNode(`${game&&!active?'Play again':'Play'} as ${$('side').value==='white'?'White':'Black'}`),element('span','','↗'));
 $('resign').disabled=!active||!!game?.thinking||busy;$('reveal').hidden=$('download').hidden=!game||!!active;
 $('reveal').textContent=revealed?'Return to your view':'Reveal final board';
 $('board-note').textContent=game&&!active?`${game.reason}. ${revealed?'Full board revealed.':'This was your final private view.'}`:'Click a piece, then a highlighted square. Shaded squares are unknown.';
 $('promotion').hidden=promotion.length===0;
 const historyKey=game?`${game.id}:${game.ply}`:'';
 if($('history').dataset.key!==historyKey){
  $('history').dataset.key=historyKey;$('history').replaceChildren();
  for(const h of game?.history||[]){const li=element('li',h.move?'':'hidden-move');li.append(element('span','',`${Math.ceil(h.ply/2)}${h.ply%2?'.':'…'}`),document.createTextNode(h.move?`${h.move.slice(0,2)} → ${h.move.slice(2,4)}${h.move[4]?' = '+h.move[4].toUpperCase():''}`:'Opponent moved'));$('history').append(li);}
  $('history').scrollTop=$('history').scrollHeight;
 }
 $('move-count').textContent=`${game?.ply||0} plies`;$('history-empty').hidden=!!game?.ply;renderBoard();
}
function update(g){if(game?.id!==g?.id||game?.ply!==g?.ply){selected=null;promotion=[];}game=g;render();}
async function request(path,body){
 busy=true;$('message').textContent='';render();
 try{const response=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const data=await response.json();if(!response.ok)throw Error(data.error||'Request failed');update(data.game);}
 catch(e){$('message').textContent=e.message;}finally{busy=false;render();}
}
function choose(sq){
 if(!game?.yourTurn||busy)return;
 const options=game.moves.filter(m=>m.slice(0,2)===selected&&m.slice(2,4)===sq);
 if(options.length>1){promotion=options;render();return;}
 if(options.length===1){sendMove(options[0]);return;}
 promotion=[];selected=selected===sq?null:game.moves.some(m=>m.slice(0,2)===sq)?sq:null;render();
}
function sendMove(move){promotion=[];request('/api/move',{id:game.id,ply:game.ply,move});}
$('start').onclick=()=>{revealed=false;request('/api/new',{side:$('side').value,timed:$('mode').value==='timed'});};
$('resign').onclick=()=>{if(confirm('Resign this game?'))request('/api/resign',{id:game.id});};
$('reveal').onclick=()=>{revealed=!revealed;render();};
$('download').onclick=async()=>{try{const r=await fetch('/api/replay');if(!r.ok)throw Error('Replay is not ready');const url=URL.createObjectURL(await r.blob()),a=element('a');a.href=url;a.download=`fogitos-${game.id}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}catch(e){$('message').textContent=e.message;}};
document.querySelectorAll('[data-promote]').forEach(b=>b.onclick=()=>{const m=promotion.find(m=>m[4]===b.dataset.promote);if(m)sendMove(m);});
$('cancel-promotion').onclick=()=>{promotion=[];render();};$('side').onchange=()=>render();
$('mode').onchange=()=>{$('mode-note').textContent=$('mode').value==='practice'?'You are untimed. The bot uses its usual 180 + 2 clock.':'Both players get three minutes, plus two seconds after each move.';};
let polling=false;
async function poll(){if(busy||polling)return;polling=true;try{const r=await fetch('/api/state');if(!r.ok)throw Error('Play server unavailable');update((await r.json()).game);}catch(e){$('message').textContent='Connection lost. Your game stays on the server; retrying…';}finally{polling=false;}}
render();poll();setInterval(poll,750);
