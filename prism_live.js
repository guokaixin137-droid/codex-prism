'use strict';
(() => {
  const el = id => document.getElementById(id);
  const cv = document.querySelector('canvas');
  const dates = el('dates');
  const scene = createPrism(cv, dates);
  const buttons = [...document.querySelectorAll('[data-scope]')];
  const root = document.documentElement;
  let english = !(root.lang || navigator.language || 'en').toLowerCase().startsWith('zh');
  const text = (zh,en) => english ? en : zh;
  const join = parts => parts.filter(Boolean).join(text('，',', '));
  const tips = {
    chats:['拖动模拟倾斜，松开回正','Drag to tilt. Release to center.'],
    tokens:['左右拖住逐日查看','Drag and hold to browse days.'],
    quota:['拖动查看重置倒计时','Drag to see the reset countdown.']
  };
  const tabNames = {chats:['Home','Home'],tokens:['Token 用量','Tokens'],quota:['额度','Weekly quota']};
  const positions = ['Top','Top right','Right','Bottom right','Bottom','Bottom left','Left','Top left'];
  const actionName = task => {
    const mark = prismAction(task);
    return (task.recent ? text('刚刚','Recent · ') : '') + text(mark.label,mark.en);
  };
  const waitingHint = () => text('有会话等你答复','A chat needs your reply');
  const loading = ['正在读取','Loading…'];
  let message = {reason:loading};
  // The collector may report a Chinese diagnostic regardless of UI language.
  // Only show known diagnostics, never raw exceptions or local file paths.
  const diagnostics = new Map([
    ['暂时无法确认状态','Status is temporarily unavailable'],
    ['请选择当前子任务或并行会话','Select a subtask or parallel chat'],
    ['暂时无法读取本机 Codex 索引','Could not read the local Codex index'],
    ['索引中未找到当前主对话','The current chat was not found in the Codex index'],
    ['暂时无法确认聊天状态','Could not determine the current chat status'],
    ['暂时无法读取本机额度记录','Could not read local quota records'],
    ['暂时无法读取本机 Token 记录','Could not read local token records']
  ]);
  const errorText = (data,fallback) => diagnostics.has(data.error) ? [data.error,diagnostics.get(data.error)] : fallback;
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
    const labels = tasks.map(actionName);
    const summary = join(labels);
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
      position.textContent=text(prismPosition,positions)[task.slot];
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
        past.textContent = text('刚刚','Recent');
        row.append(past);
      }
      row.append(text(mark.label,mark.en));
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
    message={reason,waiting};
    resetHome();
    stopTilt(false);
    el('group').hidden = dates.hidden = true;
    for(const day of dayButtons)day.removeAttribute('aria-label');
    showActions([]);
    tokens = quota = null;
    if(scope==='tokens') scene.setTokens(null);
    else if(scope==='quota') scene.setQuota(null);
    else scene.update([],0);
    scene.setWaiting(scope!=='chats'&&waiting,data?.waitSlot,data?.waitColor);
    cv.style.opacity = waiting?'1':scope==='tokens'?'.75':'.28';
    renderMessage();
  }
  function renderMessage(){
    const {reason,waiting}=message;
    const label=text(...reason);
    cv.setAttribute('aria-label',join([label,waiting&&waitingHint()]));
    el('health').classList.remove('ok');
    if(reason===loading){
      put('health',text('正在读取本机状态','Reading local status…'));
      put('count',label);
      put('state','');put('note','');
      return;
    }
    put('health',text('等待本机数据','Waiting for local data'));
    put('count','—');
    put('state',label);
    put('note',scope==='tokens'?text('近 7 天包含今天，按本机时间统计。','The last 7 days include today in local time.'):
      scope==='quota'?text('仅显示 Codex 最近记录的额度。','Only the latest Codex quota record is shown.'):
        text('显示工作中、等你答复和已完成未读的会话。','Shows active chats, questions and unread results.'));
  }
  // Timestamps are instants. Format them in the browser's local time zone.
  // Token day keys already represent local dates, so never parse them as UTC.
  const stamp = language => new Intl.DateTimeFormat(language,{
    month:language==='en-US'?'short':'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23'
  });
  const zhStamp=stamp('zh-CN'), enStamp=stamp('en-US');
  function formatTime(value) {
    const d = new Date(value);
    if (value==null || !Number.isFinite(d.valueOf())) return '';
    const parts = Object.fromEntries(text(zhStamp,enStamp).formatToParts(d).map(p=>[p.type,p.value]));
    return text(parts.month+' 月 '+parts.day+' 日 ',parts.month+' '+parts.day+', ')+parts.hour+':'+parts.minute;
  }
  function showQuota(data) {
    if (!data.ok || !Array.isArray(data.windows)) return clear(errorText(data,['额度暂不可用','Quota unavailable']),data);
    const w=data.windows.find(w=>w.windowMinutes===10080);
    const valid=w?.status==='observed' && Number.isFinite(w.remainingPercent);
    message=null;
    quota={data,percent:valid?w.remainingPercent:null,reset:valid?w.resetsAt:null,
      pending:w?.status==='awaiting_reset_refresh'};
    renderQuota();
  }
  function renderQuota(){
    const {data,percent,pending}=quota;
    const valid=percent!==null;
    const stale=data.status==='stale';
    const count=text('本周剩余 ','Weekly quota left ')+(valid?percent+'%':'—');
    const reset=formatTime(quota.reset);
    quota.until=reset?Date.parse(quota.reset):NaN;
    quota.state=valid?(reset?text(reset+' 重置','Resets '+reset):text('重置时间未知','Reset time unknown')):
      pending?text('等待更新','Waiting for an update'):text('暂无数据','No data');
    quota.label=join([count,stale&&text('上次记录','Last recorded value'),data.waiting&&waitingHint()]);
    scene.setQuota(percent,reset);
    scene.setWaiting(data.waiting===true,data.waitSlot,data.waitColor);
    cv.style.opacity='1';
    el('health').classList.toggle('ok',!stale);
    put('health',stale?text('上次记录 · 超过 5 分钟','Last updated over 5 minutes ago'):text('本机额度记录','Local quota records'));
    put('count',count);
    const updated=formatTime(data.observedAt);
    put('note',valid?[
      updated&&text('上次更新 ','Updated ')+updated,
      stale&&text('当前额度可能已变化','Quota may have changed'),
      reset&&text('拖动查看重置倒计时','Drag to see the reset countdown')
    ].filter(Boolean).join(' · '):text('等待 Codex 更新本周额度。','Waiting for Codex to update your weekly quota.'));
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
    const state=remaining?text('距重置 ','Resets in ')+remaining:quota.state;
    put('state',state);
    cv.setAttribute('aria-label',join([quota.label,state]));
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
  const formatTokens = n => n.toLocaleString('en-US')+text(' Token',n===1?' token':' tokens');
  const tokenValue=n=>Number.isSafeInteger(n)&&n>=0;
  // Missing breakdowns do not invalidate the independently measured total.
  const breakdown=series=>Array.isArray(series)&&series.length===7?
    series.map(n=>tokenValue(n)?n:null):null;
  function describeDay(i){
    const amount=n=>n==null?text('暂无数据','No data'):formatTokens(n);
    return join([text('输入 ','Input ')+amount(tokens.inputs?.[i]),text('输出 ','Output ')+amount(tokens.outputs?.[i])]);
  }
  function inspectDay(){
    const i = browsing>=0 ? browsing : hover<0 ? selected : hover;
    const stamp = tokens.days[i].slice(5).replace('-','.');
    const count = (i===6 && !tokens.stale && browsing<0 ? text('今日','Today') : stamp)+' '+formatTokens(tokens.week[i]);
    const state = text('近 7 天合计 ','7-day total ')+formatTokens(tokens.week.reduce((sum,n)=>sum+n,0));
    scene.setTokens(tokens,i,browsing>=0);
    dayButtons.forEach((b,k)=>{
      b.setAttribute('aria-label',join([tokens.days[k],formatTokens(tokens.week[k]),describeDay(k)]));
      b.setAttribute('aria-pressed',String(k===(browsing>=0?browsing:selected)));
    });
    put('count',count);
    put('state',state);
    cv.setAttribute('aria-label',join([text('Token 用量','Token usage'),count,describeDay(i),state,tokens.waiting&&waitingHint()]));
  }
  function showTokens(data){
    if(!data.ok)return clear(data.loading?['正在汇总本机 Token 记录','Counting local tokens…']:
      errorText(data,['暂时无法读取本机 Token 记录','Could not read local token records']),data);
    if(!Array.isArray(data.week)||data.week.length!==7||!data.week.every(tokenValue)||
       !Array.isArray(data.days)||data.days.length!==7||!data.days.every(d=>/^\d{4}-\d{2}-\d{2}$/.test(d))||
       !Number.isFinite(data.asof))return clear(['Token 数据不完整','Incomplete token data'],data);
    if(tokens?.days[6]!==data.days[6]){stopTilt(false);selected=6;hover=-1}
    tokens = {...data,inputs:breakdown(data.inputs),outputs:breakdown(data.outputs)};
    message=null;
    renderTokens();
  }
  function renderTokens(){
    scene.setWaiting(tokens.waiting===true,tokens.waitSlot,tokens.waitColor);
    cv.style.opacity='1';
    el('health').classList.toggle('ok',!tokens.stale);
    put('health',tokens.stale?text('上次记录 · 等待更新','Waiting for fresh token data'):text('本机 Token 同步','Local token records'));
    put('note',text('截至本机时间 ','Local time ')+formatTime(tokens.asof*1000)+
      text(' · 左拖从昨天往前看，右拖从最早一天往后看。松手回到今天，也可点选日期。',
           ' · Drag left from yesterday or right from the first day. Release for today or select a date.'));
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
    result={state:errors?'error':'done',seats,badge,done,errors};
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
    clearTimeout(timer);
    refresh(++version,true);
  });
  function show(data) {
    if(scope==='tokens')return showTokens(data);
    if(scope==='quota')return showQuota(data);
    if (!data.ok || !Array.isArray(data.tasks)) return clear(errorText(data,['状态不可用','Status unavailable']));
    // A recent search or tool call is still ordinary work. Don't keep
    // toggling the "just now" caption on this catch-all animation.
    // A done row is unread until the reader removes it. A done notice
    // outside this list is still a short-lived result, never a new node.
    const tasks = data.tasks.filter(t => ['working','waiting','done'].includes(t.state))
      .map(t => t.state==='done' ? {...t,unread:true,recent:false}
        : t.recent && prismAction(t).kind==='working' ? {...t,recent:false} : t);
    updateResult(data.notice,tasks);
    home={tasks,unknown:data.unknown};
    message=null;
    renderHome();
  }
  function renderHome(){
    const {tasks,unknown}=home,total=tasks.length;
    if(!total && unknown && !result)return clear([unknown+' 个会话状态未确认',
      'Status unknown for '+unknown+(unknown===1?' chat':' chats')]);
    if(total<=8 || page*8>=total) page=0;
    el('group').hidden=total<=8;
    // The USB feed and browser receive the same seats. Never compact the
    // remaining nodes or reserve a different position in this browser.
    const visible = tasks.slice(page*8,page*8+8);
    const waiting = tasks.filter(t=>t.state==='waiting').length;
    const elsewhere=tasks.filter((t,i)=>t.state==='waiting'&&Math.floor(i/8)!==page);
    const unread = tasks.filter(t=>t.unread).length;
    const solo = total===1;
    const summary=result&&[
      result.done&&result.done+text(' 个完成',' completed'),
      result.errors&&result.errors+text(' 个出错',' failed')
    ].filter(Boolean).join(' · ');
    const count = solo ? actionName(tasks[0])
      : total ? total+text(' 个并行会话',' parallel chats') : result?actionName(result):text('待机','Idle');
    const state = solo ? (unread?text('打开会话查看结果','Open the chat to read the result'):text('当前工作状态','Current status'))
      : total ? [
        (total-waiting-unread)+text(' 个工作中',' working'),
        waiting+text(' 个等你答复',' awaiting a reply'),
        unread&&unread+text(' 个已完成未读',' unread')
      ].filter(Boolean).join(' · ') : summary || text('暂无活动会话','No active chats');
    const hints = [text('统计近 24 小时活跃的顶层对话','Top-level chats active in the last 24 hours')];
    if (total>8) hints.push(text('第 ','Group ')+(page+1)+' / '+Math.ceil(total/8)+text(' 页',''));
    const prompt=elsewhere.length?text('其他组还有 '+elsewhere.length+' 个等你答复，点「下一组」查看',
      elsewhere.length+' awaiting a reply in other groups. Select “Next group” to view'):'';
    if(prompt)hints.push(prompt);
    if (unknown) hints.push(text('另有 '+unknown+' 个状态未知','Unknown status for '+unknown+(unknown===1?' other chat':' other chats')));
    if (total && result) hints.push(summary);
    scene.update(visible,total,result);
    scene.setWaiting(!!elsewhere.length,elsewhere[0]?.slot,elsewhere[0]?.color);
    const detail = showActions(solo?[]:visible);
    cv.style.opacity='1';
    cv.setAttribute('aria-label',join([count,state,detail,prompt]));
    el('health').classList.add('ok');
    put('health',text('本机同步 · 每 2 秒','Local sync · Every 2 seconds'));
    put('count',count);
    put('state',state);
    put('note',hints.join(text('。','. '))+text('。','.'));
  }
  async function refresh(generation,resuming=false) {
    const controller = new AbortController();
    const limit = setTimeout(()=>controller.abort(),9000);
    try {
      const response = await fetch('./'+scope,{cache:'no-store',headers:{'X-Prism-View':'1'},signal:controller.signal});
      if (!response.ok) throw new Error();
      const data = await response.json();
      if (generation===version) {
        // Keep the on-screen snapshot available for translation while the
        // resume request is in flight. Only the next result needs a baseline.
        if(resuming)home=null;
        show(data);
        if(resuming || document.hidden)scene.settle();
      }
    } catch {
      if (generation===version) clear(['连接中断，请检查本机预览服务','Connection lost. Check the local preview server.']);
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
    el('feedback').dataset.tip=text(...tips[scope]);
    for(const b of buttons)b.setAttribute('aria-pressed',String(b.dataset.scope===scope));
    clearTimeout(timer);
    clear(loading);
    refresh(++version);
  }
  function nextTab(){
    const index=buttons.findIndex(b=>b.dataset.scope===scope);
    const next=buttons[(index+1)%buttons.length];
    navigate(next.dataset.scope);
    put('feedback',text('单击 · ','Tap · ')+next.textContent);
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
  const syncPause = () => put('pause', scene.playing?text('暂停动画','Pause'):text('播放动画','Play'));
  el('pause').onclick = () => {scene.setPlaying(!scene.playing);syncPause()};
  function translate(){
    root.lang=text('zh-CN','en');
    document.title=text('Codex · 实时棱镜','Codex Prism · Live preview');
    put('title',text('Codex 实时棱镜','Codex Prism · Live'));
    put('lang',text('English','中文'));
    el('lang').lang=text('en','zh-CN');
    el('dates').setAttribute('aria-label',text('查看每日 Token 消耗','View daily token usage'));
    el('actions').setAttribute('aria-label',text('节点工作状态','Chat status by position'));
    el('tabs').setAttribute('aria-label',text('显示内容','Display page'));
    put('tap',text('单击画面','Tap the scene'));
    put('tapHelp',text('切换到下一页','to change tabs'));
    put('drag',text('拖动','Drag'));
    put('dragHelp',text('模拟倾斜','to simulate tilt'));
    put('group',text('下一组','Next group'));
    for(const b of buttons)b.textContent=text(...tabNames[b.dataset.scope]);
    el('feedback').dataset.tip=text(...tips[scope]);
    if(el('feedback').textContent)put('feedback',text('单击 · ','Tap · ')+text(...tabNames[scope]));
    syncPause();
    // Repaint the current snapshot without replaying outcomes, issuing a
    // request, changing the selected day or restarting the animation.
    scene.setLanguage(root.lang,formatTime(quota?.reset));
    if(message)renderMessage();
    else if(tokens)renderTokens();
    else if(quota)renderQuota();
    else if(home)renderHome();
  }
  el('lang').onclick=()=>{english=!english;translate()};
  translate();
  refresh(version);
})();
