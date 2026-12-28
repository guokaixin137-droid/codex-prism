'use strict';
(() => {
  const el = id => document.getElementById(id);
  const cv = document.querySelector('canvas');
  const dates = el('dates');
  const scene = createPrism(cv, dates);
  const buttons = [...document.querySelectorAll('[data-scope]')];
  const tips = {chats:'拖动模拟倾斜，松开回正',tokens:'左右拖住逐日查看',quota:'拖动查看重置倒计时'};
  let scope = 'chats', version = 0, timer;
  let page = 0, home = null, result = null, resultTimer, seatTimer, lastNotice = 0;
  let feedbackTimer;
  let tokens = null, selected = 6, hover = -1;
  let quota = null, browsing = -1, direction = 0, candidate = 0, lastStep = 0;
  let stepTimer, settleTimer, returnTimer;
  function put(id, s) {
    if (el(id).textContent !== s) el(id).textContent = s;
  }
  function showActions(tasks) {
    const list = el('actions');
    const labels = tasks.map(t=>(t.recent?'刚刚':'')+prismAction(t).label);
    const summary = labels.join('，');
    const key = tasks.map((t,i)=>t.slot+'-'+t.color+'-'+labels[i]).join('|');
    if (list.dataset.key === key) return summary;
    list.dataset.key = key;
    list.dataset.summary = summary;
    list.replaceChildren();
    for (const task of tasks) {
      const mark=prismAction(task);
      const row = document.createElement('span');
      row.setAttribute('role','listitem');
      row.style.setProperty('--tint',prismChatColors[task.color]);
      const position=document.createElement('i');
      position.textContent=prismPosition[task.slot];
      row.append(position);
      const icon = document.createElementNS('http://www.w3.org/2000/svg','svg');
      icon.setAttribute('viewBox','-18 -18 36 36');
      icon.setAttribute('aria-hidden','true');
      if(task.state==='waiting')icon.style.stroke=prismChatColors[2];
      if(task.unread)icon.style.stroke=mark.color;
      for (const path of mark.paths) {
        const line = document.createElementNS(icon.namespaceURI,'polyline');
        line.setAttribute('points',path.map(([x,y])=>x+','+y).join(' '));
        icon.append(line);
      }
      row.append(icon);
      if (task.recent) {
        const past = document.createElement('i');
        past.textContent = '刚刚';
        row.append(past);
      }
      row.append(mark.label);
      list.append(row);
    }
    return summary;
  }
  function dismiss() {
    clearTimeout(resultTimer);
    clearTimeout(seatTimer);
    result = null;
  }
  function resetHome() {
    dismiss();
    home = null; page = 0;
  }
  function clear(reason,data) {
    const waiting=data?.waiting===true;
    resetHome();
    stopTilt(false);
    el('group').hidden = dates.hidden = true;
    showActions([]);
    tokens = quota = null;
    if(scope==='tokens') scene.setTokens(null);
    else if(scope==='quota') scene.setQuota(null);
    else scene.update([],0);
    scene.setWaiting(scope!=='chats'&&waiting,data?.waitSlot,data?.waitColor);
    cv.style.opacity = waiting?'1':scope==='tokens'?'.75':'.28';
    cv.setAttribute('aria-label',reason+(waiting?'，有会话等你答复':''));
    el('health').classList.remove('ok');
    put('health', '等待本机数据');
    put('count','—');
    put('state',reason);
    put('note',scope==='tokens'?'近 7 天包含今天，按北京时间统计。':
      scope==='quota'?'仅显示 Codex 最近记录的额度。':'显示工作中、等你答复和已完成未读的会话。');
  }
  function formatTime(value) {
    const d = new Date(value);
    if (!value || !Number.isFinite(d.valueOf())) return '';
    const parts = Object.fromEntries(chinaStamp.formatToParts(d).map(p=>[p.type,p.value]));
    return parts.month+' 月 '+parts.day+' 日 '+parts.hour+':'+parts.minute;
  }
  function showQuota(data) {
    if (!data.ok || !Array.isArray(data.windows)) return clear(data.error || '额度暂不可用',data);
    const w=data.windows.find(w=>w.windowMinutes===10080);
    const valid=w?.status==='observed' && Number.isFinite(w.remainingPercent);
    const stale=data.status==='stale';
    const count='本周剩余 '+(valid?w.remainingPercent+'%':'—');
    const reset=valid?formatTime(w.resetsAt):'';
    const state=valid?(reset?reset+' 重置':'重置时间未知'):w?.status==='awaiting_reset_refresh'?'等待更新':'暂无数据';
    quota={until:reset?Date.parse(w.resetsAt):NaN,state,
      label:count+(stale?'，上次记录':'')+(data.waiting?'，有会话等你答复':'')};
    scene.setQuota(valid?w.remainingPercent:null,reset);
    scene.setWaiting(data.waiting===true,data.waitSlot,data.waitColor);
    cv.style.opacity='1';
    el('health').classList.toggle('ok',!stale);
    put('health',stale?'上次记录 · 超过 5 分钟':'本机额度记录');
    put('count',count);
    put('note',valid?'上次更新 '+formatTime(data.observedAt)+(stale?'，当前额度可能已变化。':'')+
      (reset?' · 拖动查看重置倒计时':''):'等待 Codex 更新本周额度。');
    inspectQuota();
  }
  function inspectQuota(){
    clearTimeout(stepTimer);
    let remaining='';
    if(direction&&Number.isFinite(quota.until)){
      const ms=quota.until-Date.now(),s=Math.max(0,Math.ceil(ms/1000));
      const m=Math.floor(s/60),h=Math.floor(m/60);
      const two=n=>String(n).padStart(2,'0');
      remaining=h>=24?Math.floor(h/24)+'D '+two(h%24)+'H':h?h+'H '+two(m%60)+'M':
        m+'M '+two(s%60)+'S';
      if(ms>0&&candidate)stepTimer=setTimeout(inspectQuota,ms%1000||1000);
    }
    scene.setCountdown(remaining);
    const state=remaining?'距重置 '+remaining:quota.state;
    put('state',state);
    cv.setAttribute('aria-label',quota.label+'，'+state);
  }
  const dayButtons = Array.from({length:7},(_,i)=>{
    const b = document.createElement('button');
    b.type = 'button';
    b.addEventListener('pointerenter',e=>{
      if(e.pointerType==='mouse' && tokens && browsing<0){hover=i;inspectDay()}
    });
    b.addEventListener('click',()=>{
      if(!tokens)return;
      stopTilt(false);
      selected=i; hover=-1; inspectDay();
    });
    dates.append(b);
    return b;
  });
  dates.addEventListener('pointerleave',()=>{
    if(tokens && hover!==-1){hover=-1;inspectDay()}
  });
  const formatTokens = n => n.toLocaleString('en-US')+' Token';
  const tokenValue=n=>Number.isSafeInteger(n)&&n>=0;
  // Missing breakdowns do not invalidate the independently measured total.
  const breakdown=series=>Array.isArray(series)&&series.length===7?
    series.map(n=>tokenValue(n)?n:null):null;
  function describeDay(i){
    const amount=n=>n==null?'暂无数据':formatTokens(n);
    return '输入 '+amount(tokens.inputs?.[i])+'，输出 '+amount(tokens.outputs?.[i]);
  }
  const chinaTime = new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
  const chinaStamp = new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
  function inspectDay(){
    const i = browsing>=0 ? browsing : hover<0 ? selected : hover;
    const stamp = tokens.days[i].slice(5).replace('-','.');
    const count = (i===6 && !tokens.stale && browsing<0 ? '今日' : stamp)+' '+formatTokens(tokens.week[i]);
    const state = '近 7 天合计 '+formatTokens(tokens.week.reduce((sum,n)=>sum+n,0));
    scene.setTokens(tokens,i,browsing>=0);
    dayButtons.forEach((b,k)=>{
      b.setAttribute('aria-label',tokens.days[k]+'，'+formatTokens(tokens.week[k])+'，'+describeDay(k));
      b.setAttribute('aria-pressed',String(k===(browsing>=0?browsing:selected)));
    });
    put('count',count);
    put('state',state);
    cv.setAttribute('aria-label','Token 用量，'+count+'，'+describeDay(i)+'，'+state+(tokens.waiting?'，有会话等你答复':''));
  }
  function showTokens(data){
    if(!data.ok)return clear(data.loading?'正在汇总本机 Token 记录':'暂时无法读取本机 Token 记录',data);
    if(!Array.isArray(data.week)||data.week.length!==7||!data.week.every(tokenValue)||
       !Array.isArray(data.days)||data.days.length!==7||!data.days.every(d=>/^\d{4}-\d{2}-\d{2}$/.test(d))||
       !Number.isFinite(data.asof))return clear('Token 数据不完整',data);
    if(tokens?.days[6]!==data.days[6]){stopTilt(false);selected=6;hover=-1}
    tokens = {...data,inputs:breakdown(data.inputs),outputs:breakdown(data.outputs)};
    scene.setWaiting(data.waiting===true,data.waitSlot,data.waitColor);
    cv.style.opacity='1';
    el('health').classList.toggle('ok',!tokens.stale);
    put('health',tokens.stale?'上次记录 · 等待更新':'本机 Token 同步');
    put('note','截至北京时间 '+tokens.days[6].slice(5).replace('-','.')+' '+chinaTime.format(tokens.asof*1000)+
      ' · 左拖从昨天往前看，右拖从最早一天往后看。松手回到今天，也可点选日期。');
    dates.hidden=false;
    inspectDay();
  }
  // Tilt changes the reading only. Keep the ordinary tab selection and
  // the server's refresh cadence independent of the gesture timers.
  function stopTilt(restore=true){
    clearTimeout(stepTimer);
    clearTimeout(returnTimer);
    clearTimeout(settleTimer);
    direction=candidate=0;
    browsing=-1;
    if(restore&&quota)inspectQuota();
    if(restore&&tokens)inspectDay();
  }
  function stepDay(){
    const next=browsing<0?(direction<0?5:0):browsing+direction;
    if(next<0||next>6)return;
    browsing=next;
    lastStep=performance.now();
    hover=-1;selected=6;
    inspectDay();
    if(next+direction>=0&&next+direction<=6)stepTimer=setTimeout(stepDay,900);
  }
  function tilt(next){
    if(next===candidate)return;
    candidate=next;
    clearTimeout(stepTimer);
    clearTimeout(returnTimer);
    clearTimeout(settleTimer);
    // A brief passage through centre lets the user reverse from the
    // current day instead of starting over at the other end of the week.
    if(!next){returnTimer=setTimeout(stopTilt,350);return}
    settleTimer=setTimeout(()=>{
      const delay=direction===next?900-(performance.now()-lastStep):0;
      direction=next;
      if(tokens){
        if(delay>0)stepTimer=setTimeout(stepDay,delay);
        else stepDay();
      }else if(quota)inspectQuota();
    },100);
  }
  el('group').onclick=()=>{
    if(!home?.tasks.length)return;
    dismiss();
    page=(page+1)%Math.ceil(home.tasks.length/8);
    renderHome();
  };
  function updateResult(notice,tasks) {
    // The first sample after opening Home only establishes a baseline.
    // Later events may describe a task that began and ended between polls.
    if(!notice){dismiss();return}
    if(notice.sequence===lastNotice){
      if(result&&tasks.some(t=>!home?.tasks.some(p=>p.id===t.id&&p.slot===t.slot)))dismiss();
      return
    }
    lastNotice=notice.sequence;
    dismiss();
    if(document.hidden || !home || !(notice.remainingMs>0))return;
    const active=new Set(tasks.map(t=>t.id));
    const outcomes=new Map(Object.entries(notice.outcomes).filter(([id])=>!active.has(id)));
    const ended=[...outcomes.values()];
    const done=ended.filter(state=>state==='done').length;
    const errors=ended.filter(state=>state==='error').length;
    if(!done&&!errors)return;
    // Only animate a mark in a seat we actually saw and which is still
    // free. Unknown finishes and immediately reused seats get a badge.
    const nextPage=page*8<tasks.length?page:0;
    const old=home.tasks.length>1&&nextPage===page?home.tasks.slice(page*8,page*8+8):[];
    const occupied=new Set(tasks.slice(nextPage*8,nextPage*8+8).map(t=>t.slot));
    const seats=[];
    for(const task of old){
      const state=outcomes.get(task.id);
      if((state==='done'||state==='error')&&!occupied.has(task.slot)){
        seats.push({...task,state,recent:false});
        outcomes.delete(task.id)
      }
    }
    const unplaced=[...outcomes.values()];
    const badge=unplaced.includes('error')?'error':unplaced.includes('done')?'done':null;
    result={state:errors?'error':'done',seats,badge,
      summary:[done&&done+' 个完成',errors&&errors+' 个出错'].filter(Boolean).join(' · ')};
    if(seats.length){
      // Keep the previous layout until the outgoing marks reach the hub.
      // Only rows from the current snapshot participate in the count and legend.
      seatTimer=setTimeout(()=>{
        result.seats=[];
        result.returning=true;
        renderHome();
        seatTimer=setTimeout(()=>{
          result.returning=false;
          renderHome();
        },460)
      },Math.min(1250,Math.max(0,notice.remainingMs-460)));
    }
    resultTimer=setTimeout(()=>{
      dismiss();
      if(home&&scope==='chats')renderHome();
    },Math.min(notice.remainingMs,3600));
  }
  document.addEventListener('visibilitychange',()=>{
    if(document.hidden){
      down=null;
      stopTilt();
      scene.cancelDrag();
      if(scope==='chats'){
        dismiss();
        if(home)renderHome();
        scene.settle();
      }
      return;
    }
    // Keep polling in the background for the local server's idle timeout.
    // On return, discard any older request and establish a fresh baseline.
    home=null;
    clearTimeout(timer);
    refresh(++version,true);
  });
  function show(data) {
    if(scope==='tokens')return showTokens(data);
    if(scope==='quota')return showQuota(data);
    if (!data.ok || !Array.isArray(data.tasks)) return clear(data.error || '状态不可用');
    // A recent search or tool call is still ordinary work. Don't keep
    // toggling the "just now" caption on this catch-all animation.
    // A done row is unread until the reader removes it. A done notice
    // outside this list is still a short-lived result, never a new node.
    const tasks = data.tasks.filter(t => ['working','waiting','done'].includes(t.state))
      .map(t => t.state==='done' ? {...t,unread:true,recent:false}
        : t.recent && prismAction(t).kind==='working' ? {...t,recent:false} : t);
    updateResult(data.notice,tasks);
    home={tasks,unknown:data.unknown};
    renderHome();
  }
  function renderHome(){
    const {tasks,unknown}=home,total=tasks.length;
    if(!total && unknown && !result)return clear(unknown+' 个会话状态未确认');
    if(total<=8 || page*8>=total) page=0;
    el('group').hidden=total<=8;
    // The USB feed and browser receive the same seats. Never compact the
    // remaining nodes or reserve a different position in this browser.
    const visible = tasks.slice(page*8,page*8+8);
    const waiting = tasks.filter(t=>t.state==='waiting').length;
    const elsewhere=tasks.filter((t,i)=>t.state==='waiting'&&Math.floor(i/8)!==page);
    const unread = tasks.filter(t=>t.unread).length;
    const solo = total===1;
    const count = solo ? (tasks[0].recent?'刚刚':'')+prismAction(tasks[0]).label
      : total ? total+' 个并行会话' : result?prismAction(result).label:'待机';
    const state = solo ? (unread?'打开会话查看结果':'当前工作状态')
      : total ? (total-waiting-unread)+' 个工作中 · '+waiting+' 个等你答复'+(unread?' · '+unread+' 个已完成未读':'')
      : result?.summary || '暂无活动会话';
    const hints = ['统计近 24 小时活跃的顶层对话'];
    if (total>8) hints.push('第 '+(page+1)+' / '+Math.ceil(total/8)+' 页');
    const prompt=elsewhere.length?'其他组还有 '+elsewhere.length+' 个等你答复，点「下一组」查看':'';
    if(prompt)hints.push(prompt);
    if (unknown) hints.push('另有 '+unknown+' 个状态未知');
    if (total && result) hints.push(result.summary);
    scene.update(visible,total,result);
    scene.setWaiting(!!elsewhere.length,elsewhere[0]?.slot,elsewhere[0]?.color);
    const detail = showActions(solo?[]:visible);
    cv.style.opacity='1';
    cv.setAttribute('aria-label',[count,state,detail,prompt].filter(Boolean).join('，'));
    el('health').classList.add('ok');
    put('health','本机同步 · 每 2 秒');
    put('count',count);
    put('state',state);
    put('note',hints.join('。')+'。');
  }
  async function refresh(generation,resuming=false) {
    const controller = new AbortController();
    const limit = setTimeout(()=>controller.abort(),9000);
    try {
      const response = await fetch('./'+scope,{cache:'no-store',headers:{'X-Prism-View':'1'},signal:controller.signal});
      if (!response.ok) throw new Error();
      const data = await response.json();
      if (generation===version) {
        show(data);
        if(resuming || document.hidden)scene.settle();
      }
    } catch {
      if (generation===version) clear('连接中断，请检查本机预览服务');
    } finally {
      clearTimeout(limit);
      if (generation===version) timer = setTimeout(()=>refresh(generation),2000);
    }
  }
  function navigate(target) {
    if(scope===target)return;
    clearTimeout(feedbackTimer);
    put('feedback','');
    down=null;
    scene.cancelDrag();
    scope=target;
    el('feedback').dataset.tip=tips[scope];
    for(const b of buttons)b.setAttribute('aria-pressed',String(b.dataset.scope===scope));
    clearTimeout(timer);
    clear('正在读取');
    put('count','正在读取');
    put('state','');put('note','');
    refresh(++version);
  }
  function nextTab(){
    const index=buttons.findIndex(b=>b.dataset.scope===scope);
    const next=buttons[(index+1)%buttons.length];
    navigate(next.dataset.scope);
    put('feedback','单击 · '+next.textContent);
    feedbackTimer=setTimeout(()=>put('feedback',''),1350);
  }
  let down;
  cv.addEventListener('pointerdown',e=>{
    if(e.isPrimary&&e.button===0){
      down={id:e.pointerId,x:e.clientX,y:e.clientY,moved:false,time:performance.now()};
    }
  });
  cv.addEventListener('pointermove',e=>{
    if(!down||down.id!==e.pointerId)return;
    const dx=e.clientX-down.x,distance=Math.hypot(dx,e.clientY-down.y);
    if(distance>7)down.moved=true;
    const threshold=candidate?8:16;
    if(tokens)tilt(Math.abs(dx)>=threshold?Math.sign(dx):0);
    if(quota)tilt(distance>=threshold?1:0);
  });
  function release(e){
    if(!down||down.id!==e.pointerId)return;
    const click=e.type==='pointerup'&&!down.moved&&performance.now()-down.time<600&&Math.hypot(e.clientX-down.x,e.clientY-down.y)<=7;
    down=null;
    tilt(0);
    if(!click)return;
    const rect=cv.getBoundingClientRect(),wave=document.createElement('i');
    wave.className='tapWave';
    wave.style.left=(e.clientX-rect.left)+'px';
    wave.style.top=(e.clientY-rect.top)+'px';
    cv.parentNode.append(wave);
    setTimeout(()=>wave.remove(),600);
    nextTab();
  }
  cv.addEventListener('pointerup',release);
  cv.addEventListener('pointercancel',release);
  cv.addEventListener('lostpointercapture',release);
  cv.addEventListener('keydown',e=>{
    if(e.key!=='Enter'&&e.key!==' ')return;
    e.preventDefault();
    if(!e.repeat)nextTab();
  });
  buttons.forEach(b=>b.onclick=()=>navigate(b.dataset.scope));
  const syncPause = () => put('pause', scene.playing?'暂停动画':'播放动画');
  el('pause').onclick = () => {scene.setPlaying(!scene.playing);syncPause()};
  syncPause();
  refresh(version);
})();
