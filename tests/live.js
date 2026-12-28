// Run with node --test tests/live.js. No device, browser or local server needed.
'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const script=name=>fs.readFileSync(path.join(__dirname,'..',name),'utf8');
const working=(activity,id='one',slot=2,color=1)=>({state:'working',activity,id,slot,color});
const waiting={state:'waiting',id:'question',slot:6,color:0};
const colors=['#24ffd9','#b175ff','#ffb642','#3dc4ff','#ff4c87','#40ff95','#ff6c20','#757eff'];
const notice=(state,sequence=1,remainingMs=3600)=>({sequence,remainingMs,outcomes:{short:state}});
const instant=Date.parse('2026-12-28T00:00:00Z');

// Decode the actual canvas dots, including the one-column decimal point.
// This checks the visible number independently of the accessible label.
function readout(frame){
  const dots=frame.particles.filter(p=>p.y>-81&&p.y<-47);
  const left=Math.min(...dots.map(p=>p.x)),right=Math.max(...dots.map(p=>p.x));
  assert.ok(Math.abs(left+right)<.01&&right<102,'the total should remain centred');
  const width=right-left,pitch=width>185?5.32:width>160?6.02:6.45;
  const columns=Array(Math.round(width/pitch)+1).fill(0);
  for(const p of dots){
    const x=(p.x-left)/pitch,y=(p.y+64)/5.4+3;
    assert.ok(Math.abs(x-Math.round(x))<.01&&Math.abs(y-Math.round(y))<.01);
    columns[Math.round(x)]|=1<<Math.round(y);
  }
  const glyphs={
    '8,8,8,8,8':'-','64':'.','62,65,65,65,62':'0','68,66,127,64,64':'1',
    '98,81,73,73,70':'2','34,65,73,73,54':'3','24,20,18,127,16':'4',
    '39,69,69,69,57':'5','62,73,73,73,50':'6','1,113,9,5,3':'7',
    '54,73,73,73,54':'8','38,73,73,73,62':'9','127,2,12,2,127':'M',
    '127,8,20,34,65':'K','127,73,73,73,54':'B'
  };
  const text=columns.join(',').split(',0,').map(bits=>glyphs[bits]??'?').join('');
  return [frame.labels[0],text,...frame.labels.slice(1)];
}

function preview(demoLocale,{lang='zh-CN',browser='en-US',timeZone='UTC'}={}){
  const labels=[],requests=[],timers=new Map(),elements={},listeners={};
  const particles=[],words=[];
  let clock=100,raf,id=0,sprites=0,target;
  const gradient=()=>({stops:[],addColorStop(offset,color){
    this.stops.push(color);
    if(offset===.082&&target.width===112){
      target.tint='#'+color.match(/\d+/g).slice(0,3).map(n=>(+n).toString(16).padStart(2,'0')).join('');
    }
  }});
  const saved=[];
  const ctx=new Proxy({
    shadowOffsetY:0,shadowBlur:0,fillStyle:'#000',
    save(){saved.push([this.fillStyle,this.shadowOffsetY,this.shadowBlur])},
    restore(){[this.fillStyle,this.shadowOffsetY,this.shadowBlur]=saved.pop()},
    createRadialGradient(x,y,r,x2,y2){
      if(target.width===112&&x<x2&&y<y2)target.raised=true;
      return gradient()
    },createLinearGradient:gradient,
    createImageData:(w,h)=>({data:new Uint8Array(w*h*4)}),
    drawImage(image,...args){
      if(!image||!args.every(Number.isFinite))throw Error('Invalid particle');
      if(image.width===112){
        sprites++;
        const [x,y,w,h]=args;
        particles.push({x:x+w/2,y:y+h/2,tint:image.tint,alpha:this.globalAlpha,width:w,raised:!!image.raised});
      }
    },
    fillText(s,x,y,maxWidth){
      labels.push(s);
      const stops=this.fillStyle.stops;
      words.push({s,x,y,maxWidth,font:this.font,ink:stops?.[1]??this.fillStyle,align:this.textAlign,
        top:stops?.[0],lift:this.shadowOffsetY,blur:this.shadowBlur})
    }
  },{get:(o,key)=>o[key]??(()=>{})});
  function element(scope){
    return {dataset:{scope},classList:{add(){},toggle(){},remove(){}},style:{setProperty(k,v){this[k]=v}},
      setAttribute(k,v){this[k]=v},removeAttribute(k){delete this[k]},children:[],replaceChildren(){this.children=[]},
      events:{},addEventListener(k,fn){this.events[k]=fn},setPointerCapture(){},remove(){},
      getBoundingClientRect(){return {left:0,top:0}},
      append(...items){this.children.push(...items)},getContext(){target=this;return ctx},
      clientWidth:600,clientHeight:530,parentElement:{isConnected:true}};
  }
  const canvas=element(),buttons=[];
  for(const [,scope,pressed,text] of script('prism_live.html').matchAll(/data-scope="(\w+)" aria-pressed="(\w+)">([^<]+)<\/button>/g)){
    const button=element(scope);
    button.setAttribute('aria-pressed',pressed);
    button.textContent=text;
    buttons.push(button);
  }
  canvas.parentNode=element();
  const env=vm.createContext({
    navigator:{language:demoLocale||browser},
    // Pin each simulated browser's default zone independently of the host.
    // A zone explicitly requested by the production code would override it.
    Intl:{DateTimeFormat:function(locale,options){
      return new Intl.DateTimeFormat(locale,{timeZone,...options});
    }},
    document:{documentElement:{lang},hidden:false,addEventListener(k,fn){listeners[k]=fn},createElement:element,createElementNS:element,
      getElementById(k){return elements[k]??=element()},querySelector:()=>canvas,querySelectorAll:()=>buttons},
    requestAnimationFrame(fn){raf=fn},ResizeObserver:class {observe(){}},devicePixelRatio:1,
    Date:class extends Date {static now(){return instant+clock-100}},
    matchMedia:()=>({matches:false}),AbortController,performance:{now:()=>clock},
    fetch:url=>new Promise(resolve=>requests.push({url,resolve})),
    setTimeout(fn,delay){timers.set(++id,{at:clock+delay,fn});return id},
    clearTimeout(key){timers.delete(key)}
  });
  vm.runInContext(script('prism_scene.js'),env);
  if(demoLocale){
    env.document.documentElement={};
    env.document.querySelector=selector=>selector==='canvas'?canvas:(elements[selector]??=element());
    const scripts=[...script('demo.html').matchAll(/<script>([\s\S]+?)<\/script>/g)];
    assert.equal(scripts.length,1);
    vm.runInContext(scripts[0][1],env);
    return {elements,labels,requests,root:env.document.documentElement};
  }
  vm.runInContext(script('prism_live.js'),env);
  async function respond(data,route='chats',ok=true){
    const request=requests.shift();
    assert.equal(request?.url,'./'+route);
    request.resolve({ok,json:()=>data});
    await new Promise(resolve=>setImmediate(resolve));
  }
  function tick(ms){
    const end=clock+ms;
    while(clock<end){
      clock=Math.min(end,clock+50);
      for(const [key,{at,fn}] of timers)if(at<=clock){timers.delete(key);fn()}
      labels.length=particles.length=words.length=sprites=0;
      raf(clock);
    }
    return {labels,sprites,particles,words};
  }
  function pointer(type,x=150,y=120){
    const e={type,clientX:x,clientY:y,isPrimary:true,pointerId:1,button:0};
    canvas['on'+type]?.(e);
    canvas.events[type]?.(e);
  }
  return {buttons,elements,tick,respond,pointer,canvas,requests,labels,document:env.document,
    hidden(value){env.document.hidden=value;listeners.visibilitychange()},
    home:(tasks=[],signal)=>respond({ok:true,tasks,notice:signal})};
}

