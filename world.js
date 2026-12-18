'use strict';
function worldDoor(){
 return '<section class="theatre"><div><small>多人剧场　/　公开规则预演</small><h2>两封银票，先救河堤还是军心？</h2></div><div>'+btn('world','▶ 看五人朝局','watch','court')+btn('world','四人片场 →','','signal')+'</div></section>'
}
function showWorld(key){
 const d=SCENES[key],roles=Object.keys(d.roles),variants=['作者原局','只换首席','双席挑战','互换策略'];
 let seed=17,i=0,n='r0',t=0;
 $('tabs').innerHTML='';
 function display(){
  const expand=g=>({...g,steps:g.steps.map(row=>Object.fromEntries(roles.map(r=>[r,d.pool[row[r]]])))});
  const games=d.conditions[seed],game=expand(games[i]),base=expand(games[0]),f=game.steps[t],x=f[n],before=t?game.steps[t-1][n].after:game.initial[n],a=x.after;
  const role=r=>esc(d.roles[r]),policy=r=>esc(d.policies[game.players[r]]);
  const goals=z=>z.goals.map(([title,v,target])=>esc(title)+' '+v+'/'+target).join('　')||'未设目标';
  const action=z=>z.actions.map(esc).join(' ＋ ')||'未行动';
  const heard=z=>z.received.map(([sender,msg])=>role(sender)+' › '+esc(msg)).join('<br>')||'无新信号';
  const chips=(rows,s)=>Object.entries(rows).map(([k,v])=>'<span>'+esc(s?.[k]||k)+' '+v+'</span>').join('');
  const controls=(items,sel,attr)=>items.map(([id,label])=>'<button data-'+attr+'="'+id+'" aria-pressed="'+(sel===id)+'">'+esc(label)+'</button>').join('');
  const delta=game.steps.findIndex((row,j)=>roles.some(r=>action(row[r])!==action(base.steps[j][r])));
  const diff=roles.filter(r=>action(f[r])!==action(base.steps[t][r]));
  const final=game.steps.at(-1),total=game.steps.length;
  const sample=Array.from({length:8},(_,j)=>d.conditions[j]);
  const end=(g,r)=>d.pool[g.steps.at(-1)[r]].after;
  const wins=(j,r)=>sample.filter(gs=>end(gs[j],r).met).length;
  const cost=(j,r,k)=>sample.reduce((sum,gs)=>sum+gs[j].steps.reduce((q,s)=>q+d.pool[s[r]].cost[k],0),0);
  const summary=j=>{
   const targets=end(sample[0][j],n).goals.map(([name],idx)=>{
    const hits=sample.filter(gs=>{const [,v,target]=end(gs[j],n).goals[idx];return v>=target}).length;
    return esc(name)+' '+hits+'/8'
   });
   const spent=Object.keys(x.cost).map(k=>esc(d.resources[k]||k)+' '+cost(j,n,k)).join(' · ');
   return '<div class="row"><b>'+variants[j]+'</b><div>'+targets.join(' · ')+'<br><small>合计 '+spent+'</small></div><strong>'+wins(j,n)+'/8</strong></div>'
  };
  const changes=roles.map(r=>[r,wins(0,r),wins(i,r)]).filter(([,b,c])=>b!==c);
  const head=changes.map(([r,b,c])=>role(r)+' '+b+'→'+c).join('，')||'各席达标次数不变';
  const first=delta>=0?roles.find(r=>action(game.steps[delta][r])!==action(base.steps[delta][r])):null;
  root.innerHTML=`<article class="world">
   <div class="line"><small>SDK rc14 · 规则预跑 · 种子 ${seed}</small>${btn('back','返回对战','link')}</div>
   <h1>${esc(d.title)}</h1><p>${esc(d.intro)}</p>
   <div class="choose">${controls(variants.map((v,j)=>[j,v]),i,'cast')}</div>
   <small>${roles.slice(0,2).map(r=>role(r)+' · '+policy(r)).join('　')}　其余沿用作者规则</small>
   <div class="seedset">${controls([...sample.keys(),17].map(j=>[j,j===17?'原种 17':String(j)]),seed,'seed')}</div>
   <div class="impact">${i?'<b>8 组达标次数 · '+head+'</b><br>'+(first?'本局第 '+(delta+1)+' 步，'+role(first)+'从「'+action(base.steps[delta][first])+'」改成「'+action(game.steps[delta][first])+'」':'本局行动不变'):'只换首席，'+role('r0')+'达标 '+wins(0,'r0')+'→'+wins(1,'r0')+' 局，累计'+esc(d.resources.energy)+' '+cost(0,'r0','energy')+'→'+cost(1,'r0','energy')+'（8 组）'}</div>
   <div class="scrub"><button data-step="${t-1}" ${t?'':'disabled'}>上一步</button>
   <b>第 ${1+Math.floor(t/d.phases.length)} ${esc(d.cycle)} · ${esc(d.phases[t%d.phases.length])}　${t+1}/${total}</b>
   <button data-step="${t+1}" ${t+1===total?'disabled':''}>下一步</button></div>
   <div class="timeline">${game.steps.map((_,j)=>'<button aria-label="第 '+(j+1)+' 步" data-step="'+j+'" aria-pressed="'+(t===j)+'"></button>').join('')}</div>
   <div class="choose">${controls(Object.entries(d.roles),n,'seatview')}</div>
   <section class="panel lens"><small>${role(n)} · 本席视角　${esc(before.place)} → ${esc(a.place)}</small>
   <p>行动前收到　${heard(before)}</p><h2>${action(x)}</h2>
   <div class="chips">实耗 ${chips(x.cost,d.resources)}</div><div class="chips">余量 ${chips(a.budget,d.resources)}</div>
   <p>结算后收到　${heard(a)}</p>
   <b>${goals(a)}</b><div class="chips">${chips(a.meters)}</div></section>
   <details class="paired"><summary>${role(n)} · 8 组达标与实耗对照</summary>
   <p>固定种子 0–7，四种阵容逐一配对。原种 17 仅复核，未计入。右列为全部目标达标局数，下方为八局累计实耗。原局的 8 组中，按全席逐步展示记录去重有 ${new Set(sample.map(gs=>JSON.stringify(gs[0].steps))).size} 种轨迹。</p>
   ${variants.map((_,j)=>summary(j)).join('')}
   <p>各席达成自身全部目标的局数</p>
   ${roles.map(r=>'<div class="row"><b>'+role(r)+'</b><span>'+variants.map((label,j)=>label+' '+wins(j,r)+'/8').join('　')+'</span></div>').join('')}
   </details>
   <h2>本步全场 · 赛后揭晓</h2>
   ${roles.map(r=>'<div class="row"><b>'+role(r)+'</b><div>'+action(f[r])+(diff.includes(r)?'<br><small>原局 '+action(base.steps[t][r])+'</small>':'')+'</div></div>').join('')}
   ${i?(delta<0?'各步行动均与原局相同':'<button class="link" data-step="'+delta+'">跳到首次行动分歧 · 第 '+(delta+1)+' 步 →</button>'):''}
   <h2>终局 · 分目标验收</h2><small>每席按自己的目标逐项检查，全部达到才达标。不同席位不合并排名。</small>
   ${roles.map(r=>{const z=final[r].after;return '<div class="row"><b>'+role(r)+'</b><div>'+goals(z)+(i?'<br><small>原局 '+goals(base.steps.at(-1)[r].after)+'</small>':'')+'</div><strong>'+({true:'达标',false:'未达',null:'—'})[z.met]+'</strong></div>'}).join('')}
   <details><summary>规则、数据来源与复核指纹</summary>
   <p>公开合成题，展示各席授权投影摘录。切视角仅限赛后观看。收到信号不代表行动成功。没有模型调用，不进入双席榜。</p>
   <p>优先应允按完成、同意、请求、办事、移动选首个合法单动作。优先办事改为办事、请求、完成、同意、移动。无匹配则等待。互换仅调换这两套策略，角色权限、资源和目标不变。</p>
   <a href="https://github.com/qy-777/megumi-worlds/blob/${d.revision}/worlds/${key}.json">项目原文</a> · <a href="source.txt">离线复核</a>
   <p>项目 SHA-256　${d.project}</p><p>SDK wheel　${d.engine.wheel_sha256}</p><p>本局 V4　${game.fingerprint}</p></details></article>`;
 }
 root.onclick=e=>{
  const b=e.target.closest('button');if(!b)return;
  if(!b.closest('.world')||b.dataset.act){root.onclick=null;return}
  e.stopPropagation();
  if(b.dataset.cast!==undefined)i=Number(b.dataset.cast);
  else if(b.dataset.seed!==undefined)seed=Number(b.dataset.seed);
  else if(b.dataset.seatview)n=b.dataset.seatview;
  else if(b.dataset.step!==undefined)t=Number(b.dataset.step);
  else return;
  display()
 };
 display();window.scrollTo(0,0)
}
