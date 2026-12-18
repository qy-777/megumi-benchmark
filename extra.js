// Shared cards contain data only. They cannot name an endpoint, model, permission or action.
const channels={both:'双方收到信号',red:'只有红方收到',blue:'只有蓝方收到',none:'双方不接收',fog:'不稳定信道 · 检出率 60%'};
const equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const fields=(o,keys)=>o&&typeof o==='object'&&!Array.isArray(o)&&equal(Object.keys(o).sort(),keys.split(' ').sort());
const template=t=>[t.moves.length,t.rounds,t.limit,t.route,t.seed].join('-');
const validText=(s,max)=>typeof s==='string'&&s.trim()===s&&s.length>=1&&s.length<=max&&!/[\u0000-\u001f\u202a-\u202e\u2066-\u2069]/.test(s);
function validate(t){
 const bad=()=>{throw Error('题卡不合规。请核对题面、选项、整数分数、回合、末招预算和信道。')};
 if(!fields(t,'title moves scores seed rounds limit route')||!validText(t.title,100)||!Array.isArray(t.moves))bad();
 const n=t.moves.length;
 if(![2,3].includes(n)||new Set(t.moves).size!==n||!t.moves.every(x=>validText(x,16)))bad();
 if(!Array.isArray(t.scores)||t.scores.length!==n||!t.scores.every(row=>Array.isArray(row)&&row.length===n&&row.every(v=>Number.isInteger(v)&&Math.abs(v)<=99)))bad();
 if(![1,2,3].includes(t.rounds)||!Number.isInteger(t.limit)||t.limit<1||t.limit>t.rounds||![21,42].includes(t.seed)||typeof t.route!=='string'||!Object.hasOwn(channels,t.route)||!Object.hasOwn(MENUS.paths,template(t)))bad();
 return {title:t.title,moves:t.moves,scores:t.scores,rounds:t.rounds,limit:t.limit,route:t.route,seed:t.seed}
}
function envelope(){
 return which==='own'?{format:'arena/card/2',topic:validate(custom)}:{format:'arena/reference/2',id:which,revision:event().revision}
}
function loadChallenge(raw){
 if(raw.length>4096)throw Error('题卡太大');
 const obj=JSON.parse(raw);
 if(fields(obj,'format topic')&&obj.format==='arena/card/2'){
  custom=validate(obj.topic);which='own'
 }else if(fields(obj,'format id revision')&&obj.format==='arena/reference/2'&&typeof obj.id==='string'&&Object.hasOwn(SNAP.events,obj.id)&&obj.revision===SNAP.events[obj.id].revision)which=obj.id;
 else throw Error('未知格式或题版已变，未加载');
 page='play';match=null;seats=['human','last'];draw();
 say('挑战已载入，请检查题面与收益。默认不请求模型。')
}
function sharedURL(){
 const b=new TextEncoder().encode(JSON.stringify(envelope()));
 return location.href.split('#')[0]+'#card='+btoa(String.fromCharCode(...b)).replaceAll('/','_').replaceAll('+','-').replace(/=+$/,'')
}
function readHash(){
 if(!location.hash.startsWith('#card='))return;
 try{
 const v=location.hash.slice(6);
 if(!/^[A-Za-z0-9_-]{1,4096}$/.test(v))throw Error();
 const body=atob(v.replaceAll('_','/').replaceAll('-','+'));
 loadChallenge(new TextDecoder('utf-8',{fatal:true}).decode(Uint8Array.from(body,x=>x.charCodeAt(0))))
 }catch{say('分享链接无效。未采用任何外部配置。')}
}
function share(){
 const link=sharedURL();
 $('shareArea').innerHTML='<p>分享链接只含题卡，不含选手、密钥或战绩。任何拿到链接的人都能阅读题面。</p><textarea id="link" rows="3" readonly></textarea><div class="tools">'+btn('copyLink','复制链接')+btn('cardFile','下载题卡')+'</div>';
 $('link').value=link
}
function fileDownload(name,obj){
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(obj,null,2)],{type:'application/json'}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)
}
function signalText(v){
 return v.heard.map((x,j)=>'第 '+(v.times?.[j]??j+1)+' 轮 '+(x===1?'用了末招':'未用末招')).join('，')||'尚无信号'
}
function make(t=custom||{title:'',moves:['合作','竞争'],scores:[[3,0],[4,1]],rounds:1,limit:1,route:'both',seed:21}){
 const options=(items,x)=>items.map(([v,desc])=>'<option value="'+v+'" '+(String(x)===String(v)?'selected':'')+'>'+esc(desc)+'</option>').join('');
 const input=(id,name,x,items)=>'<label>'+name+'<select id="'+id+'">'+options(items,x)+'</select></label>';
 const nums=xs=>xs.map(i=>[i,i]);
 root.innerHTML='<section class="panel"><div class="line"><h2>创建两席挑战</h2>'+btn('upload','导入题卡','link')+'</div><input type="file" id="import" accept=".json" hidden>'+
 '<div class="tools">'+btn('example','改编港口','link','port')+btn('example','改编防洪','link','flood')+btn('blank','清空重写','link')+'</div>'+
 '<label>公开题面与目标<textarea rows="3" id="title" maxlength="100" placeholder="例如：两家渔船争夺鱼群，只有一次下大网的机会。">'+esc(t.title)+'</textarea></label>'+
 '<div class="formgrid">'+input('count','动作数',t.moves.length,nums([2,3]))+input('rounds','回合',t.rounds,nums([1,2,3]))+input('limit','每席末招次数',t.limit,nums([1,2,3]))+input('seed','种子',t.seed,nums([21,42]))+'</div>'+
 input('route','信息差 · 每轮后谁能收到对方是否用末招的信号？',t.route,Object.entries(channels))+
 '<small>信道属于座位，换边时只交换选手。静态表预先由 SDK 生成。只有不稳定信道的检出结果可能因种子变化。未收到不等于对方未使用。题卡明文分享，不要填写秘密。</small>'+
 '<div class="tools">'+t.moves.map((m,i)=>'<label class="choice">选项 '+(i+1)+(i===t.moves.length-1?' · 末招':'')+'<input id="m'+i+'" maxlength="16" value="'+esc(m)+'"></label>').join('')+'</div>'+
 '<p>填每轮自己的分数，行是自己，列是对方，双方按同表累计。每格 −99 至 99。</p><table><tr><th>我 / 对方</th>'+t.moves.map((m,i)=>'<th class="m'+i+'"></th>').join('')+'</tr>'+
 t.scores.map((r,i)=>'<tr><th class="m'+i+'"></th>'+r.map((x,j)=>'<td><input id="c'+i+j+'" aria-label="行'+i+'列'+j+'" type="number" value="'+x+'"></td>').join('')+'</tr>').join('')+'</table><div id="preview"></div>'+
 '<div class="tools">'+btn('test','验题')+btn('try','保存并试打','primary')+btn('shareOwn','分享挑战')+btn('submit','提交题目')+'</div><div id="shareArea"></div><small>个人局不进公榜。未下载的草稿会在刷新后丢失。</small></section>';
 const clear=()=>{$('preview').replaceChildren();$('shareArea').replaceChildren()};
 root.oninput=()=>{if($('preview'))clear()};
 for(let i=0;i<t.moves.length;i++){
  const refresh=()=>document.querySelectorAll('.m'+i).forEach(e=>e.textContent=$('m'+i).value);
  $('m'+i).oninput=refresh;refresh()
 }
 $('rounds').onchange=()=>{if(+$('limit').value>+$('rounds').value)$('limit').value=$('rounds').value};
 $('count').onchange=()=>make(draft());
 $('import').onchange=async()=>{try{const f=$('import').files[0];if(!f||f.size>4096)throw Error('仅接受 4 KB 内的挑战 JSON');loadChallenge(await f.text())}catch{say('未能导入，请使用本门户导出的挑战题卡。')}}
}
function draft(){
 const ids=Array.from({length:+$('count').value},(_,i)=>i);
 return {title:$('title').value.trim(),moves:ids.map(i=>$('m'+i)?.value.trim()??'奇袭'),rounds:+$('rounds').value,limit:+$('limit').value,seed:+$('seed').value,route:$('route').value,
 scores:ids.map(i=>ids.map(j=>$('c'+i+j)?.valueAsNumber??0))}
}
function author(){return validate(draft())}
function testAuthor(){
 const t=author();let n=0,draws=0,lo=Infinity,hi=-Infinity;
 function walk(path){
  if(path.length===2*t.rounds){
    const [a,b]=resultAt(t,'own',path);n++;if(a===b)draws++;lo=Math.min(lo,a,b);hi=Math.max(hi,a,b);return
  }
  const [l,r]=viewAt(t,'own',path);
  for(const a of l.legal)for(const b of r.legal)walk(path+String(a)+b)
 }
 walk('');
 $('preview').innerHTML='<p class="tint">合法终局 '+n+' 条，平局 '+draws+' 条，个人分数范围 '+lo+' 至 '+hi+'。路径数不代表概率。</p>'+
 t.scores.map((r,i)=>r.map((a,j)=>esc(t.moves[i])+' × '+esc(t.moves[j])+' → '+a+' : '+t.scores[j][i]).join('<br>')).join('<br>')+(draws===n?'<p class="warn">所有路径都平局，只适合练习。</p>':'')
}
// Only reviewed public fixtures have model receipts. Never accept an uploaded ranking.
function reconstruct(t,index,players,actions){
 if(!Array.isArray(players)||players.length!==2||!players.every(x=>typeof x==='string'&&Object.hasOwn(names,x))||!Array.isArray(actions)||actions.length!==t.rounds)throw Error('记录不完整');
 let path='';
 return actions.map((p,i)=>{
  const views=viewAt(t,index,path);
  if(!Array.isArray(p)||p.length!==2||!p.every((x,j)=>Number.isInteger(x)&&views[j].legal.includes(x)&&(!rules.includes(players[j])||views[j].rule[players[j]]===x)))throw Error('非法轨迹');
  path+=p.join('');return {p,views,n:i+1,s:resultAt(t,index,path)}
 })
}
function verifiedOpen(){
 let w=0,d=0,l=0,tokens=0,calls=0;const rows=[];
 for(const id of PLAN.order){
  const r=OPEN.events[id],ev=SNAP.events[id];
  if(r.revision!==ev.revision||r.revision!==PLAN.events[id].revision||r.games.length!==2||ev.topic.seed!==PLAN.seed||r.usage.length!==ev.topic.rounds*2)throw Error('公开模型记录不完整');
  for(const u of r.usage){if(!Number.isSafeInteger(u.total_tokens)||u.total_tokens<0)throw Error('用量无法核实');calls++;tokens+=u.total_tokens}
  r.games.forEach((g,j)=>{
    if(!equal(g.seats,PLAN.schedule[j]))throw Error('换边顺序不一致');
    const players=g.seats.map(k=>k==='A'?'api':k),history=reconstruct(ev.topic,id,players,g.actions);
    if(!equal(history.map(x=>x.s),g.scores))throw Error('模型赛账不一致');
    const s=history.at(-1).s,win=s[0]===s[1]?null:g.seats[+(s[1]>s[0])];
    if(win!==g.winner)throw Error('胜者不一致');
    if(!win)d++;else if(win==='A')w++;else l++;
    rows.push({id,players,history,s})
  })
 }
 if(calls!==PLAN.max_calls)throw Error('请求记录数不一致');
 return {w,d,l,tokens,calls,rows}
}
function modelBoard(){
 root.replaceChildren();
 const {w,d,l,calls,tokens,rows}=verifiedOpen();
 root.innerHTML='<section class="panel"><span class="mono">OPEN 01 / 真实模型 · 小样赛</span><h2>DeepSeek Flash 对听风</h2>'+
 '<div class="plate"><small>官方端点 · '+esc(PLAN.model)+' · 关闭思考</small><strong class="compact">'+w+' 胜 '+d+' 平 '+l+' 负</strong><small>'+rows.length+' 场 · '+calls+' 次调用 · '+tokens+' tokens</small></div>'+
 '<p class="gap">三道固定题，各换边一次。对手始终是同一个规则：'+esc(help[PLAN.opponent])+'。只说明本组对局，不评价其他模型或总体强弱。</p>'+
 '<table><tr><th>选手</th><th>身份</th><th>胜 / 平 / 负</th><th>积分</th></tr><tr><td>Flash</td><td>真实模型</td><td>'+[w,d,l].join('/')+'</td><td>'+(3*w+d)+'</td></tr><tr><td>听风</td><td>规则</td><td>'+[l,d,w].join('/')+'</td><td>'+(3*l+d)+'</td></tr></table>'+
 '<p>胜 3 平 1 负 0。仅有一款模型参赛。下方按锁定顺序保留所有比赛，左红右蓝。</p>'+
 rows.map((r,i)=>'<div class="strip"><span>'+intro[r.id][0]+'<small class="output">'+r.players.map(k=>k==='api'?'Flash':label(k)).join(' / ')+'</small></span><strong>'+r.s.join(' : ')+'</strong>'+btn('watchOpen','回看','link',i)+'</div>').join('')+
 '<details><summary>赛前锁定与核验</summary><p>种子 21。按主办方原生裁判账复算。公开数据只含合法动作、比分、用量及匿名标识，不含原始对话。可核验对局与积分；无法仅凭静态文件验证远端模型身份。</p><pre>'+esc(PLAN.locked_utc)+'\n计划 SHA-256 '+esc(OPEN.plan_sha256)+'</pre><a href="open-plan.json">赛前计划</a> · <a href="model.json">动作与用量</a> · <a href="source.txt">复算方法</a></details></section>'
}
function inspectPersonal(r){
 const index=r.index;
 if(index!=='own'&&!Object.hasOwn(SNAP.events,index))throw Error('未知题版');
 const t=index==='own'?validate(r.card):SNAP.events[index].topic;
 if(index!=='own'&&r.revision!==SNAP.events[index].revision)throw Error('题版已变化');
 return {t,id:index,history:reconstruct(t,index,r.players,r.actions),players:r.players}
}
let watching=null;
function watch(r,n=0){
 watching=r;
 const t=r.t||SNAP.events[r.id].topic;
 const h=r.history[n],end=n===r.history.length-1;
 const tally=h.s;
 root.innerHTML='<div class="line"><b>'+esc(t.title)+'</b>'+btn('return','返回','link')+'</div>'+
 '<section class="plate gap"><small>'+esc(r.source)+' · 第 '+(n+1)+' / '+r.history.length+' 轮 · 累计分</small><strong>'+tally.join(' : ')+'</strong>'+
 '<div class="line">'+r.players.map((k,i)=>'<b>'+side[i]+' · '+label(k)+'<br>'+esc(t.moves[h.p[i]])+'</b>').join('')+'</div></section>'+
 '<section class="panel gap">'+panelRecord(t,h)+'<div class="tools">'+(n?btn('frame','上一轮','',n-1):'')+(end?btn('rematch','同题挑战','primary'):btn('frame','下一轮','primary',n+1))+'</div></section>';
 root.querySelector('details').open=true
}
function personal(){
 const rec=readLocal();
 root.innerHTML='<section class="panel"><h2>我的战绩</h2><p>本机保留最近 20 场题面和动作，不会自动上榜。模型名称由本机记录，粘贴来源未经验证。回看时按题版重新核分。</p>'+
 (rec.map((r,i)=>{
  try{const a=inspectPersonal(r);return '<div class="strip"><span>'+esc(a.t.title)+'<small class="output">'+a.players.map(label).join(' 对 ')+' · '+esc(String(r.date).slice(0,10))+'</small></span><strong>'+a.history.at(-1).s.join(' : ')+'</strong>'+btn('history','回看','link',i)+'</div>'}
  catch{return '<p>旧摘要或记录不可复核。</p>'}
 }).join('')||'还没有个人对局。')+
 '<div class="tools">'+btn('play','发起对战','primary')+btn('clear','清除战绩')+'</div></section>'
}
function compareLast(m){
 const prev=readLocal().slice(1).find(r=>r.index===m.index&&equal(r.players,[...m.players].reverse())&&
  (m.index==='own'?equal(m.t,r.card):event().revision===r.revision));
 if(!prev)return '';
 try{
 const old=inspectPersonal(prev),score=old.history.at(-1).s.slice().reverse(),now=m.history.at(-1).s;
 const diff=m.history.findIndex((h,i)=>!equal(h.p,old.history[i].p.slice().reverse()));
 return '<p class="tint">按本场选手顺序对齐：上次换边 '+score.join(' : ')+'，本次 '+now.join(' : ')+'。'+(diff<0?'逐轮动作相同。':'第 '+(diff+1)+' 轮首次动作不同。')+'信息权限跟随座位。</p>'
 }catch{return ''}
}