test('offline demo translates all scenes without restarting playback or making requests',()=>{
  for(const locale of ['zh-CN','en-US']){
    const {elements,labels,requests,root}=preview(locale);
    const nav=elements.nav.children,lang=elements['#lang'],play=elements['#play'];
    assert.equal(nav.length,11);
    assert.equal(root.lang,locale==='zh-CN'?'zh-CN':'en');
    play.onclick();
    for(const [i,button] of nav.entries()){
      button.onclick();
      for(let pass=0;pass<2;pass++){
        labels.length=0;
        lang.onclick();
        const english=root.lang==='en';
        assert.equal(play.textContent,english?'Play':'播放动画');
        assert.equal(nav.filter(b=>b['aria-pressed']).length,1);
        assert.ok(button['aria-pressed']);
        assert.equal(/\p{Script=Han}/u.test(button.textContent),!english);
        if(english)assert.doesNotMatch(labels.join(' '),/\p{Script=Han}/u);
        if(i===3)assert.ok(labels.includes(english?'Coding':'写代码'));
        if(i===9)assert.ok(labels.includes(english?'Input':'输入'));
        if(i===10)assert.ok(labels.includes(english?'WEEK LEFT':'本周剩余'));
      }
    }
    assert.equal(requests.length,0);
  }
});

test('Testing A has amber glass, an orange vortex and mint bubbles occluded by the lip',async()=>{
  const p=preview();
  p.elements.pause.onclick();
  await p.home([working('testing')]);
  p.pointer('pointerdown');
  const still=p.tick(50);
  assert.deepEqual(still.labels,['测试']);
  const [amber,orange,mint]=[2,6,0].map(i=>still.particles.filter(q=>q.tint===colors[i]));
  assert.ok(amber.length>480&&orange.length>175&&mint.length>72);
  assert.ok(amber.some(q=>q.y>68)&&amber.some(q=>q.y<-85));
  assert.ok(orange.some(q=>q.y>0&&q.y<40&&Math.abs(q.x)<25));
  assert.ok(mint.filter(q=>q.y<-35).length>=4);
  // On the selected frame one large bubble passes behind the near rim.
  // Tilting the paused flask uncovers the same bubble at a different depth.
  const bubble=points=>points.find(q=>q.tint===colors[0]&&q.width>35&&q.y<-74&&q.y>-81);
  assert.ok(bubble(mint).alpha<.35);
  p.pointer('pointermove',500,400);
  const tilted=p.tick(300).particles;
  assert.ok(bubble(tilted).alpha>.9);
  assert.ok(tilted.every(q=>Math.abs(q.x)<110&&q.y>-110&&q.y<85));
});

test('Testing A keeps the 12 s glass and liquid cycle through repeated status polls',async()=>{
  const p=preview(),chat=working('testing');
  const snapshot=frame=>frame.particles.map(q=>
    [q.tint,...[q.x,q.y,q.width,q.alpha].map(k=>k.toFixed(3))].join('/')).sort();
  await p.home([chat]);
  const first=snapshot(p.tick(2000));
  for(let i=1;i<=6;i++){
    await p.home([chat]);
    const frame=p.tick(2000);
    assert.deepEqual(frame.labels,['测试']);
    if(i===6)assert.deepEqual(snapshot(frame),first);
    else assert.notDeepEqual(snapshot(frame),first);
  }
});

test('Thinking B starts on three crossed orbits and masks rear particles on tilt',async()=>{
  const p=preview();
  p.elements.pause.onclick();
  await p.home([working('thinking')]);
  p.pointer('pointerdown');
  const still=p.tick(50);
  assert.deepEqual(still.labels,['思考']);
  const [lilac,sky,mint]=[1,3,0].map(i=>still.particles.filter(q=>q.tint===colors[i]));
  const span=(points,key)=>Math.max(...points.map(q=>q[key]))-Math.min(...points.map(q=>q[key]));
  assert.ok(lilac.length>100&&span(lilac,'x')>150&&span(lilac,'y')<75);
  assert.ok(sky.length>100&&span(sky,'y')>130&&span(sky,'x')<100);
  assert.ok(mint.length>100&&span(mint,'y')>115&&span(mint,'x')<115);
  assert.ok(span(lilac,'alpha')>.35&&span(lilac,'width')>8);
  const core=still.particles.filter(q=>q.tint==='#2189ff');
  assert.equal(core.length,57);
  assert.ok(core.every(q=>Math.hypot(q.x,q.y+12)<16));
  p.pointer('pointermove',500,400);
  const tilted=p.tick(300).particles.filter(q=>q.tint===colors[3]);
  assert.ok(span(tilted,'x')<span(sky,'x')-10);
  assert.ok(tilted.some(q=>Math.hypot(q.x,q.y+12)<14&&q.alpha<.1));
});

test('Thinking B sends lilac, sky and mint sparks, echoes every 4 s and loops at 12 s',async()=>{
  const p=preview(),chat=working('thinking');
  const counts=frame=>[1,3,0].map(i=>frame.particles.filter(q=>q.tint===colors[i]).length);
  const snapshot=frame=>frame.particles.map(q=>
    [q.tint,...[q.x,q.y,q.width,q.alpha].map(k=>k.toFixed(3))].join('/')).sort();
  await p.home([chat]);
  p.tick(2000);
  await p.home([chat]);
  const pulse=p.tick(900),first=snapshot(pulse);
  // Three orbit tips, four blue shell glints and a 52-dot expanding ring.
  assert.deepEqual(counts(pulse),[107,107+4+52,107]);
  assert.deepEqual(counts(p.tick(1100)),[107,111,107]);
  await p.home([chat]);
  assert.ok(counts(p.tick(500))[0]>115);
  assert.ok(counts(p.tick(700))[1]>120);
  assert.ok(counts(p.tick(800))[2]>115);
  await p.home([chat]);
  assert.deepEqual(counts(p.tick(900)),[107,107+4+52,107]);
  assert.deepEqual(snapshot(p.tick(8000)),first);
});

test('Coding types three colour-coded lines without restarting on a poll and changes examples',async()=>{
  const p=preview(),chat=working('coding');
  const rows=frame=>[-7,25,57].map(y=>frame.particles.filter(d=>Math.abs(d.y-y)<11));
  await p.home([chat]);
  assert.equal(rows(p.tick(1000))[2].length,0);
  p.tick(1000);
  await p.home([chat]);
  const full=p.tick(1100);
  assert.deepEqual(full.labels,['写代码']);
  const first=rows(full);
  assert.ok(first.every(row=>row.length>30));
  assert.ok(first[0].some(d=>d.tint==='#66d9ff')&&first[0].some(d=>d.tint==='#fff3a0'));
  assert.ok(first[1].some(d=>d.tint==='#24efea'));
  assert.ok(first[2].some(d=>d.tint==='#72ffbb'));
  const sign=full.particles.filter(d=>d.y<-22);
  assert.ok(sign.some(d=>d.tint==='#269dff')&&sign.some(d=>d.tint==='#24efea'));
  // With the clock stopped the nearer slash should move farther than
  // its recessed struts. The outside corner can stay almost stationary.
  function separation(points){
    const mean=ink=>{
      const stripe=points.filter(d=>d.tint===ink&&Math.abs(d.x)<20);
      return stripe.reduce((sum,d)=>sum+d.x,0)/stripe.length;
    };
    return mean('#24efea')-mean('#269dff');
  }
  const depth=separation(sign);
  p.elements.pause.onclick();
  p.pointer('pointerdown');
  p.pointer('pointermove',440,290);
  const tilt=p.tick(350);
  assert.ok(separation(tilt.particles.filter(d=>d.y<-22))>depth+2);
  assert.ok(rows(tilt).every(row=>row.length>30));
  p.pointer('pointerup',440,290);
  p.elements.pause.onclick();
  p.tick(550);
  await p.home([chat]);
  // 350 ms was spent looking at a stopped clock.
  assert.equal(rows(p.tick(1500)).flat().filter(d=>d.tint==='#72ffbb').length,0);
  p.tick(500);
  await p.home([chat]);
  p.tick(2000);
  await p.home([chat]);
  const second=rows(p.tick(150));
  assert.ok(second[1].some(d=>d.tint==='#72ffbb'));
  assert.ok(!second.flat().some(d=>d.tint==='#fff3a0'));
  assert.ok(second[2].length<first[2].length);
});

