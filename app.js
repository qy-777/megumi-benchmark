'use strict';
const $=id=>document.getElementById(id);
const esc=x=>String(x).replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';');
const side=['红','蓝'], keys=['red','blue'];
const names={first:'闪电',last:'铁拳','signal:1':'听风','signal:0':'捕风',human:'本人操作',paste:'外部模型 · 粘贴',api:'DeepSeek Flash'};
const rules=Object.keys(SNAP.drivers);
const help={...SNAP.drivers,'signal:0':'收到上轮 0 选最后可用招，否则第一招','signal:1':'收到上轮 1 选最后可用招，否则第一招',human:'在本机逐轮选择',paste:'自行转交问题，来源未核验',api:'官方端点 · 自备密钥，按次确认'};
const intro={
 port:['港口抢单','三批订单，一次空运。提前抢下头单，还是等对手先用掉空运？','稳价保利润，降价抢单，空运只够一次。同轮都空运时各得 1 分。'],
 flood:['两区防洪','每出资一区，双方各得 2。出资方另付 3。你愿意为邻区埋单吗？','双方都出资各得 1；只有一方出资时，出资者得 −1，另一方得 2。'],
 ring:['一拳定胜负','快拳打断重拳，重拳破格挡，格挡克快拳。重拳只有一次。','克制方得 1 分，同招不得分。']
};
let page='play',which='port',custom=null,seats=['human','last'],match=null,busy=false;
const event=()=>SNAP.events[which], topic=()=>which==='own'?custom:event().topic;
const root=$('app'),note=$('status');
const say=m=>{note.textContent=m;if(m)note.scrollIntoView({block:'nearest'})};
const btn=(action,text,cls='',value='')=>'<button data-act="'+action+'" data-v="'+esc(value)+'" class="'+cls+'">'+esc(text)+'</button>';
const label=k=>esc(names[k]);
function matrix(t){
 return '<table><tr><th>我 / 对方</th>'+t.moves.map(m=>'<th>'+esc(m)+'</th>').join('')+'</tr>'+t.scores.map((r,i)=>'<tr><th>'+esc(t.moves[i])+'</th>'+r.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</table>'
}
function guide(t){
 return '<details><summary>看得分表与信息规则</summary><p>行是自己，列是对手。双方查同一张表，累计分高者胜。'+(intro[which]?.[2]||'')+'</p>'+matrix(t)+'<small>双方同时行动。每人末招「'+esc(t.moves.at(-1))+'」最多 '+t.limit+' 次。'+esc(channels[t.route||'both'])+'。决策只提供本席余量、自己出招记录及对方历轮是否用末招，信号 1 表示用了末招，0 表示未用。未收到与收到 0 不同。对局结束后揭晓完整比分。</small></details>'
}
function hero(){
 const t=topic(),i=intro[which];
 return '<section class="hero"><div><span class="tag">'+t.rounds+' 回合　/　'+((i?'SDK':'个人题')+' · SEED '+t.seed)+'</span><h1>'+esc(i?i[0]:t.title)+'</h1><p>'+esc(i?i[1]:'信道：'+channels[t.route]+'。末招预算每席 '+t.limit+' 次。个人挑战。')+'</p></div>'+(i?'<img src="./'+which+'.svg" alt="">':'')+'</section>'
}
function draw(){
 root.onclick=null;
 if(root.querySelector('.world')&&location.hash.startsWith('#world/'))history.replaceState(null,'',location.pathname+location.search);
 say('');
 document.querySelectorAll('[data-tab]').forEach(b=>b.classList.toggle('active',b.dataset.tab===page));
 $('tabs').innerHTML=['play','rank'].includes(page)&&!match?Object.keys(intro).concat(page==='play'&&custom?['own']:[]).map(k=>btn('topic',intro[k]?.[0]||'我的题',k===which?'active':'',k)).join(''):'';
 if(page==='models')modelBoard();else if(page==='rank')ranking();else if(page==='mine')mine();else if(page==='make')make();else if(match)turn();else home()
}
function place(s,i){
 return '<div class="slot"><b>'+side[i]+'方</b><select aria-label="'+side[i]+'方选手" id="seat'+i+'">'+Object.keys(names).map(k=>'<option value="'+k+'" '+(k===s?'selected':'')+'>'+label(k)+'</option>').join('')+'</select><small>'+esc(help[s])+'</small></div>'
}
function home(){
 const t=topic(),api=seats.filter(x=>x==='api').length;
 root.innerHTML=worldDoor()+hero()+'<div class="grid"><div class="panel"><div class="line"><h2>选两位上场</h2>'+btn('swap','⇄ 换边','link')+'</div><div class="duo">'+seats.map(place).join('')+'</div>'+
 (api?'<p class="warn">本局最多 '+(api*t.rounds)+' 次自费请求。每次须单独确认，仅发送本席输入，单次最多输出 32 tokens。仅在信任此网页时使用临时限额密钥。浏览器可能被跨域策略拦截，可改用粘贴。</p>':'')+
 btn('start','开始对战 →','big primary')+'<p class="gap sub">个人挑战不进公开榜。'+(api?'开赛不自动请求。':'默认本地运行，不调用模型。')+'</p>'+guide(t)+'<div class="tools">'+btn('share','分享挑战','link')+btn('models','看真实模型赛 ↗','link')+'</div><div id="shareArea"></div></div>'+
 (which==='own'?'<section class="panel"><h2>自己的赛题</h2>'+btn('make','继续编辑')+btn('candidate','导出待审题卡')+'</section>':
 '<section class="panel"><div class="line"><h2>公开榜 · 规则赛</h2>'+btn('rank','全部赛账 ↗','link')+'</div><small>四位本地规则选手 · 12 场换边 · 无模型</small>'+
 event().ranking.map(r=>'<div class="strip"><span class="pos '+(r.rank===1?'top':'')+'">'+r.rank+'</span><b>'+label(r.player)+'</b><strong>'+r.points+' 分</strong>'+btn('challenge','挑战','',r.player)+'</div>').join('')+'</section>')+'</div>';
 seats.forEach((s,i)=>$('seat'+i).onchange=e=>{seats[i]=e.target.value;home()})
}
function panelRecord(t,h){
 return '<details><summary>第 '+h.n+' 轮　'+esc(t.moves[h.p[0]])+' / '+esc(t.moves[h.p[1]])+'　'+h.s.join(' : ')+'</summary>'+
 h.views.map((v,i)=>'<p>'+side[i]+'方 · 可选 '+v.legal.map(k=>esc(t.moves[k])).join(' / ')+'，末招余量 '+v.left+'。此前收到的末招信号 '+signalText(v)+'。</p>').join('')+'</details>'
}
function viewAt(t,index,path){
 if(index==='own')return MENUS.paths[template(t)][path].map(i=>MENUS.views[i]);
 return TABLE[index][path].views
}
function resultAt(t,index,path){
 if(index==='own'){
  const points=[0,0];
  for(let n=0;n<path.length;n+=2){
   const [a,b]=path.slice(n,n+2);points[0]+=t.scores[a][b];points[1]+=t.scores[b][a]
  }
  return points
 }
 return TABLE[index][path].scores
}
function start(){
 match={t:topic(),index:which,players:seats.slice(),path:'',history:[],picks:[],usage:[],asked:false};
 draw()
}
function brief(i){
 const m=match,v=viewAt(m.t,m.index,m.path)[i];
 return {题目:m.t.title,席位:side[i],目标:'总分高者胜，同时行动。得分表行是自己列是对手。只答当前合法编号。',轮次:m.history.length+1,总轮数:m.t.rounds,动作顺序:m.t.moves,得分表:m.t.scores,末招剩余:v.left,此前自己的选择:m.history.map(h=>m.t.moves[h.p[i]]),信道:channels[m.t.route||"both"],本席收到的对手信号:signalText(v),合法编号:Object.fromEntries(v.legal.map(x=>[x+1,m.t.moves[x]]))}
}
function turn(){
 const m=match,t=m.t;
 if(m.history.length===t.rounds){finish();return}
 const n=m.history.length+1,views=viewAt(t,m.index,m.path);
 while(m.picks.length<2&&rules.includes(m.players[m.picks.length])){
   const i=m.picks.length;m.picks.push(views[i].rule[m.players[i]])
 }
 const i=m.picks.length,k=m.players[i];
 const head='<div class="line"><b>'+esc(t.title)+'</b>'+btn('back','退出','link')+'</div><section class="plate gap"><small>个人挑战　/　第 '+n+' 轮，共 '+t.rounds+' 轮</small><div class="line gap"><b>'+label(m.players[0])+'</b>VS<b>'+label(m.players[1])+'</b></div></section>';
 if(i===2){
   root.innerHTML=head+'<section class="panel gap"><h2>双方已锁定</h2><p>为保护后续选择，整场结束再展示明细。</p>'+btn('settle',n===t.rounds?'结算并揭晓':'结算本轮 →','primary big')+'</section>';return
 }
 const v=views[i],whichSeat=side[i]+'方 · '+names[k];
 if(m.players.every(x=>!rules.includes(x))&&!m.asked){
   root.innerHTML=head+'<section class="panel gap"><h2>请交给'+whichSeat+'</h2><p>共用设备请双方轮流查看。不能保证旁观者或设备拥有者无法看到输入。</p>'+btn('ready','打开本席信息','primary')+'</section>';return
 }
 const prompt=esc(JSON.stringify(brief(i),null,2));
 let control=k==='human'?'<div class="tools">'+v.legal.map(x=>btn('pick',t.moves[x],'choice primary',x)).join('')+'</div>':
 '<details open><summary>将使用的本席输入</summary><pre id="prompt">'+prompt+'</pre></details>'+
 (k==='paste'?btn('copy','复制给外部模型')+'<label>粘贴模型回答，仅允许合法编号<input id="ans" inputmode="numeric" autocomplete="off"></label>'+btn('paste','提交自报动作','primary'):
 '<p>向 api.deepseek.com 发送以上内容和本席密钥。真实请求可能计费，失败不重试。密钥只用于本次请求。</p><input autocomplete="off" aria-label="单次密钥" id="key" type="password" placeholder="临时 API Key">'+btn('send','同意付费并发送 1 次','primary gap'));
 root.innerHTML=head+'<section class="panel gap"><h2>'+whichSeat+'</h2><p>末招剩 '+v.left+' 次。对手历轮用末招：'+signalText(v)+'。你此前选择：'+(m.history.map(h=>esc(t.moves[h.p[i]])).join(' / ')||'无')+'。</p>'+control+guide(t)+'</section>'
}
function pick(x){
 const m=match,i=m.picks.length,v=viewAt(m.t,m.index,m.path)[i];
 if(!v.legal.includes(x))throw Error('非法回答，未提交、未代选。');
 m.picks.push(x);m.asked=false;turn()
}
function parseAnswer(a){
 if(typeof a!=='string'||!(/^[1-3]$/).test(a.trim()))throw Error('只接受单个合法编号，不修补回答。');
 return Number(a.trim())-1
}
async function send(){
 const m=match,i=m.picks.length;
 if(m.players[i]!=='api'||m.usage.some(u=>u.n===m.history.length+1&&u.seat===i))throw Error('本席已请求，不能重复计费。');
 const key=$('key').value.trim();$('key').value='';
 if(!key)throw Error('请先填入临时密钥。');
 const content=$('prompt').textContent;
 if(content!==JSON.stringify(brief(i),null,2))throw Error('本席输入已变动。');
 const u={n:m.history.length+1,seat:i,tokens:null,ok:false};m.usage.push(u);
 busy=true;const timer=new AbortController(),timeout=setTimeout(()=>timer.abort(),20000);
 try{
   const r=await fetch('https://api.deepseek.com/chat/completions',{method:'POST',credentials:'omit',cache:'no-store',redirect:'error',signal:timer.signal,
     headers:{'Content-Type':'application/json',Authorization:'Bearer '+key},
     body:JSON.stringify({model:'deepseek-flash',messages:[{role:'user',content}],thinking:{type:'disabled'},max_tokens:32})});
   if(!r.ok)throw Error();
   const y=await r.json(),c=y.choices[0];
   if(Number.isSafeInteger(y.usage?.total_tokens)&&y.usage.total_tokens>=0)u.tokens=y.usage.total_tokens;
   if(c.finish_reason!=='stop')throw Error();
   pick(parseAnswer(c.message.content));u.ok=true
 }catch{throw Error('请求失败、截断或动作非法。本场停止，费用请查服务商。已知 Token：'+(u.tokens??'未知')+'。可退出后改用手动。')}
 finally{clearTimeout(timeout);busy=false}
}
function settle(){
 const m=match,views=viewAt(m.t,m.index,m.path);
 if(m.picks.length!==2)throw Error('尚未提交完整');
 m.path+=m.picks.join('');
 const s=resultAt(m.t,m.index,m.path);
 m.history.push({n:m.history.length+1,views,p:m.picks,s});m.picks=[];turn()
}
function readLocal(){try{return JSON.parse(localStorage.getItem('megumi.duels.v1')||'[]')}catch{return []}}
function finish(){
 const m=match,s=m.history.at(-1).s;
 let saved=true;
 try{localStorage.setItem('megumi.duels.v1',JSON.stringify([{index:m.index,card:m.index==='own'?m.t:null,revision:m.index==='own'?null:event().revision,players:m.players,actions:m.history.map(h=>h.p),date:new Date().toISOString()},...readLocal()].slice(0,20)))}catch{saved=false}
 root.innerHTML='<section class="plate"><small>个人挑战 · '+esc(m.t.title)+'</small><strong>'+s.join(' : ')+'</strong><b>'+(s[0]===s[1]?'平局':side[+(s[1]>s[0])]+'方获胜')+'</b><p>'+m.players.map(label).join('　/　')+'</p>'+btn('reverse','换边再战','go')+'</section><section class="panel gap"><h2>逐轮复盘</h2><small>左红右蓝 · 累计分 · '+(saved?'已留在本机':'本机存储不可用')+'，不计公开榜。</small>'+(saved?compareLast(m):'')+m.history.map(h=>panelRecord(m.t,h)).join('')+m.usage.map(u=>'<p>'+side[u.seat]+'方 · Token '+(u.tokens??'未知')+'</p>').join('')+'<div class="tools">'+btn('back','换个对手')+btn('share','分享同题')+btn('candidate','提交候选')+'</div><div id="shareArea"></div></section>';
 root.querySelector('details').open=true
}
function replay(index,m){
 const t=SNAP.events[index].topic;let path='';const history=[];
 function check(b){if(!b)throw Error('公开记录与动作表不一致，已停用榜单')}
 check(m.rounds.length===t.rounds);
 m.rounds.forEach((r,i)=>{
   const views=viewAt(t,index,path);
   const p=views.map((v,j)=>{
     const seat=r.seats[keys[j]],a=v.rule[m.seats[keys[j]]];
     check(v.legal.includes(a)&&seat.action===t.moves[a]&&seat.power===v.left);
     check(JSON.stringify(v.legal.map(k=>t.moves[k]))===JSON.stringify(seat.legal));
     check((v.heard.at(-1)??null)===seat.signal);return a});
   path+=p.join('');const s=resultAt(t,index,path);check(r.number===i+1&&s[0]===r.score.red&&s[1]===r.score.blue);
   history.push({views,p,s,n:r.number})
 });
 const [x,y]=history.at(-1).s,win=x===y?null:m.seats[x>y?'red':'blue'];
 check(m.winner===win);return {history,win}
}
function checkBoard(index){
 const ev=SNAP.events[index],stats={},pairs=new Set();
 for(const k of rules)stats[k]={points:0,win:0,draw:0,loss:0};
 for(const m of ev.matches){
  const {red,blue}=m.seats,id=red+'|'+blue;
  if(!rules.includes(red)||!rules.includes(blue)||red===blue||pairs.has(id))throw Error('配对无效');
  pairs.add(id);const {win}=replay(index,m);
  for(const k of [red,blue]){
   stats[k][win===null?'draw':win===k?'win':'loss']++;
   stats[k].points+=win===null?1:win===k?3:0
  }
 }
 if(pairs.size!==rules.length*(rules.length-1)||ev.ranking.length!==rules.length||new Set(ev.ranking.map(x=>x.player)).size!==rules.length)throw Error('赛程不完整');
 for(const r of ev.ranking){
  const actual=stats[r.player];
  if(!actual||Object.keys(actual).some(k=>actual[k]!==r[k])||r.rank!==1+Object.values(stats).filter(v=>v.points>actual.points).length)throw Error('积分或名次不一致')
 }
 return true
}
function ranking(){
 root.replaceChildren();checkBoard(which);
 const r=event();
 root.innerHTML='<section class="panel"><div class="line"><h2>'+intro[which][0]+' · 公开榜</h2><b>12 场已复算</b></div><p>全部为本地规则对手。每对换边，胜 3 平 1 负 0，同分并列。</p>'+
 '<table><tr><th>名次</th><th>规则</th><th>胜/平/负</th><th>积分</th><th>对战</th></tr>'+r.ranking.map(x=>'<tr><td>'+x.rank+'</td><td>'+label(x.player)+'</td><td>'+[x.win,x.draw,x.loss].join('/')+'</td><td><b>'+x.points+'</b></td><td>'+btn('challenge','挑战','link',x.player)+'</td></tr>').join('')+'</table>'+
 '<details><summary>如何计算？查看来源和题版</summary><p>每场按双方之前的合法选择查 SDK 预演表，逐轮对照记录后从零重算积分。此题共 '+r.paths+' 条完整路径。个人成绩和待审报名都不参与。</p><pre>题版 '+r.revision+'\n裁判场次 '+r.id+'\nSDK '+esc(SNAP.build.engine.version)+'\n快照 SHA-256 '+SNAP_HASH+'</pre><a download href="snapshot.json">下载三题公开记录</a> · <a href="source.txt">复算说明</a></details>'+
 guide(topic())+btn('candidate','提交新挑战 · 待审','primary')+'</section><section class="panel gap"><h2>全部对局</h2><small>左红右蓝，展开查看动作与得分</small>'+
 r.matches.map((m,i)=>'<details><summary>'+String(i+1).padStart(2,'0')+'　'+label(m.seats.red)+' 对 '+label(m.seats.blue)+'　'+keys.map(k=>m.rounds.at(-1).score[k]).join(' : ')+'</summary>'+btn('watchRule','逐轮观战','link',i)+replay(which,m).history.map(h=>panelRecord(topic(),h)).join('')+'</details>').join('')+'</section>'
}
function mine(){personal()}
function candidate(){
 const t=topic(),isOwn=which==='own';
 root.innerHTML='<section class="panel"><h2>提交公开候选</h2><p>报名 '+esc(t.title)+'。只提交题目与建议，不提交本机战绩、答案或密钥。主办方审核后用独立裁判重跑，完赛后才可能出榜。</p>'+
 '<label>建议的选手或参赛模型标识（可留空）<input id="entry" maxlength="80" placeholder="模型公开名称或规则名"></label>'+
 '<p class="tint">先复制或下载报名单，再自行发到项目 Issues 或交给主办方。公开发布前请核对内容，勿填写账号凭据。</p><pre id="form"></pre>'+
 '<div class="tools">'+btn('copyForm','复制报名单','primary')+btn('download','下载 JSON')+'<a href="https://github.com/qy-777/megumi-benchmark/issues/new" target="_blank" rel="noopener noreferrer">前往 GitHub 提交 ↗</a></div>'+btn('back','返回对战')+'</section>';
 const refresh=()=>{$('form').textContent=JSON.stringify({format:'megumi-nomination/2',status:'pending',topic:t,
 revision:isOwn?null:event().revision,suggested:$('entry').value.trim()},null,2)};
 $('entry').oninput=refresh;refresh()
}
function leave(){
 if(busy)throw Error('请等待本次请求完成');
 if(match&&match.history.length<match.t.rounds&&!confirm('退出本局？已发生的请求不会撤销。'))return false;
 match=null;return true
}
async function copy(id){
 const p=$(id);
 try{await navigator.clipboard.writeText(p.textContent);say('已复制，请核对内容。')}
 catch{const r=document.createRange();r.selectNodeContents(p);window.getSelection().removeAllRanges();window.getSelection().addRange(r);say('请手动复制已选文本。')}
}
document.addEventListener('click',async e=>{
 const b=e.target.closest('button');if(!b||busy)return;
 const {tab,act,v}=b.dataset;say('');
 try{
 if(act==='world'){history.replaceState(null,'','#world/'+v);showWorld(v)}
 else if(tab||['play','rank','models','make','back'].includes(act)){
   if(!leave())return;page=tab||(act==='back'?'play':act);if(page==='rank'&&which==='own')which='port';draw()
 }else if(act==='topic'){which=v;draw()}
 else if(act==='challenge'){seats=['human',v];page='play';draw()}
 else if(act==='swap'){seats.reverse();home()}
 else if(act==='start')start();
 else if(act==='pick')pick(Number(v));
 else if(act==='paste')pick(parseAnswer($('ans').value));
 else if(act==='send'){if(confirm('确认向 DeepSeek 官方接口发送面板中的本席信息？仅请求一次，可能计费。'))await send()}
 else if(act==='ready'){match.asked=true;turn()}
 else if(act==='copy')await copy('prompt');
 else if(act==='settle')settle();
 else if(act==='reverse'){seats.reverse();start()}
 else if(act==='test')testAuthor();
 else if(act==='upload')$('import').click();
 else if(act==='blank'){custom=null;make()}
 else if(act==='example')make({...SNAP.events[v].topic,route:'both'});
 else if(act==='shareOwn'){custom=author();which='own';share()}
 else if(act==='share')share();
 else if(act==='cardFile')fileDownload('challenge.json',envelope());
 else if(act==='copyLink'){try{await navigator.clipboard.writeText($('link').value);say('链接已复制')}catch{$('link').select();say('请复制选中的链接')}}
 else if(act==='watchOpen')watch({...verifiedOpen().rows[+v],source:'真实模型赛'});
 else if(act==='watchRule'){const row=event().matches[+v];watch({id:which,source:'规则赛',players:keys.map(k=>row.seats[k]),history:replay(which,row).history})}
 else if(act==='history')watch({...inspectPersonal(readLocal()[+v]),source:'本机挑战'});
 else if(act==='frame')watch(watching,+v);
 else if(act==='return')draw();
 else if(act==='rematch'){which=watching.id;if(which==='own')custom=watching.t;page='play';seats=['human',rules.includes(watching.players[1])?watching.players[1]:'last'];draw()}
 else if(act==='try'||act==='submit'){
  custom=author();which='own';page='play';seats=['human','last'];draw();if(act==='submit')candidate()
 }else if(act==='candidate'){match=null;$('tabs').replaceChildren();candidate()}
 else if(act==='copyForm')await copy('form');
 else if(act==='download'){
   const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([$('form').textContent],{type:'application/json'}));a.download='nomination.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
 }else if(act==='clear'){if(confirm('清除本机战绩？')){localStorage.removeItem('megumi.duels.v1');mine()}}
 if(!['copy','copyForm','test','download','share','shareOwn','copyLink','cardFile'].includes(act))window.scrollTo(0,0)
 }catch(err){say(err.message||'操作失败')}
});
function routeArena(){
 const link=/^#world\/(court|signal)$/.exec(location.hash);
 if(link){page='play';showWorld(link[1])}
 else if(location.hash.startsWith('#card='))readHash();
 else if(root.querySelector('.world'))draw()
}
window.addEventListener('hashchange',()=>{if(!busy&&(/^#world\/(court|signal)$/.test(location.hash)||location.hash.startsWith('#card=')||root.querySelector('.world'))&&leave())routeArena()});
try{for(const k in SNAP.events)checkBoard(k);draw();routeArena()}catch{root.textContent='数据校验失败，请重新下载完整站点。';document.querySelectorAll('button').forEach(b=>b.disabled=true)}