test('Coding dissolves into bright sparks with short tails, clearing before the next snippet',async()=>{
  const p=preview(),chat=working('coding');
  await p.home([chat]);
  p.tick(2000);
  await p.home([chat]);
  const typed=p.tick(2000).particles.filter(d=>d.tint==='#72ffbb');
  assert.ok(typed.length>25);
  await p.home([chat]);
  const sparks=p.tick(450).particles.filter(d=>d.tint==='#72ffbb');
  assert.ok(sparks.length>typed.length+8);
  assert.ok(sparks.some(d=>d.y<40 && d.width>typed[0].width*1.2));
  assert.ok(!p.tick(550).particles.some(d=>d.tint==='#72ffbb'));
});

test('Coding has a readable still frame and advances on the next short session',async()=>{
  const p=preview();
  p.elements.pause.onclick();
  const chat=working('coding');
  await p.home([chat]);
  // Paused scenes render immediately on a new status.
  p.tick(2000);
  await p.home([working('thinking')]);
  p.tick(2000);
  await p.home([chat]);
  assert.equal(p.elements.count.textContent,'写代码');
  p.elements.pause.onclick();
  const frame=p.tick(1);
  assert.ok(frame.particles.some(d=>d.tint==='#72ffbb'&&d.y>12&&d.y<36));
  assert.ok(frame.particles.some(d=>d.y>45));
});

test('new short result is visible once, then falls back to idle without another poll',async()=>{
  const p=preview();
  await p.home([],notice('done')); // Already present when this viewer opened.
  assert.equal(p.elements.count.textContent,'待机');
  p.tick(2000);
  await p.home([],notice('done',2));
  assert.deepEqual(p.tick(1000).labels,['完成']);
  p.tick(1000);
  await p.home([],notice('done',2,1600));
  p.tick(1550);
  assert.equal(p.elements.count.textContent,'完成');
  p.tick(50);
  assert.equal(p.elements.count.textContent,'待机');
  p.tick(400);
  await p.home([],notice('stopped',3));
  assert.equal(p.elements.count.textContent,'待机');
});

test('error can be interrupted, question persists, badge adds no task',async()=>{
  const p=preview();
  await p.home([working('coding')]);
  assert.deepEqual(p.tick(2000).labels,['写代码']);
  await p.home([],notice('error'));
  assert.deepEqual(p.tick(2000).labels,['出错']);
  await p.home([waiting]);
  assert.deepEqual(p.tick(2000).labels,['等你答复']);
  await p.home([waiting]);
  assert.deepEqual(p.tick(2000).labels,['等你答复']);
  await p.home([waiting,working('testing')],notice('done',2));
  assert.equal(p.elements.count.textContent,'2 个并行会话');
  assert.match(p.elements.note.textContent,/1 个完成/);
  assert.match(p.elements.actions.dataset.summary,/等你答复，测试/);
  assert.ok(p.tick(2000).sprites>150);
  await p.home([{...working('search'),recent:true}],notice('error',3));
  assert.deepEqual(p.tick(1000).labels,['工作中']);
  assert.equal(p.elements.count.textContent,'工作中');
  assert.match(p.elements.note.textContent,/1 个出错/);
});

test('changing tab clears the old scene, suppresses results and uses local time',async()=>{
  const p=preview();
  await p.home([working('thinking')]);
  assert.deepEqual(p.tick(2000).labels,['思考']);
  await p.home([],notice('done'));
  p.tick(1000);
  p.buttons[2].onclick();
  assert.deepEqual(p.tick(100).labels,['本周剩余','暂无数据']);
  await p.respond({ok:true,windows:[{windowMinutes:10080,status:'observed',
    remainingPercent:68,resetsAt:'2026-12-28T18:46:00Z'}]},'quota');
  assert.equal(p.elements.state.textContent,'12 月 28 日 18:46 重置');
  p.buttons[1].onclick();
  assert.deepEqual(readout(p.tick(200)),['TOKEN 用量','--','输入','输出','--','--']);
  await p.respond({ok:false,loading:true},'tokens');
  p.buttons[0].onclick();
  assert.deepEqual(p.tick(100).labels,['CODEX']);
  await p.home([],notice('error',2));
  assert.equal(p.elements.count.textContent,'待机');
  p.tick(1800);
  assert.equal(p.elements.count.textContent,'待机');
});

test('V2 assembles eleven fireflies, releases the lattice and repeats after 16 s',async()=>{
  const p=preview();
  await p.home();
  const heads=f=>f.particles.filter(q=>q.tint==='#c1edff');
  const lattice=f=>f.particles.filter(q=>q.tint==='#2189ff').length;
  const snapshot=f=>heads(f).map(q=>[q.x.toFixed(3),q.y.toFixed(3),q.width.toFixed(3)]);
  const first=p.tick(50);
  assert.deepEqual(first.labels,['CODEX']);
  const start=snapshot(first);
  assert.equal(start.length,11);
  assert.ok(lattice(first)>100);
  // Seven tips make the angled mark, the other four form a shallow bar.
  const bar=heads(first).filter(q=>q.x>-10);
  assert.equal(bar.length,4);
  assert.ok(bar.every(q=>q.y>5&&q.y<15));
  p.tick(1950);
  await p.home(); // A fresh idle sample must not restart the animation.
  const loose=p.tick(6050);
  assert.equal(lattice(loose),0);
  const sizes=heads(loose).map(q=>q.width);
  assert.ok(Math.max(...sizes)>1.5*Math.min(...sizes));
  assert.deepEqual(snapshot(p.tick(8000)),start);
});

test('returning to idle starts on the V2 prompt even with animation paused',async()=>{
  const p=preview();
  await p.home([working('testing')]);
  p.tick(2000);
  await p.home([working('testing')]);
  p.tick(2000);
  p.elements.pause.onclick();
  await p.home();
  p.pointer('pointerdown');
  const frame=p.tick(50);
  assert.deepEqual(frame.labels,['CODEX']);
  assert.equal(frame.particles.filter(d=>d.tint==='#c1edff').length,11);
  assert.ok(frame.particles.some(d=>d.tint==='#2189ff'));
});

test('all eight seats keep their own colour and anchor even for identical actions',async()=>{
  const p=preview();
  const tasks=Array.from({length:8},(_,i)=>working('coding','chat'+i,(5*i+3)%8,(i+1)%8));
  function check(frame,list,changing=-1){
    const rows=p.elements.actions.children;
    assert.equal(rows.length,list.length);
    for(const [j,{slot,color,state}] of list.entries()){
      assert.equal(rows[j].style['--tint'],colors[color]);
      if(j===changing)continue;
      const a=slot*Math.PI/4-Math.PI/2,x=79*Math.cos(a),y=72*Math.sin(a)-11;
      const distance=q=>Math.hypot(q.x-x,q.y-y);
      const rim=frame.particles.filter(q=>distance(q)>16&&distance(q)<24&&q.tint===colors[color]);
      assert.ok(rim.length>=34,'missing ring in seat '+slot);
      const icon=frame.particles.filter(q=>distance(q)<14);
      assert.ok(icon.length>=16&&icon.every(q=>q.tint===colors[state==='waiting'?2:color]));
    }
  }
  await p.home(tasks);
  check(p.tick(2000),tasks);
  const next=tasks.slice(1).reverse();
  next[0]={...next[0],state:'waiting'};
  await p.home(next);
  check(p.tick(200),next,0); // The six unaffected nodes stay anchored mid-transition.
  check(p.tick(1800),next);
  await p.home(tasks);
  check(p.tick(1500),tasks);
});

test('a hidden viewer does not replay a notice when it regains focus',async()=>{
  const p=preview();
  await p.home();
  p.hidden(true);
  p.tick(2000);
  await p.home([],notice('done'));
  p.hidden(false);
  p.tick(2000);
  await p.home([],notice('done',1,1600));
  assert.equal(p.elements.count.textContent,'待机');
  p.tick(2000);
  await p.home([],notice('error',2));
  assert.equal(p.elements.count.textContent,'出错');
});

test('resume skips hidden transitions and ignores an older in-flight request',async()=>{
  const p=preview();
  await p.home([working('coding')]);
  assert.deepEqual(p.tick(2000).labels,['写代码']);
  p.hidden(true);
  await p.home([working('testing')]);
  p.tick(2000);
  await p.home([]);
  p.tick(2000);
  p.hidden(false);
  assert.deepEqual(p.tick(50).labels,['CODEX']);
  await p.home([],notice('done')); // Response to the request made while hidden.
  assert.equal(p.elements.count.textContent,'待机');
  await p.home([waiting]); // Immediate refresh on return.
  assert.deepEqual(p.tick(50).labels,['等你答复']);
});

test('an unreadable snapshot cannot claim all chats are idle',async()=>{
  const p=preview();
  await p.respond({ok:true,tasks:[],unknown:2});
  assert.match(p.canvas['aria-label'],/2 个会话状态未确认/);
  assert.doesNotMatch(p.elements.count.textContent,/待机/);
  p.tick(2000);
  await p.respond({ok:true,tasks:[working('testing')],unknown:1});
  assert.equal(p.elements.count.textContent,'测试');
  assert.match(p.elements.note.textContent,/1 个状态未知/);
});

test('dragging, holding, cancellation and hiding during a press never switch tabs',async()=>{
  const p=preview();
  await p.home();
  for(const cancel of ['pointercancel','lostpointercapture']){
    p.pointer('pointerdown');p.pointer(cancel);p.pointer('pointerup');
    assert.equal(p.buttons[0]['aria-pressed'],'true');
  }
  p.pointer('pointerdown');p.tick(650);p.pointer('pointerup');
  p.pointer('pointerdown');p.pointer('pointermove',330,250);p.pointer('pointermove');
  p.pointer('pointerup');p.tick(400);
  p.pointer('pointerdown');p.hidden(true);p.pointer('pointerup');p.tick(400);
  assert.equal(p.buttons[0]['aria-pressed'],'true');
  p.hidden(false);
  await p.home();
  p.pointer('pointerdown');p.pointer('pointerup');p.pointer('lostpointercapture');
  assert.equal(p.buttons[1]['aria-pressed'],'true');
});

const left=working('coding','A',6,3),right=working('testing','B',2,1);
const signal=(outcomes,sequence=1)=>({outcomes,sequence,remainingMs:3600});
const nearby=(frame,x,y,tint,r=15)=>frame.particles.filter(p=>p.tint===tint&&Math.hypot(p.x-x,p.y-y)<r);
const green='#23ffae',red='#ff2638';
const unread=task=>({...task,state:'done',activity:'done',recent:false});

test('working seats use the same infinity outline and a travelling white tip',async()=>{
  const p=preview();
  await p.home([working('working','T',6,3),working('working','U',2,1)]);
  p.tick(1200);
  const tracks=[[],[]];
  for(let k=0;k<31;k++){
    const frame=p.tick(100);
    for(let i=0;i<2;i++){
      const x=i?79:-79;
      const tip=nearby(frame,x,-11,'#c1edff',17);
      assert.equal(tip.length,1);
      tracks[i].push(tip[0].x-x);
    }
  }
  for(const trace of tracks){
    assert.ok(Math.min(...trace)<-9&&Math.max(...trace)>9);
    assert.ok(trace.some(x=>Math.abs(x)<1.6));
  }
  for(const row of p.elements.actions.children){
    const points=row.children[1].children[0].points.split(' ').map(p=>p.split(',').map(Number));
    assert.equal(points.length,27);
    assert.ok(points[0][0]===0&&Math.abs(points[13][0])<.01&&Math.abs(points[26][0])<.01);
  }
});

test('eight tilted rings float within their own seats and leave space for waiting halos',async()=>{
  const p=preview(),tasks=colors.map((_,i)=>working('thinking','T'+i,i,i));
  await p.home(tasks);
  p.tick(900);
  let maxDrift=0;
  for(let i=0;i<32;i++){
    const frame=p.tick(100),centers=[];
    for(const {slot,color} of tasks){
      const a=slot*Math.PI/4-Math.PI/2,x=79*Math.cos(a),y=72*Math.sin(a)-11;
      const icon=nearby(frame,x,y,colors[color],13);
      assert.equal(icon.length,18);
      const center=k=>(Math.max(...icon.map(p=>p[k]))+Math.min(...icon.map(p=>p[k])))/2;
      const cx=center('x'),cy=center('y');
      maxDrift=Math.max(maxDrift,Math.hypot(cx-x,cy-y));
      for(const [px,py] of centers)assert.ok(Math.hypot(px-cx,py-cy)>50);
      centers.push([cx,cy]);
      const rim=nearby(frame,cx,cy,colors[color],23).filter(q=>Math.hypot(q.x-cx,q.y-cy)>14);
      assert.ok(rim.length>=34);
      const widths=rim.map(p=>p.width);
      assert.ok(Math.max(...widths)>1.25*Math.min(...widths));
    }
  }
  assert.ok(maxDrift>2&&maxDrift<3);
});

test('even at full tilt all eight amber halos remain separate',async()=>{
  const p=preview(),tasks=colors.map((_,i)=>({...waiting,id:'Q'+i,slot:i,color:i}));
  await p.home(tasks);
  p.tick(900);
  p.pointer('pointerdown');
  for(const [dx,dy] of [[500,350],[-500,350],[-500,-350],[500,-350]]){
    p.pointer('pointermove',150+dx,120+dy);
    p.tick(500);
    for(let i=0;i<8;i++){
      const frame=p.tick(100),centers=[];
      for(const {slot} of tasks){
        const a=slot*Math.PI/4-Math.PI/2;
        const icon=nearby(frame,79*Math.cos(a),72*Math.sin(a)-11,colors[2],15);
        assert.equal(icon.length,20);
        const center=k=>(Math.max(...icon.map(p=>p[k]))+Math.min(...icon.map(p=>p[k])))/2;
        const x=center('x'),y=center('y');
        for(const [px,py] of centers)assert.ok(Math.hypot(px-x,py-y)>2*24.2);
        centers.push([x,y]);
      }
    }
  }
});

test('unread nodes keep their own seats until read and never count as working',async()=>{
  const p=preview(),done=unread(right),asking={...waiting,slot:0};
  await p.home([right,left,asking]);
  p.tick(2000);
  for(let i=0;i<3;i++){
    await p.home([left,asking,done]);
    assert.equal(p.elements.count.textContent,'3 个并行会话');
    assert.equal(p.elements.state.textContent,'1 个工作中 · 1 个等你答复 · 1 个已完成未读');
    assert.equal(p.elements.actions.dataset.summary,'写代码，等你答复，已完成未读');
    const legend=p.elements.actions.children[2];
    assert.equal(legend.style['--tint'],colors[1]);
    assert.equal(legend.children[0].textContent,'右侧');
    assert.equal(legend.children[1].style.stroke,'#58ffb7');
    const frame=p.tick(2000);
    assert.equal(nearby(frame,79,-11,green).length,15);
    assert.ok(nearby(frame,79,-11,colors[1],23).length>=34);
    assert.equal(nearby(frame,99,-99,green).length,0);
  }
  await p.home([left,done]);
  p.tick(2000);
  await p.home([left]);
  assert.equal(p.elements.count.textContent,'写代码');
  assert.ok(nearby(p.tick(50),-79,-11,colors[3],26).length>=34);
  assert.equal(nearby(p.tick(850),79,-11,colors[1],25).length,0);
  assert.deepEqual(p.tick(1100).labels,['写代码']);
  assert.doesNotMatch(p.elements.note.textContent,/完成/);
});

test('last unread result survives a tab change, pause and expiration, then clears quietly',async()=>{
  const p=preview(),done=unread(right);
  await p.home([done,unread(left)]);
  assert.equal(p.elements.state.textContent,'0 个工作中 · 0 个等你答复 · 2 个已完成未读');
  p.tick(2000);
  await p.home([done]);
  assert.deepEqual(p.tick(1000).labels,['已完成未读']);
  assert.doesNotMatch(p.elements.state.textContent,/工作/);
  p.buttons[2].onclick();
  await p.respond({ok:true,windows:[],waiting:false},'quota');
  p.buttons[0].onclick();
  await p.home([done]);
  p.elements.pause.onclick();
  p.tick(4000);
  assert.equal(p.elements.count.textContent,'已完成未读');
  await p.home([done]);
  p.elements.pause.onclick();
  assert.deepEqual(p.tick(2000).labels,['已完成未读']);
  await p.home([]);
  assert.equal(p.elements.count.textContent,'待机');
  assert.deepEqual(p.tick(950).labels,['CODEX']);
});

test('unread nodes coexist with short errors and resuming a chat replaces its check',async()=>{
  const p=preview(),done=unread(right);
  await p.home([left,right]);
  p.tick(2000);
  await p.home([done],signal({A:'error'}));
  const hold=p.tick(1000);
  assert.equal(nearby(hold,79,-11,green).length,15);
  assert.ok(nearby(hold,-79,-11,red).length>=16);
  p.tick(1000);
  await p.home([done]);
  assert.deepEqual(p.tick(2000).labels,['已完成未读']);
  await p.home([right]);
  assert.deepEqual(p.tick(1000).labels,['测试']);
  assert.doesNotMatch(p.canvas['aria-label'],/未读/);
});

test('completion stays in its actual seat, then retracts and promotes the survivor',async()=>{
  const p=preview();
  await p.home([right,left]);
  p.tick(2000);
  await p.home([left],signal({B:'done'}));
  assert.equal(p.elements.count.textContent,'写代码');
  assert.equal(p.elements.actions.children.length,0);
  const hold=p.tick(1050);
  assert.ok(nearby(hold,79,-11,green).length>=12);
  assert.equal(nearby(hold,99,-99,green).length,0);
  assert.ok(nearby(hold,-79,-11,colors[3]).length>=17);
  assert.ok(nearby(p.tick(450),41,-10,green,26).length>0);
  const focus=p.tick(300);
  assert.equal(nearby(focus,79,-11,green).length,0);
  assert.ok(nearby(focus,-79,-11,colors[3],24).length>=10);
  p.tick(200);
  await p.home([left],signal({B:'done'}));
  assert.deepEqual(p.tick(900).labels,['写代码']);
});

test('two simultaneous results keep separate marks, cancellation does not imply success',async()=>{
  const p=preview();
  await p.home([left,right]);
  p.tick(2000);
  await p.home([],signal({A:'error',B:'done'}));
  const hold=p.tick(900);
  assert.ok(nearby(hold,-79,-11,red).length>=16);
  assert.ok(nearby(hold,79,-11,green).length>=12);
  p.tick(1100);
  await p.home([],signal({A:'error',B:'done'}));
  assert.deepEqual(p.tick(800).labels,['出错']);
  p.tick(1200);
  await p.home([left,right]);
  p.tick(2000);
  await p.home([right],signal({A:'stopped'},2));
  assert.deepEqual(p.tick(1000).labels,['测试']);
  assert.doesNotMatch(p.elements.note.textContent,/完成/);
});

test('new seats split out, waiting keeps its own colour, occupied seats use a corner badge',async()=>{
  const p=preview();
  await p.home([left,right]);
  p.tick(2000);
  const asking={...waiting,id:'Q',slot:0,color:7};
  await p.home([left,right,asking]);
  assert.equal(nearby(p.tick(100),0,-83,colors[7]).length,0);
  const final=p.tick(1100);
  assert.ok(nearby(final,0,-83,colors[7],25).length>=34);
  assert.ok(nearby(final,0,-83,colors[2],28).length>=40);
  p.tick(800);
  await p.home([left,right,working('thinking','C',0,4)],signal({Q:'done'}));
  const badge=p.tick(900);
  assert.equal(nearby(badge,0,-83,green).length,0);
  assert.ok(nearby(badge,99,-99,green).length>=12);
  assert.ok(nearby(badge,0,-83,colors[4],24).length>=34);
});

const travel=()=>Array.from({length:7},(_,i)=>'2026-11-'+(10+i));
const weekData={ok:true,week:[1,2,3,4,5,6,7],days:travel(),asof:1};
test('pointer and keyboard releases follow the menu immediately, with no long-press repeat',async()=>{
  const p=preview();
  const current=()=>p.buttons.filter(b=>b['aria-pressed']==='true').map(b=>b.dataset.scope);
  const tap=()=>{p.pointer('pointerdown');p.pointer('pointerup')};
  const key=(key,repeat=false)=>p.canvas.events.keydown({key,repeat,preventDefault(){}});
  assert.doesNotMatch(script('prism_live.html'),/双击|三击/);
  assert.deepEqual(p.buttons.map(b=>b.textContent),['Home','Token 用量','额度']);
  assert.deepEqual(current(),['chats']);
  await p.home();
  tap();
  assert.deepEqual(current(),['tokens']);
  assert.equal(p.elements.feedback.textContent,'单击 · Token 用量');
  assert.equal(p.elements.feedback.dataset.tip,'左右拖住逐日查看');
  await p.respond(weekData,'tokens');
  key('Enter');key('Enter',true);
  assert.deepEqual(current(),['quota']);
  assert.equal(p.elements.feedback.textContent,'单击 · 额度');
  assert.equal(p.elements.feedback.dataset.tip,'拖动查看重置倒计时');
  await p.respond({ok:true,windows:[]},'quota');
  key(' ');key(' ',true);
  assert.deepEqual(current(),['chats']);
  assert.equal(p.elements.feedback.dataset.tip,'拖动模拟倾斜，松开回正');
  await p.home();
  p.buttons[2].onclick();
  assert.equal(p.elements.feedback.textContent,'');
  assert.deepEqual(current(),['quota']);
  await p.respond({ok:true,windows:[]},'quota');
  tap();
  assert.deepEqual(current(),['chats']);
});
test('each rapid tap advances one tab even with pending data or a waiting chat',async()=>{
  const p=preview();
  await p.home([left,waiting]);
  const tap=()=>{p.pointer('pointerdown');p.pointer('pointerup')};
  tap();p.tick(100);tap();
  assert.equal(p.buttons[2]['aria-pressed'],'true');
  await p.respond(weekData,'tokens');
  assert.equal(p.elements.dates.hidden,true);
  p.tick(100);tap();
  assert.equal(p.buttons[0]['aria-pressed'],'true');
  await p.respond({ok:true,windows:[]},'quota');
  await p.home([left,waiting]);
  p.tick(500);
  assert.equal(p.buttons[0]['aria-pressed'],'true');
  assert.equal(p.elements.feedback.textContent,'单击 · Home');
  assert.equal(p.elements.count.textContent,'2 个并行会话');
});
const firstPage=colors.map((_,i)=>working('coding','T'+i,i,i));
const ninth={...waiting,id:'ninth',slot:5,color:1};

test('live preview honors the server language, then the browser, including labels and pending requests',async()=>{
  for(const [lang,browser,expected] of [
    ['en','zh-CN','en'],['zh-CN','en-US','zh-CN'],['','zh-TW','zh-CN'],['','fr-FR','en']
  ]){
    const p=preview(null,{lang,browser});
    const {elements,document,buttons}=p;
    assert.equal(document.documentElement.lang,expected);
    if(expected==='zh-CN')elements.lang.onclick();
    assert.equal(elements.lang.textContent,'中文');
    assert.equal(elements.lang.lang,'zh-CN');
    assert.equal(document.title,'Codex Prism · Live preview');
    assert.deepEqual(buttons.map(b=>b.textContent),['Home','Tokens','Weekly quota']);
    assert.equal(elements.tabs['aria-label'],'Display page');
    assert.equal(elements.dates['aria-label'],'View daily token usage');
    assert.equal(elements.actions['aria-label'],'Chat status by position');
    assert.equal(p.canvas['aria-label'],'Loading…');
    assert.equal(p.requests.length,1);
    await p.home([{...left,recent:true}]);
    assert.deepEqual(p.tick(1000).labels,['Recent · Coding']);
    assert.equal(elements.count.textContent,'Recent · Coding');
    assert.doesNotMatch([p.canvas['aria-label'],elements.feedback.dataset.tip,
      ...Object.values(elements).filter(el=>el!==elements.lang).map(el=>el.textContent)].join(' '),/\p{Script=Han}/u);
    elements.lang.onclick();
    assert.equal(elements.lang.textContent,'English');
    assert.equal(elements.count.textContent,'刚刚写代码');
    assert.equal(p.requests.length,0);
  }
});

test('language switches preserve the group, paused scene, unread marks and short result expiry',async()=>{
  const p=preview(null,{lang:'en'}),{elements}=p;
  await p.home([...firstPage,ninth,unread(right)]);
  assert.match(elements.note.textContent,/1 awaiting a reply in other groups/);
  assert.equal(elements.group.textContent,'Next group');
  elements.group.onclick();
  elements.pause.onclick();
  assert.equal(elements.actions.dataset.summary,'Question, Done (unread)');
  assert.equal(elements.actions.children[0].children[0].textContent,'Bottom left');
  assert.match(p.canvas['aria-label'],/10 parallel chats, 8 working · 1 awaiting a reply · 1 unread/);
  elements.lang.onclick();
  assert.equal(elements.pause.textContent,'播放动画');
  assert.equal(elements.actions.dataset.summary,'等你答复，已完成未读');
  assert.match(elements.note.textContent,/第 2 \/ 2 页/);
  elements.lang.onclick();
  assert.match(elements.note.textContent,/Group 2 \/ 2/);
  assert.equal(elements.pause.textContent,'Play');
  assert.equal(p.requests.length,0);
  p.tick(2000);
  await p.home([unread(right)]);
  p.hidden(true);
  p.hidden(false);
  p.labels.length=0;
  elements.lang.onclick();
  assert.deepEqual(p.labels,['已完成未读']);
  assert.equal(elements.count.textContent,'已完成未读');
  assert.equal(p.requests.length,1);
  await p.home([unread(right)]);
  elements.lang.onclick();
  assert.equal(p.labels.at(-1),'Done (unread)');
  p.tick(2000);
  await p.home([],notice('error'));
  assert.equal(elements.state.textContent,'1 failed');
  p.tick(1500);
  elements.lang.onclick();
  assert.equal(elements.state.textContent,'1 个出错');
  p.tick(2050);
  assert.equal(elements.count.textContent,'出错');
  p.tick(50);
  assert.equal(elements.count.textContent,'待机');
});

test('token dates stay pinned through translation and refresh, including in a negative UTC offset',async()=>{
  const p=preview(null,{lang:'en',timeZone:'America/Los_Angeles'}),{elements}=p;
  await p.home();
  p.pointer('pointerdown');p.pointer('pointerup');
  assert.equal(elements.feedback.textContent,'Tap · Tokens');
  elements.lang.onclick();
  assert.equal(elements.feedback.textContent,'单击 · Token 用量');
  const sample={...weekData,asof:Date.parse('2026-11-17T02:15:00Z')/1000,waiting:true,
    inputs:[1,1,2,2,4,5,6],outputs:[0,1,1,2,1,1,1]};
  await p.respond(sample,'tokens');
  const dates=elements.dates.children;
  dates[0].events.click();
  assert.match(elements.note.textContent,/本机时间 11 月 16 日 18:15/);
  elements.lang.onclick();
  assert.equal(p.buttons[1]['aria-pressed'],'true');
  assert.equal(dates[0]['aria-pressed'],'true');
  assert.equal(dates[0]['aria-label'],'2026-11-10, 1 token, Input 1 token, Output 0 tokens');
  assert.equal(elements.count.textContent,'11.10 1 token');
  assert.match(elements.note.textContent,/Local time Nov 16, 18:15/);
  assert.match(p.canvas['aria-label'],/7-day total 28 tokens, A chat needs your reply/);
  assert.equal(p.requests.length,0);
  assert.deepEqual(readout(p.tick(2000)).slice(0,8),['11.10 TOKENS','1','Input','Output','1','0','7-day total','28']);
  await p.respond({...sample,week:[9,2,3,4,5,6,7]},'tokens');
  assert.equal(elements.count.textContent,'11.10 9 tokens');
  p.pointer('pointerdown');p.pointer('pointermove',100,120);
  p.tick(100);
  elements.lang.onclick();
  assert.equal(elements.count.textContent,'11.15 6 Token');
  p.tick(900);
  assert.equal(elements.count.textContent,'11.14 5 Token');
});

test('quota uses the local zone for both languages and preserves the active countdown',async()=>{
  for(const [timeZone,en,zh] of [
    ['Asia/Kathmandu','Dec 28, 06:45','12 月 28 日 06:45'],
    ['America/Los_Angeles','Dec 27, 17:00','12 月 27 日 17:00']
  ]){
    const p=preview(null,{lang:'en',timeZone}),{elements}=p;
    await p.home();
    p.buttons[2].onclick();
    const data={ok:true,status:'stale',observedAt:'2026-12-27T23:00:00Z',windows:[
      {windowMinutes:10080,status:'observed',remainingPercent:72,resetsAt:'2026-12-28T01:00:00Z'}
    ]};
    await p.respond(data,'quota');
    assert.equal(elements.state.textContent,'Resets '+en);
    assert.match(elements.health.textContent,/over 5 minutes/);
    assert.deepEqual(p.tick(600).labels,['WEEK LEFT','Reset '+en]);
    elements.lang.onclick();
    assert.deepEqual(p.tick(50).labels,['本周剩余',zh+' 重置']);
    p.pointer('pointerdown');p.pointer('pointermove',150,170);p.tick(500);
    assert.equal(elements.state.textContent,'距重置 59M 59S');
    elements.lang.onclick();
    assert.equal(elements.state.textContent,'Resets in 59M 59S');
    assert.equal(p.buttons[2]['aria-pressed'],'true');
    assert.deepEqual(p.tick(200).labels,['WEEK LEFT','RESET IN','59M 59S']);
    p.pointer('pointerup',150,170);p.tick(400);
    assert.equal(elements.state.textContent,'Resets '+en);
  }
});

test('collector diagnostics, connection failures and loading states translate without another fetch',async()=>{
  const p=preview(null,{lang:'en'}),{elements}=p;
  await p.respond({ok:false,error:'暂时无法读取本机 Codex 索引'});
  assert.match(elements.state.textContent,/local Codex index/);
  elements.lang.onclick();
  assert.equal(elements.state.textContent,'暂时无法读取本机 Codex 索引');
  elements.lang.onclick();
  p.tick(2000);
  await p.respond({ok:false,error:'未知内部错误'});
  assert.equal(p.canvas['aria-label'],'Status unavailable');
  p.tick(2000);
  await p.respond(null,'chats',false);
  assert.match(elements.state.textContent,/Connection lost/);
  p.buttons[2].onclick();
  await p.respond({ok:false,error:'暂时无法读取本机额度记录',waiting:true},'quota');
  assert.equal(p.canvas['aria-label'],'Could not read local quota records, A chat needs your reply');
  p.buttons[1].onclick();
  await p.respond({ok:false,loading:true},'tokens');
  assert.match(elements.state.textContent,/Counting local tokens/);
  elements.lang.onclick();
  assert.equal(elements.state.textContent,'正在汇总本机 Token 记录');
  assert.equal(p.requests.length,0);
});

test('a hidden ninth question keeps its compass and the next group stays selected',async()=>{
  const p=preview(),all=[...firstPage,ninth];
  await p.home(all);
  const start=p.tick(1000);
  assert.ok(nearby(start,-98,-96,colors[2],3).length);
  assert.ok(nearby(start,-106.5,-87.5,colors[1],2).length);
  assert.match(p.elements.note.textContent,/其他组还有 1 个等你答复/);
  assert.match(p.elements.note.textContent,/下一组/);
  p.elements.group.onclick();
  assert.equal(p.elements.count.textContent,'9 个并行会话');
  assert.match(p.elements.note.textContent,/第 2 \/ 2 页/);
  assert.equal(p.elements.actions.children[0].children[0].textContent,'左下');
  assert.equal(nearby(p.tick(1000),-98,-96,colors[2],3).length,0);
  for(let i=0;i<3;i++){await p.home(all);p.tick(2000)}
  assert.match(p.elements.note.textContent,/第 2 \/ 2 页/);
  p.elements.group.onclick();
  assert.match(p.elements.note.textContent,/第 1 \/ 2 页/);
  assert.match(p.elements.note.textContent,/其他组还有 1 个等你答复/);
  await p.home([...firstPage,working('coding',ninth.id,5,1)]);
  assert.doesNotMatch(p.elements.note.textContent,/其他组还有/);
});

test('a single tap from quota goes to Home without shifting groups, even for pending questions',async()=>{
  const p=preview(),all=[...firstPage,ninth];
  all[1]={...waiting,id:'earlier',slot:1,color:7};
  await p.home();
  p.buttons[2].onclick();
  await p.respond({ok:false,waiting:true,waitSlot:1,waitColor:7},'quota');
  assert.ok(nearby(p.tick(200),-89.5,-104.5,colors[7],2).length);
  p.pointer('pointerdown');p.pointer('pointerup');
  await p.home(all);
  assert.equal(p.buttons[0]['aria-pressed'],'true');
  assert.match(p.elements.note.textContent,/第 1 \/ 2 页/);
  assert.doesNotMatch(p.canvas['aria-label'],/双击|三击/);
  assert.ok(nearby(p.tick(100),-106.5,-87.5,colors[1],2).length);
  p.elements.group.onclick();
  assert.match(p.elements.note.textContent,/第 2 \/ 2 页/);
  assert.ok(nearby(p.tick(100),-89.5,-104.5,colors[7],2).length);
});

test('quota tilt counts down to the observed weekly reset and releases to the local timestamp',async()=>{
  const p=preview();
  await p.home();
  p.buttons[2].onclick();
  const quota=s=>p.respond({ok:true,windows:[{windowMinutes:10080,status:'observed',remainingPercent:89,
    resetsAt:new Date(instant+s*1000).toISOString()}]},'quota');
  await quota(6*86400+19*3600+300);
  p.pointer('pointerdown');
  p.pointer('pointermove',150,160);
  const data=p.tick(1000);
  assert.deepEqual(data.labels,['本周剩余','RESET IN','6D 19H']);
  const [title,label,clock]=data.words;
  assert.ok(!title.top&&!title.lift&&!label.top&&!label.lift);
  assert.ok(clock.top==='#fff'&&clock.lift>0&&!clock.blur);
  assert.ok(data.particles.some(d=>d.raised&&d.tint==='#ffad3a'));
  assert.ok(data.particles.some(d=>d.raised&&d.tint==='#fff3a0'));
  const end=data.particles.filter(d=>Math.hypot(d.x,d.y)>75&&d.raised);
  assert.equal(end.length,1);
  assert.equal(end[0].tint,'#fff3a0');
  p.tick(1000);
  await quota(4850);
  assert.equal(p.elements.state.textContent,'距重置 1H 20M');
  p.tick(2000);
  await quota(75);
  assert.deepEqual(p.tick(1000).labels,['本周剩余','RESET IN','1M 10S']);
  p.pointer('pointerup',150,160);
  assert.ok(p.tick(300).labels.includes('RESET IN'));
  assert.deepEqual(p.tick(50).labels,['本周剩余','12 月 28 日 00:01 重置']);
  assert.equal(p.buttons[2]['aria-pressed'],'true');
  p.tick(650);
  await p.respond({ok:true,windows:[]},'quota');
  p.pointer('pointerdown');p.pointer('pointermove',120,120);
  const missing=p.tick(600);
  assert.deepEqual(missing.labels,['本周剩余','暂无数据']);
  assert.ok(missing.words.every(w=>!w.lift)&&missing.particles.every(d=>!d.raised));
});

test('Token summary matches the reference values and leaves the original trend unobstructed',async()=>{
  const p=preview();
  await p.home();
  p.buttons[1].onclick();
  const sample={...weekData,week:[0,0,0,0,0,0,19708050],inputs:[0,0,0,0,0,0,19610000],outputs:[0,0,0,0,0,0,98050]};
  await p.respond(sample,'tokens');
  const frame=p.tick(2000);
  assert.deepEqual(readout(frame).slice(0,8),['今日 TOKEN 用量','19.71M','输入','输出','19.61M','98.05K','近 7 天合计','19.71M']);
  const [title,inLabel,outLabel,input,output,trend,weekly]=frame.words;
  assert.ok(input.top==='#fff'&&input.lift===output.lift&&input.lift>weekly.lift&&weekly.lift>0);
  assert.ok(frame.words.every(w=>w.blur===0));
  assert.ok([title,inLabel,outLabel,trend,...frame.words.slice(7)].every(w=>!w.top&&!w.lift));
  assert.ok(frame.particles.filter(d=>d.y<40).every(d=>d.raised===(d.y<-40)));
  assert.deepEqual(frame.particles.filter(d=>d.y>=60&&d.raised).map(d=>[d.x,d.tint]),[[96,'#fff3a0']]);
  assert.ok(frame.words.slice(0,5).every(word=>word.align==='center'));
  assert.equal(title.x,0);
  assert.equal(title.ink,inLabel.ink);
  assert.equal(outLabel.ink,'#d3aa6b');
  assert.equal(input.ink,output.ink);
  assert.ok(input.x===-54&&input.x===inLabel.x);
  assert.ok(output.x===54&&output.x===outLabel.x&&input.x+input.maxWidth<output.x);
  assert.ok(input.y===output.y&&input.y+30<trend.y);
  const separator=frame.particles.filter(p=>p.y>-40&&p.y<40);
  assert.equal(separator.length,9);
  assert.ok(separator.every(p=>p.x===0&&p.tint===colors[3]));
  assert.ok(separator[4].alpha>separator[0].alpha);
  const white=frame.particles.filter(p=>p.tint==='#c1edff');
  assert.equal(white.filter(p=>p.x<60).length,1,'single white decimal');
  assert.ok(white.filter(p=>p.x>60).length>=16,'white suffix');
  assert.match(p.canvas['aria-label'],/^Token 用量，今日 19,708,050 Token，输入 19,610,000 Token，输出 98,050 Token/);
  await p.respond({...sample,week:[0,0,0,0,0,0,108080000],waiting:true,waitSlot:5,waitColor:1},'tokens');
  const alert=p.tick(100);
  assert.equal(readout(alert)[1],'108.08M');
  assert.ok(nearby(alert,-98,-101,colors[2],3).length);
  assert.equal(alert.words[0].x,0);
  assert.ok(alert.particles.filter(p=>p.y>-81).every(p=>Math.hypot(p.x+98,p.y+101)>19));
  p.buttons[0].onclick();
  await p.home();
  const idle=p.tick(1000);
  assert.ok(idle.words.every(w=>!w.lift)&&idle.particles.every(d=>!d.raised));
});

test('hover, pinned day and live refresh update both subtotals together, including zero and unknown',async()=>{
  const p=preview();
  await p.home();
  p.buttons[1].onclick();
  const sample={...weekData,week:[999995,2,3,4,5,6,7],inputs:[999995,0,1,2,3,4,null],outputs:[0,2,2,2,2,2,0]};
  await p.respond(sample,'tokens');
  const current=p.tick(100);
  assert.deepEqual(readout(current).slice(0,6),['今日 TOKEN 用量','7','输入','输出','--','0']);
  assert.equal(current.words[3].lift,0);
  assert.ok(current.words[4].lift>0);
  const dates=p.elements.dates.children;
  dates[0].events.click();
  const selected=p.tick(100);
  assert.deepEqual(readout(selected).slice(0,6),['11.10 TOKEN 用量','1.00M','输入','输出','1.00M','0']);
  assert.ok(!selected.words[0].top&&!selected.words[0].lift);
  assert.deepEqual(selected.particles.filter(d=>d.y>=60&&d.raised).map(d=>[d.x,d.tint]),[[-96,'#fff3a0']]);
  dates[1].events.pointerenter({pointerType:'mouse'});
  assert.deepEqual(readout(p.tick(100)).slice(0,6),['11.11 TOKEN 用量','2','输入','输出','0','2']);
  p.elements.dates.events.pointerleave();
  assert.equal(p.tick(1700).labels[0],'11.10 TOKEN 用量');
  await p.respond({...sample,inputs:[1],outputs:null},'tokens');
  assert.deepEqual(readout(p.tick(2000)).slice(0,6),['11.10 TOKEN 用量','1.00M','输入','输出','--','--']);
  await p.respond(weekData,'tokens');
  assert.deepEqual(readout(p.tick(100)).slice(0,6),['11.10 TOKEN 用量','1','输入','输出','--','--']);
});

test('stale data shows its date and failed or loading snapshots retain no old readings',async()=>{
  const p=preview();
  await p.home();
  p.buttons[1].onclick();
  await p.respond({...weekData,stale:true,inputs:weekData.week,outputs:[0,0,0,0,0,0,0]},'tokens');
  assert.deepEqual(readout(p.tick(2000)).slice(0,6),['11.16 TOKEN 用量','7','输入','输出','7','0']);
  assert.match(p.elements.health.textContent,/上次记录/);
  for(const snapshot of [{ok:false,loading:true},{ok:false},{...weekData,week:[]}]){
    await p.respond(snapshot,'tokens');
    const missing=p.tick(2000);
    assert.deepEqual(readout(missing),['TOKEN 用量','--','输入','输出','--','--']);
    assert.ok(missing.words.every(w=>!w.lift)&&missing.particles.every(d=>!d.raised));
    assert.equal(p.elements.dates.hidden,true);
    assert.doesNotMatch(p.canvas['aria-label'],/11\.16/);
  }
});

test('token tilt browses from either end, reverses through centre and preserves direct day clicks',async()=>{
  const p=preview();
  await p.home();
  p.buttons[1].onclick();
  await p.respond({...weekData,inputs:[0,0,1,2,3,3,4],outputs:[1,2,2,2,2,3,3]},'tokens');
  const dates=p.elements.dates.children;
  dates[2].events.click();
  assert.equal(p.elements.count.textContent,'11.12 3 Token');
  p.pointer('pointerdown');
  p.pointer('pointermove',100,120);
  assert.deepEqual(readout(p.tick(50)).slice(0,6),['11.12 TOKEN 用量','3','输入','输出','1','2']);
  const tilted=p.tick(900);
  assert.deepEqual(readout(tilted).slice(0,6),['11.15 TOKEN 用量','6','输入','输出','3','3']);
  assert.deepEqual(tilted.particles.filter(d=>d.y>=60&&d.raised).map(d=>[d.x,d.tint]),[[64,'#50ffdf']]);
  assert.equal(dates[5]['aria-pressed'],'true');
  assert.deepEqual(readout(p.tick(50)).slice(0,6),['11.14 TOKEN 用量','5','输入','输出','3','2']);
  p.pointer('pointermove',150,120);
  p.tick(150);
  p.pointer('pointermove',200,120);
  p.tick(100);
  assert.equal(p.elements.count.textContent,'11.15 6 Token');
  p.pointer('pointerup',200,120);
  assert.equal(p.tick(300).labels[0],'11.15 TOKEN 用量');
  assert.deepEqual(readout(p.tick(50)).slice(0,6),['今日 TOKEN 用量','7','输入','输出','4','3']);
  assert.equal(dates[6]['aria-pressed'],'true');
  p.pointer('pointerdown');p.pointer('pointermove',200,120);
  p.tick(100);
  assert.equal(p.elements.count.textContent,'11.10 1 Token');
  p.tick(300);
  await p.respond({...weekData,week:[1234,2,3,4,5,6,7]},'tokens');
  assert.equal(p.elements.count.textContent,'11.10 1,234 Token');
  p.tick(600);
  assert.equal(p.elements.count.textContent,'11.11 2 Token');
  p.pointer('pointermove',150,120);
  p.tick(350);
  assert.equal(p.elements.count.textContent,'今日 7 Token');
  p.pointer('pointerup');
  dates[1].events.click();p.tick(1000);
  assert.equal(p.elements.count.textContent,'11.11 2 Token');
  assert.equal(p.buttons[1]['aria-pressed'],'true');
});

test('holding a tilt stops at the boundary and a tab change cancels inspection timers',async()=>{
  const p=preview();
  await p.home();
  p.buttons[1].onclick();
  await p.respond(weekData,'tokens');
  p.pointer('pointerdown');p.pointer('pointermove',90,120);
  for(let i=0;i<3;i++){p.tick(2000);await p.respond(weekData,'tokens')}
  assert.equal(p.elements.count.textContent,'11.10 1 Token');
  p.pointer('pointermove',180,120);
  p.buttons[0].onclick();
  await p.home([waiting]);
  assert.deepEqual(p.tick(1100).labels,['等你答复']);
  assert.equal(p.elements.count.textContent,'等你答复');
});

test('non-Home pages show a live amber dot independently of data availability',async()=>{
  const p=preview();
  await p.home();
  p.buttons[2].onclick();
  await p.respond({ok:true,windows:[],waiting:true},'quota');
  assert.ok(nearby(p.tick(2000),101,-102,colors[2]).length>=17);
  await p.respond({ok:true,windows:[],waiting:false},'quota');
  assert.equal(nearby(p.tick(100),101,-102,colors[2]).length,0);
  p.buttons[1].onclick();
  await p.respond({ok:false,loading:true,waiting:true},'tokens');
  assert.ok(nearby(p.tick(2000),101,-102,colors[2]).length>=17);
  await p.respond({ok:true,waiting:false,week:[1,2,3,4,5,6,7],days:travel(),levels:'1'.repeat(365),asof:1},'tokens');
  assert.equal(nearby(p.tick(100),101,-102,colors[2]).length,0);
  assert.equal(p.buttons[1]['aria-pressed'],'true');
});

test('drag preserves Home parallax and keeps the Token reading flat, independent of a tap',async()=>{
  for(const tasks of [[],[left],[left,right],null]){
    const p=preview();
    await p.home(tasks||[]);
    if(!tasks){
      p.buttons[1].onclick();
      await p.respond({ok:true,week:[1,2,3,4,5,6,7],days:travel(),levels:'1'.repeat(365),asof:1},'tokens');
    }
    p.tick(1000);
    p.elements.pause.onclick();
    const signature=frame=>frame.particles.slice(0,800).map(q=>[q.x.toFixed(2),q.y.toFixed(2)]).join('|');
    p.pointer('pointerdown');
    const rest=p.tick(50),initial=signature(rest),caption=rest.labels.join('|');
    p.pointer('pointermove',330,250);
    const tilted=p.tick(450);
    if(tasks){
      assert.notEqual(signature(tilted),initial);
      assert.equal(tilted.labels.join('|'),caption);
    }else{
      assert.deepEqual(readout(tilted).slice(0,2),['11.10 TOKEN 用量','1']);
    }
    p.pointer('pointerup',330,250);
    p.tick(1600);
    p.pointer('pointerdown');
    const restored=p.tick(50);
    assert.equal(signature(restored),initial);
    assert.equal(restored.labels.join('|'),caption);
    p.pointer('pointerup');
    assert.equal(p.buttons[tasks?1:2]['aria-pressed'],'true');
  }
});
