// Canvas renderer shared by the live Codex status window. Coordinates are in prism space.
'use strict';
// Clockwise from twelve. Both slot and colour are assigned by ChatSlots.
const prismChatColors=['#24ffd9','#b175ff','#ffb642','#3dc4ff','#ff4c87','#40ff95','#ff6c20','#757eff'];
const prismPosition=['上方','右上','右侧','右下','下方','左下','左侧','左上'];
// The canvas and its legend use the same geometry and colors.
// The legend uses a still outline of the same infinity path.
function infinityPoint(a){return [14.6*Math.sin(a),7.2*Math.sin(2*a)]}
const prismAction = (() => {
const mix=(a,b,t)=>a+(b-a)*t;
function alongPath(path,n){
 const lengths=[0];
 for(let i=1;i<path.length;i++)lengths.push(lengths[i-1]+Math.hypot(path[i][0]-path[i-1][0],path[i][1]-path[i-1][1]));
 return Array.from({length:n},(_,i)=>{
  const u=i/(n-1)*lengths[lengths.length-1];
  let j=1;
  while(j<path.length-1&&lengths[j]<u)j++;
  const h=(u-lengths[j-1])/(lengths[j]-lengths[j-1]);
  return [mix(path[j-1][0],path[j][0],h),mix(path[j-1][1],path[j][1],h)]
 })
}

 const {sin,cos}=Math,tau=2*Math.PI;
 const ring=(x,y,r,n)=>Array.from({length:n+1},(_,i)=>[x+r*cos(tau*i/n),y+r*sin(tau*i/n)]);
 function mark(label,hue,color,...paths){
  return {label,hue,color,paths,points:paths.flat()}
 }
 const actions={
  coding:mark('写代码',17,'#68f2d9',
   alongPath([[-8,-7],[-15,0],[-8,7]],7),alongPath([[4,-10],[-4,10]],7),alongPath([[8,-7],[15,0],[8,7]],7)),
  testing:mark('测试',16,'#ffd183',
   alongPath([[-5,-11],[5,-11]],5),alongPath([[-3,-11],[-3,-3],[-10,10],[10,10],[3,-3],[3,-11]],16)),
  waiting:mark('等你答复',16,'#ffbd54',
   alongPath([[-7,-5],[-6,-9],[-3,-11],[2,-11],[6,-9],[7,-5],[5,-1],[0,3],[0,5]],18),[[0,10],[0,11]]),
  done:mark('完成',14,'#58ffb7',alongPath([[-10,0],[-3,7],[11,-8]],15)),
  error:mark('出错',18,'#ff4959',alongPath([[-9,-9],[9,9]],10),alongPath([[-9,9],[9,-9]],10)),
  thinking:mark('思考',2,'#87defe',...[-9,0,9].map(x=>ring(x,0,1.38,5))),
  working:mark('工作中',12,'#b4e9ff',Array.from({length:27},(_,i)=>infinityPoint(tau*i/26)))
 };
 const englishActions={working:'Working',thinking:'Thinking',coding:'Coding',testing:'Testing',
  waiting:'Question',done:'Done',error:'Error'};
 for(const [kind,mark] of Object.entries(actions)){
  mark.kind=kind;
  mark.en=englishActions[kind]
 }
 const unread={...actions.done,label:'已完成未读',en:'Done (unread)'};
 return task=>{
  if(task.state==='done'&&task.unread)return unread;
  if(['waiting','done','error'].includes(task.state))return actions[task.state];
  return ['thinking','coding','testing'].includes(task.activity)?actions[task.activity]:actions.working
 }
})();

function createPrism(cv,dates) {
const root=cv.parentElement,g=cv.getContext('2d',{alpha:false});
let english=false;
let job=0,playing=!matchMedia('(prefers-reduced-motion: reduce)').matches;
let tab=0, quotaValue=null, quotaReset='', countdown='';
let tokenPanel=null,solo=null,badge=null,waitingElsewhere=false,waitSlot,waitColor;
const tau=Math.PI*2,{sin,cos,sqrt,abs,max,min,pow,floor,round}=Math,clip=(v,lo=0,hi=1)=>max(lo,min(hi,v)),mix=(x,y,t)=>x+(y-x)*t;
const ease=t=>{t=clip(t);return t*t*t*(10+t*(-15+6*t))};
const tones=['#a8daff','#c0b1ff','#62e7dc','#ffd092','#97befa','#ffb954','#6effcf','#ff8a88'];
const style={size:1.045,light:1.48,speed:1,glass:1};
let t=1.8,age=6,duration=1.04,drag=null,lastTime=0,userYaw=0,goYaw=0,goPitch=0,extraPitch=0;
const mk=()=>document.createElement('canvas');
let W,H,D,S,screenX,screenY;
const bg=mk(),lightMap=mk(),art=mk();
const ctx=art.getContext('2d');
let seed=12040;
const rnd=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);
const N=178,dots=[]; // The quota glyph, ring and tracers have their own budget.
const palette=['#1977ff','#269dff','#66d9ff','#24efea','#72ffbb','#fff3a0','#ffad3a','#ff6d22','#ff3f27','#ff4b6a','#af78ff','#8088ff','#abedff','#efffff','#23ffae','#ba87ff','#ffbc53','#50ffdf','#ff2638'];
const chatHue=palette.length;
palette.push(...prismChatColors);
const ice=palette.length,blue=ice+1;
palette.push('#c1edff','#2189ff');
const rgb=hex=>[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16));
const col=(hex,a)=>'rgba('+rgb(hex).join(',')+','+a+')';
function radial(c,x,y,rx,ry,color,opacity){
 c.save();c.translate(x,y);c.scale(rx,ry);
 const f=c.createRadialGradient(0,0,0,0,0,1);f.addColorStop(0,col(color,opacity));f.addColorStop(.4,col(color,opacity*.5));f.addColorStop(1,col(color,0));c.fillStyle=f;c.fillRect(-1,-1,2,2);c.restore()
}
function lin(c,x,y,x2,y2,cs){
 const v=c.createLinearGradient(x,y,x2,y2);cs.forEach((a,i)=>v.addColorStop(i/(cs.length-1),a));return v
}
function polygon(c,p,fill,stroke,width=1){
 c.beginPath();p.forEach((xy,i)=>i?c.lineTo(...xy):c.moveTo(...xy));
 if(fill){c.closePath();c.fillStyle=fill;c.fill()}
 if(stroke){c.lineWidth=width;c.strokeStyle=stroke;c.stroke()}
}
function lightSprite(hex,edge){
 const el=mk();el.width=el.height=112;const c=el.getContext('2d');
 const core=rgb(hex).map(v=>round(mix(v,255,.59)));
 const grad=c.createRadialGradient(56,56,0,56,56,56);
 [[0,'rgba('+core.join(',')+',1)'],[.082,col(hex,.99)],[.129,col(hex,.91)],[.165,col(hex,.54)],[.245,col(hex,.24)],[.39,col(hex,.11)],[.67,col(hex,.037)],[1,col(hex,0)]].forEach(([p,q])=>grad.addColorStop(p,q));
 c.fillStyle=grad;c.fillRect(0,0,112,112);
 if(edge){
  // A 10px shift in the sprite projects to 2–3px on the data panel.
  // Stack the bevel inside a single sprite to keep each decimal distinct.
  c.beginPath();c.arc(60,63,9.3,0,tau);c.fillStyle=edge;c.fill();
  c.beginPath();c.arc(58,58,9.3,0,tau);c.fillStyle=lin(c,49,55,66,63,[hex,edge]);c.fill();
  const face=c.createRadialGradient(52.5,49.5,0,55,53,9.3);
  face.addColorStop(0,'#fff');face.addColorStop(.36,'rgb('+core.join(',')+')');
  face.addColorStop(.84,hex);face.addColorStop(1,col(hex,.9));
  c.beginPath();c.arc(55,53,9.3,0,tau);c.fillStyle=face;c.fill()
 }
 return el
}
const sprites=palette.map(hex=>lightSprite(hex));
const raisedSprites={};
for(const [h,edge] of [[6,'#b94508'],[5,'#d56812'],[17,'#148f87'],[chatHue+3,'#1053c1'],[ice,'#377dc2']]){
 raisedSprites[h]=lightSprite(palette[h],edge)
}
function environment(){
 bg.width=cv.width;bg.height=cv.height;
 const c=bg.getContext('2d'),w=W/S,h=H/S,l=-screenX/S,u=-screenY/S;
 c.setTransform(D*S,0,0,D*S,screenX*D,screenY*D);
 c.fillStyle=lin(c,0,u,0,u+h,['#100e11','#34251c','#221915','#110f12','#0c0c10']);c.fillRect(l-2,u-2,w+4,h+4);
 radial(c,-245,-72,270,245,'#a25d26',.36);
 radial(c,221,-22,221,265,'#bb7443',.44);
 radial(c,-40,4,232,198,'#060a13',.76);
 function bokeh(x,y,r,clr,alpha){
  const f=c.createRadialGradient(x,y,r*.24,x,y,r*1.36);
  f.addColorStop(0,col(clr,alpha*.72));f.addColorStop(.43,col(clr,alpha));f.addColorStop(.77,col(clr,alpha*.23));f.addColorStop(1,col(clr,0));c.fillStyle=f;c.fillRect(x-r*1.38,y-r*1.38,r*2.76,r*2.76)
 }
 c.globalCompositeOperation='lighter';
 radial(c,250,-22,113,154,'#fda448',.18);
 [[238,-4,37,'#ffa856',.35],[272,-37,27,'#ff9844',.29],[253,21,19,'#ffbc6f',.25],[225,-71,10,'#ffbf7d',.14],[224,-112,12,'#ffad5d',.07],[-230,-79,21,'#ff9a41',.27],[-255,-46,10,'#f48244',.31],[-263,-94,34,'#ffa148',.14],[-185,46,32,'#649dfc',.18],[-218,42,12,'#44a3ef',.22],[-287,51,19,'#c5683d',.21],[285,83,11,'#ff7d3e',.2]].forEach(p=>bokeh(...p));
 c.globalCompositeOperation='source-over';
 const horizon=93;c.fillStyle=lin(c,0,horizon-35,0,horizon+110,['#120f1100','#201b1b','#2b211c','#191618','#101014']);c.fillRect(l-2,horizon-35,w+4,h+45);
 radial(c,230,119,170,48,'#ed883c',.16);radial(c,-231,113,134,37,'#5b7ca8',.2);
 seed=419;
 for(let i=0;i<220;i++){const y=106+rnd()*130,x=l+rnd()*w;polygon(c,[[x,y],[x+30+rnd()*204,y+rnd()*.9]],null,i%2?'#ffc59509':'#0303031a',.15+rnd()*.62)}
 radial(c,12,162,255,47,'#030308',.94);radial(c,12,163,167,25,'#040308',.92);
 const a=c.createImageData(160,160);for(let i=0;i<a.data.length;i+=4){const n=rnd()>.5?255:0;a.data[i]=a.data[i+1]=a.data[i+2]=n;a.data[i+3]=rnd()*6}
 lightMap.width=lightMap.height=160;lightMap.getContext('2d').putImageData(a,0,0);
 c.resetTransform();c.fillStyle=c.createPattern(lightMap,'repeat');c.fillRect(0,0,bg.width,bg.height);
}
const digits=['1e/33/33/33/33/33/1e','0c/1c/0c/0c/0c/0c/1e','1e/33/03/06/0c/18/3f','1e/33/03/0e/03/33/1e','06/0e/16/26/3f/06/06','3f/30/3e/03/03/33/1e','1e/30/30/3e/33/33/1e','3f/03/06/0c/18/18/18','1e/33/33/1e/33/33/1e','1e/33/33/1f/03/03/1e','31/31/02/04/08/13/13'];
let glyph=[];
function genGlyph(){
 if(quotaValue==null){
  glyph=[-19,19].flatMap(x=>Array.from({length:6},(_,i)=>[x+(i-2.5)*4.6,0,false]));
  return
 }
 const ns=String(Math.round(quotaValue)).split('').map(Number);ns.push(10);glyph=[];
 const unit=ns.length===4?5.34:ns.length===3?6.95:8.05;
 ns.forEach((n,j)=>{
  digits[n].split('/').forEach((row,y)=>{
   for(let x=0;x<6;x++)if(parseInt(row,16)&(32>>x)){
    const per=n===10;glyph.push([(x-2.5)*(per?.82:1)*unit+(j-(ns.length-1)/2)*7.5*unit,(y-3)*(per?.95:1.25)*unit+(per?5:0),per]);
   }
  })
 })
}
// V2. Eleven fireflies assemble a >_ prompt. Keep each luminous tip,
// tail and strut in its own slot during interrupted Home transitions.
const idleCloud=[];
let idleStart=t;
const nests=[[-60,-48,-17],[-24,-45,20],[-76,-6,47],[-6,3,-35],[-50,36,-62],[-13,53,32],[-77,54,-5],
             [24,-29,-43],[63,-53,44],[67,13,-9],[44,47,38]];
function fireflies(){
 // The design and the C3 express angles in 1/65536 turns. Start on the
 // chosen frame (4.55 s) even if reduced motion is enabled.
 const rad=tau/65536,phase=floor((round((t-idleStart)*1000)+4550)%16000*65536/16000);
 const sn=a=>sin(a*rad),cs=a=>cos(a*rad);
 const soft=x=>{x=clip(x);return x*x*(3-2*x)};
 const bell=x=>clip(x)**4;
 const mint=chatHue,lilac=chatHue+1,sky=chatHue+3,violet=chatHue+7;
 const yaw=Math.trunc(5100*sn(phase*2+16800)-480),pitch=Math.trunc(3850+880*cs(2*phase-18000)),roll=Math.trunc(-140+470*sn(phase+7000));
 const ca=cs(yaw),sa=sn(yaw),cb=cs(pitch),sb=sn(pitch),cr=cs(roll),sr=sn(roll);
 const cy=cos(userYaw),sy=sin(userYaw),cp=cos(extraPitch),sp=sin(extraPitch);
 const bob=-3+3*sn(3*phase-14440),drift=12*sn(2*phase-16500);
 let count=0;
 function project(x,y,z,size,hue,power){
  const X=cy*x+sy*z,w=cy*z-sy*x,Y=cp*y-sp*w,Z=cp*w+sp*y;
  const lens=344/(344-Z),u=X*lens,v=Y*lens;
  const fade=soft((111-abs(u))/14)*soft((93-abs(v))/16);
  const light=fade*(.37+1.01*clip((Z+120)/220));
  const p=idleCloud[count]||(idleCloud[count]={flat:1,fixed:1});
  p.x=u;p.y=v-10;p.z=Z;p.sz=size*lens;p.hue=hue;
  p.amp=power<3?0:floor(power*light)/192;
  count++
 }
 function world(x,y,z,f){
  const X=x*ca+z*sa,w=z*ca-x*sa,Y=y*cb-w*sb,k=.18+.82*f;
  return [mix(x,cr*X-sr*Y,k),mix(y,cr*Y+sr*X,k)+bob,mix(z,cb*w+sb*y,k)+drift]
 }
 function track(time,i){
  const a=i*25033,u=i<7?i/6:(i-7)/3,[x,y,z]=nests[i];
  const f=soft((.34-cs(time+16700-i*859))*.997),k=4*f*(1-f),breath=1+.041*sn(3*time-14440);
  return {
   x:mix(x+12*sn(time+a)+8*sn(2*time+3*a),(i<7?-62+43*(1-abs(2*u-1)):6+58*u)*breath,f)+15*k*sn(a-time),
   y:mix(y+12*cs(2*time+3*a)+3*sn(3*time-a),(i<7?76*u-38:38)*breath,f)+13*k*cs(a+time),
   z:mix(z+31*sn(time+2*a),(i<7?16+8*sn(floor(32768*u)):21-9*u)*breath,f)+44*k*cs(a-2*time),f
  }
 }
 for(let i=0;i<66;i++){
  const a=i*25033,key=bell(.5+.5*cs(3*phase+a)),z=85*sn(a*2+7600)-42,r=1-z/350;
  const x=90*sn(a)+9*sn(phase-a),y=74*cs(3*a+4200)+6*cs(2*phase+a);
  project(x*r,y*r,z,1+.63*key,i%6?sky:mint,soft((x*x+1.25*y*y-1300)/2800)*(33+63*key))
 }
 const flies=nests.map((_,i)=>track(phase,i));
 for(const [i,p] of flies.entries()){
  const {x,y,z,f}=p,hue=i<7?sky:mint,amp=soft((f-.39)*1.68);
  for(let k=0;k<=8;k++){
   project(...world(x,y,z-4*k*amp,f),k===8?1.75:1.14,k===8?lilac:blue,
    amp*(k===8?116:64+20*cs(phase*4-k*4000-1100*i)))
  }
  if(i===6||i===10)continue;
  const q=flies[i+1],joint=soft((f*q.f-.56)*2.27);
  for(let k=1;k<8;k++){
   const r=k/8,X=mix(x,q.x,r),Y=mix(y,q.y,r),Z=mix(z,q.z,r);
   const glint=bell(.5+.5*cs(4*phase-i*6350-floor(r*6350)));
   project(...world(X,Y,Z,f),1.45+.24*glint,hue,joint*(79+53*glint));
   project(...world(X,Y,Z-32*joint,f),1.25,i<7?violet:blue,joint*84);
   if(k%2===0)for(let j=1;j<=4;j++)project(...world(X,Y,Z-6.4*j*joint,f),1,blue,joint*(41-3*j))
  }
 }
 for(const [i,p] of flies.entries()){
  const a=i*25033,hue=i<7?sky:mint,head=world(p.x,p.y,p.z,p.f);
  const breathe=.5+.5*cs(3*phase-1740*i),pulse=bell(.5+.5*cs(4*phase-i*6350));
  // Beyond sample 18 the quadratic falloff is below the light cutoff.
  for(let k=1;k<=18;k++){
   const v=k/22,light=(1-p.f)*(1-v)**2,wave=sn(5*phase+3*a-k*1310)*v;
   const q=track(phase-216*k,i),tail=world(q.x,q.y,q.z,q.f);
   const x=tail[0]+21*v*cs(phase+a)+4*wave,y=tail[1]+16*v*sn(phase+a)+5*wave,z=tail[2]-22*v;
   project(x,y,z,1.79-.9*v,hue,135*light);
   if(k%2===0)for(let j=-1;j<=1;j+=2){
    const w=j*5*sn(floor(32768*v));
    project(x+w*sn(phase+a),y-w*cs(phase+a),z-3,1.17,i%3?mint:lilac,115*light)
   }
  }
  project(...head,3.4+.49*breathe+.37*pulse-.54*p.f,hue,131+26*breathe+28*pulse-19*p.f);
  project(...head,1.67+.41*breathe,ice,181+27*pulse)
 }
 return {cloud:idleCloud}
}
const hubCount=74,linkStart=34+27,haloStart=linkStart+18,branchCount=haloStart+24;
function ensureCapacity(count){
 while(dots.length<count)dots.push({r:rnd(),q:rnd(),a:rnd()*tau,flight:null,p:null})
}
let tasks=[];
function taskPoints(list){return hubCount+branchCount*list.length}
function setTasks(next,animate=true){
 // Keep a snapshot even when a caller edits its existing task array in place.
 next=next.map(task=>({...task}));
 const previous=tasks;
 tasks=next;
 ensureCapacity(taskPoints(next));
 if(!animate||tab||job!==4)return;
 // Remap the previous cloud by chat. Unchanged branches keep animating
 // normally, even if every array index changed in the same poll.
 const oldIndex=new Map(previous.map((task,i)=>[task.id,i]));
 const changed=new Set(),used=new Set();
 let recentChanged=false;
 const order=next.map((task,j)=>{
  const i=oldIndex.get(task.id),old=previous[i];
  if(old)used.add(i);
  if(!old||old.slot!==task.slot||old.color!==task.color||prismAction(old)!==prismAction(task))changed.add(j);
  if(!!old?.recent!==!!task.recent)recentChanged=true;
  return i
 });
 previous.forEach((_,i)=>{
  if(!used.has(i)){changed.add(order.length);order.push(i)}
 });
 if(order.some((src,j)=>src!==j)){
  ensureCapacity(hubCount+branchCount*order.length);
  const saved=dots.map(d=>({p:d.p,flight:d.flight}));
  dots.forEach((d,i)=>{
   if(i<hubCount)return;
   const k=i-hubCount,src=order[floor(k/branchCount)];
   const old=src===undefined?null:saved[hubCount+src*branchCount+k%branchCount];
   d.p=old?.p??null;d.flight=old?.flight??null
  })
 }
 if(changed.size)change(.46,'branch',changed);
 else if(recentChanged)draw()
}
function parallelFrame(){
 const dy=-8;
 const nodes=tasks.map(task=>{
  const waiting=task.state==='waiting',slot=task.slot,hue=chatHue+task.color;
  const finished=task.state==='done'||task.state==='error',icon=prismAction(task);
  // One inward pulse per working chat. The hub reacts on arrival, not
  // while the bright particle is still at its source.
  const u=(t/2.4+slot*.618+1+.048*sin(t*.56+slot*2.1))%1;
  const received=waiting||finished?0:pow(.5+.5*cos(tau*u),22);
  const angle=-Math.PI/2+slot*Math.PI/4;
  const phase=t*.85+slot*2.4;
  // Keep each seat inside a 2.5px envelope even with eight neighbours.
  const x=79*cos(angle)+(finished?0:1.45*cos(phase));
  const y=72*sin(angle)+dy+(finished?0:2*sin(phase*1.33));
  const z=finished?0:20*sin(phase);
  const tilt=finished?.24:.44+.13*sin(phase*.89),axis=angle+(finished?0:t*.49);
  return {hue,slot,x,y,z,angle,u,received,mark:icon.points,infinity:icon.kind==='working',waiting,finished,unread:task.unread,
   markHue:finished?icon.hue:waiting?chatHue+2:hue,
   scale:.88*(1+z/330),recent:task.recent,axis,ca:cos(axis),sa:sin(axis),ct:cos(tilt),st:sin(tilt)}
 });
 return {nodes,dy,ping:max(0,...nodes.map(n=>n.received))}
}
function parallelPoint(i,d,frame){
 const {nodes,dy,ping}=frame;
 if(i<hubCount){
  if(i<18){
   const bar=i>=11;
   return {x:bar?2+(i-11)*1.86:-13+9.6*(1-abs(i-5)/5),y:dy+(bar?8:-8+i*1.6),
    z:3,hue:bar?12:13,amp:bar?.77+.20*sin(t*3.2):.96,sz:1.57+.32*ping,flat:.88}
  }
  const k=i-18,v=(k+.5)/56,a=k*2.39996+t*.88,R=30+1.15*sin(t*2.1)+2.9*ping;
  const ring=R*2*sqrt(v*(1-v)),X=ring*cos(a),Y=R*(v*2-1),z=ring*sin(a);
  const x=X*.91-Y*.415,y=Y*.91+X*.415;
  const clear=ease((Math.hypot(x,y)-11)/14);
  return {x,y:y+dy,z,hue:k%6===0?12:k%3?1:2,amp:(.36+.66*clear)*(1+.31*ping),sz:(1.6+.63*d.r+.3*ping)*(.57+.43*clear),flat:.17}
 }
 const j=floor((i-hubCount)/branchCount),k=(i-hubCount)%branchCount;
 const n=nodes[j];
 if(k<34){
  const f=k/34,ang=f*tau-Math.PI/2;
  const beam=n.finished?0:n.waiting?.5+.5*sin(t*3):pow(.5+.5*cos(ang-3.5*t-n.slot*2),4);
  const r=(23.7+(n.finished?0:.42*sin(2.4*t+n.slot)))*n.scale;
  const along=r*cos(ang-n.axis),depth=sin(ang-n.axis),across=r*depth*n.ct;
  const amp=n.unread?.83:n.finished?.34:n.recent&&k%2?.16:.64+.25*depth+.51*beam;
  return {x:n.x+along*n.ca-across*n.sa,y:n.y+along*n.sa+across*n.ca,z:n.z+r*depth*n.st,
   sz:(1.67+.42*depth+.71*beam)*n.scale,hue:n.hue,amp,flat:.48,fixed:1}
 }
 if(k<linkStart){
  const q=k-34,pt=n.mark[q];
  if(n.infinity){
   const a=tau*(t/2.9-q/27),pulse=max(0,1-q/6),z=cos(a);
   const [x,y]=infinityPoint(a);
   return {x:n.x+x*n.scale,y:n.y+y*n.scale,z:n.z+z*6,
    sz:(1.54+.8*pulse+.18*z)*n.scale,hue:q===0?ice:n.markHue,
    amp:.71+.24*z+.42*pulse,flat:.6,fixed:1}
  }
  if(!pt)return {x:n.x,y:n.y,z:n.z,sz:1,amp:0,hue:n.hue,flat:.64};
  const [x,y]=pt;
  return {x:n.x+x*n.scale,y:n.y+y*n.scale,z:n.z+4,sz:(n.finished?2.35:1.86)*n.scale,hue:n.markHue,
   amp:1.15,flat:.6,fixed:1}
 }
 if(k>=haloStart){
  // Reuse the idle reminder points as latitude bands on active nodes.
  if(!n.waiting&&!n.finished){
   const sign=k<haloStart+12?1:-1,w=sign*t*tau/6.45+n.slot*1.25+((k-haloStart)%12)*tau/12;
   const u=.79*cos(w),v=.79*sin(w),h=.61*sign;
   const across=v*n.ct-h*n.st,depth=v*n.st+h*n.ct,r=23.7*n.scale;
   const clear=clip(4*(u*u+across*across-.65));
   return {x:n.x+r*(u*n.ca-across*n.sa),y:n.y+r*(u*n.sa+across*n.ca),z:n.z+r*depth,
    hue:n.hue,sz:(1.33+.39*depth)*n.scale,amp:clear*(.41+.23*depth),flat:.48,fixed:1}
  }
  // Only transient results need a second coloured rim. The unread
  // checkmark stays inside its original chat-coloured ring.
  const a=(k-haloStart)*tau/24,phase=.5+.5*sin(tau*t/2.16);
  const radius=n.waiting?23+1.2*phase:23.8;
  return {x:n.x+radius*cos(a),y:n.y+radius*sin(a),z:n.z-2,
    hue:n.markHue,sz:1.1+.55*phase,amp:n.waiting?.4+.57*phase:n.finished&&!n.unread?.76:0,flat:.62,fixed:1}
 }
 // The trail follows the same 3D arc as its head. Both ends remain
 // anchored so the path never passes through the icon or the hub glyph.
 const track=k<linkStart+12,tail=(k-linkStart-12)/6;
 const u=track?(k-linkStart)/11:n.u-tail*.36;
 const v=clip(u),r=.704-.42*v,bend=sin(Math.PI*v);
 const twist=n.slot*2.4+(n.finished?0:t*.95);
 const side=bend*(10+3*cos(twist));
 const x=n.x*r-sin(n.angle)*side,y=(n.y-dy)*r+cos(n.angle)*side+dy;
 const z=n.z*r+34*bend*sin(twist+v*3.1);
 const strength=track?.48+.16*cos(v*6.3-t*4.9+n.slot):(1.26-tail)*ease(u*8)*ease((1-u)*8);
 return {x,y,z,sz:track?1.34:3.9-2.5*tail,hue:n.hue,amp:n.waiting||n.finished?(track?.32:0):strength,flat:.16,fixed:.74}
}
// CODING uses local illustrative snippets. No source text comes from the chat feed.
const font5={
 a:[0,0,14,1,15,17,15],b:[16,16,30,17,17,17,30],c:[0,0,15,16,16,16,15],
 d:[1,1,15,17,17,17,15],e:[0,0,14,17,31,16,14],f:[6,8,8,30,8,8,8],
 g:[0,0,15,17,15,1,14],h:[16,16,30,17,17,17,17],i:[4,0,12,4,4,4,14],
 j:[2,0,6,2,2,18,12],k:[16,16,18,20,24,20,18],l:[12,4,4,4,4,4,14],
 m:[0,0,26,21,21,17,17],n:[0,0,30,17,17,17,17],o:[0,0,14,17,17,17,14],
 p:[0,0,30,17,30,16,16],q:[0,0,15,17,15,1,1],r:[0,0,22,25,16,16,16],
 s:[0,0,15,16,14,1,30],t:[0,8,30,8,8,8,6],u:[0,0,17,17,17,19,13],
 v:[0,0,17,17,17,10,4],w:[0,0,17,17,21,21,10],x:[0,0,17,10,4,10,17],
 y:[0,0,17,17,15,1,14],z:[0,0,31,2,4,8,31],
 0:[14,17,19,21,25,17,14],1:[4,12,4,4,4,4,14],2:[14,17,1,2,4,8,31],
 3:[30,1,1,14,1,1,30],4:[2,6,10,18,31,2,2],5:[31,16,16,30,1,1,30],
 6:[14,16,16,30,17,17,14],7:[31,1,2,4,8,8,8],8:[14,17,17,14,17,17,14],9:[14,17,17,15,1,1,14],
 '(':[2,4,8,8,8,4,2],')':[8,4,2,2,2,4,8],
 '{':[7,4,4,24,4,4,7],'}':[28,4,4,3,4,4,28],
 '=':[0,0,31,0,31,0,0],'+':[0,4,4,31,4,4,0],'*':[0,4,21,14,21,4,0],
 '>':[0,16,8,4,8,16,0],'.':[0,0,0,0,0,0,4],',':[0,0,0,0,0,4,8],':':[0,0,4,0,0,4,0]
};
const scripts=[
 ['let x = 0','x += 1','draw(x)'],
 ['if (idle) {','  glow()','}'],
 ['move(2, 4)','spin(0.5)','render()'],
 ['let p = {','  z: 80','}'],
 ['let n = 6','n *= 2','spawn(n)'],
 ['open()','write(42)','close()'],
 ['const f =','  x =>','  x * x'],
 ['if (done) {','  save()','}'],
 ['let v = 8','v *= 0.9','step(v)'],
 ['let a = 3','let b = 4','add(a, b)']
];
function compileSnippet(lines){
 const columns=max(...lines.map(s=>s.length)),pitch=min(18,180/columns);
 const left=-(columns-1)*pitch/2-pitch/3,letters=[];
 let at=0;
 lines.forEach((line,row)=>{
  const colors=Array(line.length).fill(13);
  for(const m of line.matchAll(/[a-z]+|[0-9.]+|[+=*>]+/g)){
   const word=m[0],end=m.index+word.length;
   const ink=['if','let','const'].includes(word)?2:line[end]==='('?4:/^[0-9]/.test(word)?5:/^[+=*>]/.test(word)?3:12;
   colors.fill(ink,m.index,end)
  }
  if(row)at+=2.25;
  for(let col=0;col<line.length;col++){
   const ch=line[col];
   if(ch===' '){at+=.4;continue}
   const pixels=[];
   font5[ch].forEach((bits,v)=>{
    for(let u=0;u<5;u++)if(bits&(16>>u)){
     // Give each stroke the same launch time and 3D arc as CodingArt.h.
     const seed=(col*71+u*23+v*43+row*31)&127,angle=tau*seed*25033/65536;
     const depth=68*sin(angle),lens=345/(345-depth);
     pixels.push({px:u*pitch/6,py:(v-3)*2.95,depth,
      launch:(4075+row*70+col*11+(seed&63))/1000,
      drift:cos(angle)*(25+seed%14)*lens,rise:(14+row*10+(seed*29&31))*lens,
      curl:6*cos(3*angle)})
    }
   });
   letters.push({x:left+col*pitch,y:-4+row*32,hue:colors[col],row,start:at++,pixels})
  }
 });
 for(const p of letters)p.start=.25+2.40*p.start/(at-1);
 return {letters,pitch,left}
}
const snippets=scripts.map(compileSnippet);
let codingStart=0,nextSnippet=0;
function codingFrame(cloud){
 const elapsed=t-codingStart,step=floor(elapsed/5),time=elapsed-step*5;
 const index=(solo.snippet+step)%snippets.length;
 nextSnippet=(index+1)%snippets.length;
 const {letters,pitch,left}=snippets[index];
 let count=0;
 // Project the sign about its own centre. Keeping the baseline outside
 // this transform prevents a hard tilt from swinging it across the text.
 function point(x,y,z,sz,hue,amp){
  const p=cloud[count]||(cloud[count]={flat:.76,fixed:1});
  p.x=x;p.y=y;p.z=z;p.sz=sz;p.hue=hue;p.amp=amp;
  count++
 }
 const yaw=.08+.34*sin(tau*elapsed/7.5)+userYaw*.49;
 const pitchAngle=.26+.07*cos(tau*elapsed/6)+extraPitch*.43;
 const roll=.038*sin(tau*elapsed/9),cc=cos(roll),ss=sin(roll);
 const ca=cos(yaw),sa=sin(yaw),cb=cos(pitchAngle),sb=sin(pitchAngle);
 const top=-63+1.7*sin(t*1.74);
 function sign(x,y,z,sz,hue,amp){
  const X=x*ca+z*sa,w=z*ca-x*sa,Y=y*cb-w*sb,Z=w*cb+y*sb;
  const lens=345/(345-Z);
  point((X*cc-Y*ss)*lens,top+(X*ss+Y*cc)*lens,Z,sz*lens,hue,amp*(1+Z*.006))
 }
 for(let side=-1;side<=1;side++){
  const n=side?16:14;
  for(let k=0;k<=n;k++){
   const u=k/n,v=2*u-1;
   const x=side?side*(61-23*abs(v)):-11*v,y=(side?21:27)*v;
   const z=side?14-9*abs(v):18+3*cos(v*2);
   const glow=(.5+.5*cos(tau*(u-t/2.25+side*.24)))**9;
   sign(x,y,z-22,1.48,side?1:2,.50);
   if(k%4===0||k===n)for(let j=1;j<6;j++)sign(x,y,z-22*j/6,1.07,1,.27+.12*glow);
   sign(x,y,z,2.39+.49*glow,glow>.94?12:side?2:3,.89+.31*glow)
  }
 }
 // Rows have a much shallower parallax than the sign. A letter starts
 // behind its row, comes to rest as one glyph, then breaks into sparks.
 const dx=sin(userYaw)*.52,dy=sin(extraPitch)*.48;
 let cx=left-3,cy=-4;
 for(const a of letters){
  const local=time-a.start,enter=ease((local+.10)/.10),fly=1-enter;
  const travel=ease((local+.089)/.12);
  cx=mix(cx,a.x+pitch*.93,travel);cy=mix(cy,a.y,travel);
  const baseZ=(a.row-1)*7;
  const flash=1-ease(local/.28);
  for(const {px,py,launch,depth,drift,rise,curl} of a.pixels){
   const out=clip((time-launch)/.55);
   if(!out){
    const angle=count*2.39996,z=baseZ-fly*52;
    point(a.x+px+dx*z+fly*(12+9*cos(angle)),a.y+py-dy*z+fly*11*sin(angle),z,
     1.13+.29*flash,a.hue,enter*(.93+.12*flash));
    continue
   }
   const arc=4*out*(1-out),travel=out+arc/8,z=baseZ+depth*travel;
   const vx=drift-(a.x+px)/3+dx*depth,vy=rise+dy*depth;
   const x=a.x+px+dx*baseZ+vx*travel+curl*arc,y=a.y+py-dy*baseZ-vy*travel;
   const amp=(.93+(.69+depth/126)*arc)*(1-out*out);
   point(x,y,z,1.13+(28+depth)*arc/128,a.hue,amp);
   if(depth>0&&out>0&&out<1){
    const tail=min(out,22/256);
    point(x-vx*tail,y+vy*tail,z-depth*tail,.92,a.hue,amp*arc*.5)
   }
  }
 }
 const fade=ease((time-4.075)/.30),blink=time<2.65?1:.27+.73*(.5+.5*cos((time-2.65)*8));
 const z=(cy-28)*7/32;
 for(let k=-3;k<=3;k++)point(cx+z*dx,cy+k*3-z*dy,z+3,1.54,3,blink*(1-fade));
 cloud.length=count;
 return {cloud}
}
// Thinking B. The C3 measures angles in 1/65536 turns. The three orbits
// send a spark each over one beat, with three beats per camera cycle.
function thinkingFrame(cloud){
 const ms=round((t-solo.start)*1000),clock=floor(ms%12000*65536/12000),beat=floor(ms%4000*65536/4000);
 const rad=tau/65536,sn=a=>sin(a*rad),cs=a=>cos(a*rad);
 const breath=round(128-128*cs(beat)),core=15+floor(breath/52);
 const envelope=(age,span)=>{
  const d=clip(1-abs(age)/span);
  return 256*d*d*(3-2*d)
 };
 // Use the device camera convention (+Z towards the viewer, +Y down).
 // Keep the foreground mask in this projected space, including on drag.
 const yaw=2220*rad*sn(clock)+.44*userYaw,pitch=1840*rad*sn(2*clock)-.42*extraPitch;
 const roll=(-1290+2400*sn(clock))*rad;
 const cy=cos(yaw),sy=sin(yaw),cp=cos(pitch),sp=sin(pitch),cr=cos(roll),sr=sin(roll);
 let count=0;
 function light(x,y,z,size,hue,power,strand=false){
  const X=cy*x+sy*z,w=cy*z-sy*x,Y=cp*y+sp*w,Z=cp*w-sp*y;
  const lens=345/(345-Z),u=(cr*X-sr*Y)*lens,v=(sr*X+cr*Y)*lens;
  if(strand){
   const visible=clip((u*u+v*v-(core-3)**2)/(16*core));
   power*=1-(Z<0?246:180)*(1-visible)/256
  }
  const p=cloud[count]||(cloud[count]={flat:1,fixed:1});
  p.x=u;p.y=v-9;p.z=Z;p.hue=hue;
  p.sz=size*clip(252+16*Z/15,0,342)/256;
  p.amp=power*clip(250+16*Z/7,0,385)/(256*192);
  count++
 }
 const sky=chatHue+3,hues=[chatHue+1,sky,chatHue];
 for(let j=0;j<3;j++){
  const plane=j*65536/3,dt=beat-2000-10700*j;
  const dip=11*sin(Math.PI*clip(dt/15000)),angle=plane+1300*sn(2*clock+plane);
  const ca=cs(angle),sa=sn(angle),height=29+5*cs(beat+plane);
  const spin=plane+(j===1?3:2)*clock+3000*sn(beat-j*9100);
  const fire=envelope(dt-5800,7690);
  function knot(a,size,hue,power,flight){
   const x=cs(a)*(76+67/16*sn(2*a+3*clock)-dip),y=sn(a)*height;
   const z=49*sn(a)+6*sn(2*a+plane);
   const scale=1-flight,arc=8*sin(Math.PI*flight);
   light((ca*x-sa*y)*scale,(sa*x+ca*y)*scale-arc,z*scale,size,hue,power,!flight)
  }
  for(let i=0;i<108;i++){
   const tail=max(0,9-i);
   knot(spin-i*65536/108,(14+floor(tail*2/3)+(i?0:4))/10,
    i?hues[j]:ice,81+tail*5+fire/8,0)
  }
  // Reserve each tail's slots even when dark so a handoff cannot shift
  // the indices of the next orbit or the nucleus during a transition.
  for(let i=0;i<15;i++){
   const u=dt-i*475,l=clip(u/15000),f=l*l*(3-2*l);
   const fade=clip(u/(7*256))*clip((15000-u)/(8*256));
   knot(spin+9216*f,(28-i)/10,i?hues[j]:ice,(177-10*i)*fade,f)
  }
 }
 const hit=envelope(beat-16600,5100)+envelope(beat-27300,5100)+envelope(beat-38000,5100);
 const radius=core+floor(hit/96),lat=[-80,-53,-26,0,26,53,80],bands=[5,8,11,12,11,8,5];
 for(let row=0;row<bands.length;row++){
  const b=lat[row]*Math.PI/180,r=radius*cos(b);
  for(let k=0;k<bands[row];k++){
   const a=3*clock+k*65536/bands[row]+row*20723;
   const glint=45*cs(a+row*1710-2*beat);
   light(r*cs(a),radius*sin(b),r*sn(a),1.7,row===1&&k%2?sky:blue,100+glint+hit/6)
  }
 }
 light(0,0,0,6+breath/75,blue,54+hit/6);
 light(0,0,0,3.24+breath/170+hit/150,ice,143+breath/4+hit/4);
 if(beat>38000&&beat<60400){
  const age=beat-38000,r=18+age/485,glow=91*sin(Math.PI*age/22400);
  for(let i=0;i<52;i++)light(r*cos(tau*i/52),r*sin(tau*i/52),0,1.5,sky,glow)
 }
 cloud.length=count;
 return {cloud,selfMasked:true}
}
// Testing A. Keep the glass, liquid and rising bubbles in the same camera
// as the selected study. Reserve slots even at zero power during morphs.
const flaskBins=new Array(32*32);
function testingFrame(cloud){
 const cycle=round((t-solo.start)*1000)%12000/12000,a=tau*cycle;
 const mint=chatHue,amber=chatHue+2,orange=chatHue+6;
 const soft=x=>{x=clip(x);return x*x*(3-2*x)};
 const gleam=x=>(.5+.5*cos(x))**12;
 const yaw=.11*sin(a)+.44*userYaw,pitch=.303+.094*cos(2*a)-.42*extraPitch;
 const roll=.14*sin(2*a+.28);
 const cy=cos(yaw),sy=sin(yaw),cp=cos(pitch),sp=sin(pitch),cr=cos(roll),sr=sin(roll);
 let count=0;
 flaskBins.fill(null);
 function emit(x,y,z,size,hue,power){
  const X=cy*x+sy*z,w=cy*z-sy*x,Y=cp*y+sp*w,Z=cp*w-sp*y;
  const lens=302/(302-Z),u=(cr*X-sr*Y)*lens,v=(sr*X+cr*Y)*lens;
  const edge=soft((115-abs(u))/7)*soft((99-abs(v))/9);
  const p=cloud[count]||(cloud[count]={flat:1,fixed:1});
  p.x=u;p.y=v-11;p.z=Z;p.sz=size*lens;p.hue=hue;
  p.power=power*edge*clip(1+.0068*Z,.26,1.52);
  p.bin=((p.x+128)>>3)+32*((p.y+128)>>3);
  if(p.power>=40&&p.sz>=1){
   p.next=flaskBins[p.bin];flaskBins[p.bin]=p;
   p.radius2=min(7,1.3+1.69*p.sz)**2;
   p.opacity=soft((p.power-40)/86)
  }
  count++
 }
 function rim(y,r,n,hue,size,base,shine,phase=0){
  for(let i=0;i<n;i++){
   const angle=i*tau/n,s=sin(angle);
   const key=gleam(angle-2.64-phase)+.72*gleam(angle-.29-phase);
   emit(r*cos(angle),y,r*s,size+.21*key,hue,(base+shine*key)*(.84+.33*s))
  }
 }
 rim(-69,23,43,amber,1.85,101,70,.2*sin(2*a));
 rim(-64,21,34,orange,1.48,94,40);
 rim(55,62,108,amber,1.76,105,67,.23*cos(2*a));
 rim(50,65,76,orange,1.29,45,43);
 const profile=h=>h<-21?16:h<44?16+48*((h+21)/65)**1.12:
  h<50?64+1.9*sin((h-44)*.35):60+5.6*cos((h-50)*.19);
 for(let j=0;j<12;j++){
  const angle=j*tau/12+a,c=cos(angle),s=sin(angle),shine=gleam(angle-.46)+gleam(angle-2.76);
  for(let k=0;k<=18;k++){
   const h=-63+k*6.5,r=profile(h);
   emit(r*c,h,r*s,1.18+.18*shine,amber,(24+36*shine+11*s)*(1-.49*clip((h-9)/18)))
  }
 }
 for(const side of [-1,1]){
  const angle=(side<0?Math.PI:0)+side*(.13-.16*sin(a));
  for(let k=0;k<39;k++){
   const h=-63+3.09*k,r=profile(h);
   emit(r*cos(angle),h,r*sin(angle),1.77,amber,119+47*cos(k*.31-3*a));
   if(k%3===0)emit(.91*r*side,h,r*.4,1.52,ice,82*gleam(2*a+h*.064+side))
  }
 }
 // The funnel turns below the mint surface. Glass and fluid move separately.
 for(let i=0;i<177;i++){
  const f=i/177,angle=f*tau*3.12-4*a,r=10+19*soft(f*5)+23*f;
  const h=16+33*f+4*cos(angle+2*a)-9*sin(f*Math.PI);
  emit(r*cos(angle),h,r*sin(angle),1.66+.32*f,f<.46?amber:orange,
   (110+62*gleam(angle+5*a+3*f))*(.72+.28*sin(angle)))
 }
 for(let i=0;i<64;i++){
  const angle=i*tau/64,r=33+2*sin(3*angle+2*a);
  emit(r*cos(angle),9+4*cos(angle-3*a),r*sin(angle),1.52,mint,63+56*gleam(angle+3*a))
 }
 for(let i=0;i<31;i++){
  const f=(i*.421+cycle*(2+i%4))%1,angle=i*2.4+4*a,r=13+34*soft(f);
  emit(r*cos(angle),12+37*f,r*sin(angle),1.55+i%3*.35,i%3?amber:mint,121*sin(Math.PI*f))
 }
 for(let i=0;i<13;i++){
  const f=(i*.61803+(i%3+3)*cycle)%1,angle=5*a+i*2.4+f*5.5;
  const r=8+16*soft((.39-f)*3),x=r*cos(angle),h=38-128*f,z=r*sin(angle);
  const light=soft(f*10)*soft((1-f)*6),s=1.45+(i%4)*.44;
  emit(x,h,z,s,i%4?mint:ice,155*light);
  if(i%3===0)emit(x-.55,h-.55,z,s*.47,ice,145*light)
 }
 cloud.length=count;
 // Only nearer particles can shade a rear stroke. Search neighbouring
 // 8 px cells and use original power so coverage is independent of order.
 for(const p of cloud){
  if(p.power<4){p.amp=0;continue}
  let mask=0;
  for(let dy=-32;dy<=32;dy+=32)for(let dx=-1;dx<=1;dx++){
   for(let q=flaskBins[p.bin+dx+dy];q;q=q.next){
    const dz=q.z-p.z;
    if(dz<=9)continue;
    const d2=(p.x-q.x)**2+(p.y-q.y)**2;
    if(d2<q.radius2)mask=max(mask,(1-d2/q.radius2)*soft((dz-9)/22)*q.opacity)
   }
  }
  p.amp=p.power*(1-.89*mask)/192
 }
 return {cloud,selfMasked:true}
}
function soloLayout(task){
 const mark=prismAction(task);
 return {mark,kind:mark.kind,recent:!!task.recent,cloud:[],start:t}
}
function actionFrame(){
 const {kind,cloud}=solo;
 if(kind==='coding')return codingFrame(cloud);
 if(kind==='thinking')return thinkingFrame(cloud);
 if(kind==='testing')return testingFrame(cloud);
 let count=0,cy=1,sy=0,cx=1,sx=0,cr=1,sr=0;
 function orient(yaw,tip,roll){
  cy=cos(yaw);sy=sin(yaw);cx=cos(tip);sx=sin(tip);cr=cos(roll);sr=sin(roll)
 }
 function emit(x,y,z,sz,hue,amp){
  const a=x*cy+z*sy,b=z*cy-x*sy,v=y*cx-b*sx;
  const p=cloud[count]||(cloud[count]={});
  p.x=a*cr-v*sr;p.y=a*sr+v*cr-6;p.z=y*sx+b*cx;
  p.sz=sz;p.hue=hue;p.amp=amp;
  count++
 }
 if(kind==='waiting'||kind==='done'||kind==='error'){
  const question=kind==='waiting',done=kind==='done';
  const hue=solo.mark.hue,edge=question?7:done?17:9;
  const sweep=tau*t/(question?3.9:done?2.09:2.75);
  const breath=sin(tau*t/(question?2.93:1.97));
  orient(.30*sin(tau*t/5.5),.27+.15*sin(tau*t/3.7),.23*sin(tau*t/4.6));
  // Opposing highlights trace the front and back of a flexible shell.
  for(let j=0;j<2;j++){
   const n=j?80:108;
   for(let i=0;i<n;i++){
    const a=tau*i/n,tail=clip(1-(((j?-sweep:sweep)-a)%tau+tau)%tau/.92);
    const warp=sin(2*a+sweep),r=(j?84:73)+3*breath+3*warp;
    emit(r*cos(a),r*sin(a),warp*(j?19:12)-(j?21:0),
      (j?1.25:1.9)+tail,tail>.92?13:j?edge:hue,(j?.39:.73)+.48*tail)
   }
  }
  if(done)for(let i=0;i<42;i++){
   const u=(t/2.49+i*.382)%1,a=i*2.068+sweep/3,s=sin(Math.PI*u),r=52+22*s;
   emit(r*cos(a),72-u*155,r*sin(a)-24,1.35+i%4*.15,edge,.72*s)
  }
  orient(.21*sin(tau*t/4.31),-.09+.085*sin(tau*t/3.76),.06*sin(tau*t/5.41));
  if(question){
   for(let i=0;i<30;i++){
    const a=3.27+.1294*i;
    emit(24*cos(a),-20+20*sin(a),16+9*sin(a),3.03,hue,.84)
   }
   for(let i=1;i<=7;i++)emit(19-19*i/7,-6+15*i/7,23+4*i/7,3.03,hue,.82);
   for(let i=1;i<=2;i++)emit(0,9+3*i,27,3,hue,.78);
   emit(0,35,26,5.3+.88*sin(tau*t/1.54),hue,1.08)
  }else if(done){
   for(let i=0;i<=30;i++){
    const x=i<=10?-38+2.6*i:-12+2.5*(i-10),y=i<=10?-1+2.5*i:24-2.6*(i-10);
    const z=i<=10?6+1.6*i:22-.75*(i-10);
    const glow=clip(1-abs(i-(t/1.55%1*42-5))/7);
    emit(x,y+3,z-11,2.2,edge,.53);
    emit(x,y,z,3.25+.7*glow,glow>.86?13:hue,.9+.26*glow)
   }
  }else{
   for(const side of [-1,1])for(let i=0;i<=16;i++){
    const y=4*i-32;
    emit(side*y,y,23-y*y/56,3.42,hue,.95+.13*breath)
   }
  }
 }else{
  // Same three tilted spiral ribbons as the C3's WORKING visualization.
  orient(0,0,.224*sin(tau*t/8.11)-.33);
  for(let j=0;j<3;j++)for(let i=0;i<81;i++){
   const u=(t/5.33+i/81)%1,a=tau*(t/7.36+j/3+.8*u),r=9+85*u;
   const x=r*cos(a),z=r*sin(a),y=.49*z+29*sin(.8*tau*u+1.116);
   const hue=u<.08?12:[2,15,17][j];
   emit(x,y,z,2.34+.69*cos(a+j*.857),hue,1.22-.73*u);
   emit(x+3.8*sin(19*u+t),y+4.4*cos(19*u+t),z-5,1.18,hue,.56-.34*u)
  }
 }
 cloud.length=count;
 return {cloud}
}
function point(i,frame){
 const d=dots[i];
 let x=0,y=0,z=0,sz=1,hue=1,amp=1,raised=false;
 if(tab===1){
  const L=glyph.length;
  if(i<L){
   const [gx,gy,per]=glyph[i];
   x=gx;y=gy;z=12+.9*sin(t*1.2+gx*.02);hue=per?5:6;
   sz=quotaValue===100?2.08:2.57;amp=1.06;
   raised=quotaValue!=null;
  }else if(i<L+80){
   const q=i-L,frac=q/80,ang=tau*frac-Math.PI/2,active=quotaValue!=null&&frac<quotaValue/100;
   x=89*cos(ang);y=89*sin(ang);z=3*sin(2*ang+t);sz=active?2.12:1.17;
   hue=active?(q%3?6:7):11;amp=active?.84+.12*sin(t*3-q*.27):.31;
   if(active&&(q+1)/80>=quotaValue/100){raised=true;hue=5;sz=3;z+=6;amp=1}
  }else{
   const dx=i-L-80,n=N-L-80,w=dx/n,ang=t*1.34-w*1.45;
   x=97*cos(ang);y=97*sin(ang);z=sin(ang)*7;sz=2.6-1.8*w;hue=2;amp=(1-w)*.96+.06
  }
 }else if(job===0||job===2){
  return frame.cloud[i]
 }else{
  return parallelPoint(i,d,frame)
 }
 return {x,y,z,sz,hue,amp,raised}
}
let ca,sa,ce,se,F=1170;
function v3(x,y,z){
 const a=ca*x-sa*z,b=sa*x+ca*z,dep=b*ce-y*se,m=F/(F-dep);
 return [a*m,(y*ce+b*se)*m,dep]
}
const P=(x,y,z)=>v3(x,y,z).slice(0,2);
function line(pts,clr,w=1){polygon(g,pts,null,clr,w)}
function face(pts,fill,stroke,w=1){polygon(g,pts,fill,stroke,w)}
function L(a,b,colors){return lin(g,...a,...b,colors)}
function shine(a,b,width,alpha){
 const c=L(a,b,['#c3d0e208','#a4c8ff6b','#fff7dbba','#968b8538','#b4e4ff68']);
 g.save();g.globalAlpha=alpha;line([a,b],c,width);g.restore()
}
function housing(){
 const pt=(x,y,z)=>P(x,y,z);
 const slab=(y,r)=>[pt(-r,y,r),pt(r,y,r),pt(r,y,-r),pt(-r,y,-r)];
 const plane=slab(127,137),lip=slab(130,138),btm=slab(148,137),foot=slab(154,132);
 const right=sa>0?1:0,side=right?2:3;
 const facade=(a,b,j,k)=>[a[j],a[k],b[k],b[j]];
 const baseShadow=slab(155,149);
 g.save();g.shadowColor='#000d';g.shadowBlur=18*D*S;g.shadowOffsetY=8*S;face(baseShadow,'#09090ad9');g.restore();
 face(foot,'#090b0f');
 face(facade(btm,foot,right,side),'#0d0c0f');face(facade(btm,foot,0,1),'#101012');
 face(facade(lip,btm,right,side),L(lip[right],lip[side],['#414042','#211d1e','#594638']));
 face(facade(lip,btm,0,1),L(lip[0],lip[1],['#34363b','#21252b','#262a31','#2b3038','#464443']));
 face(facade(plane,lip,0,1),L(lip[0],lip[1],['#84858a','#55575e','#958d82','#746863']));
 face(facade(plane,lip,right,side),'#655848');
 shine(lip[0],lip[1],.82,.8);shine(btm[0],btm[1],.62,.52);
 for(let j=0;j<10;j++)line([pt(-136,131+j*1.7,137),pt(136,131+j*1.7,137)],j%2?'#1415221e':'#f0eee609',.41);
 const a=pt(-13,139,137),b=pt(13,139,137),m=pt(0,139,137);
 const color=tab===2?'#75deff':tab?'#ff8032':job===2?solo.mark.color:tones[job];
 line([a,b],'#090b0f',3.1);line([a,b],color,1.25);radial(g,...m,26,5,color,.26);
 face(plane,L(plane[0],plane[2],['#636363','#222932','#141621','#625549']),'#968b795e',.72);
 const cube=(z)=>[pt(-126,-126,z),pt(126,-126,z),pt(126,126,z),pt(-126,126,z)];
 const front=cube(126),rear=cube(-126),top=facade(rear,front,0,1),floorP=facade(front,rear,3,2);
 const sideP=facade(front,rear,right,right?2:3);
 face(rear,L(rear[0],rear[2],['#0b14216e','#13111ac5','#13101ad9','#190d0cc4']),'#ffdbb73b',.8);
 face(top,L(rear[0],front[0],['#d3b7a422','#2323386d','#32344763','#8c928c38']));
 face(sideP,L(front[right],rear[right],['#56719c4a','#181b2869','#7f645c55','#f1bd8054']));
 const outer=[...front,front[0]];
 face(front,L(front[0],front[2],['#080c19a0','#0c142476','#090b1578','#1e121659']));
 face(floorP,L(floorP[0],floorP[2],['#15233a','#080c19','#3a2422']),'#c4d6e845',.9);
 const sgn=right?1:-1;
 line([pt(126*sgn,-126,126),pt(126*sgn,126,-126)],'#dedbfa32',1.4);
 line([pt(126*sgn,-126,120),pt(126*sgn,126,-122)],'#868cf222',.9);
 face([pt(126*sgn,-124,116),pt(126*sgn,-124,-54),pt(126*sgn,100,-63)],'#d9ebff0b');
 const ms=pt(125*sgn,4,-1);
 radial(g,...ms,16+abs(sa)*45,145,color,.089);
 const under=pt(0,125,26),over=pt(0,-123,-10);
 radial(g,...under,135,31,color,.17);radial(g,...over,82,18,color,.08);
 function reflection(poly,center,bias){
  g.save();g.beginPath();poly.forEach(([x,y],i)=>i?g.lineTo(x,y):g.moveTo(x,y));g.closePath();g.clip();
  g.globalAlpha=bias;g.globalCompositeOperation='lighter';g.translate(...center);g.rotate(sa*se);g.scale(.92,-max(.11,se*1.06));
  g.drawImage(art,-142,-142,284,284);g.restore()
 }
 reflection(floorP,under,(tab?.19:.32)*style.glass);reflection(top,over,(tab?.12:.21)*style.glass);
 const inside=[pt(-126,-126,126),pt(126,-126,126),pt(126,126,-126),pt(-126,126,-126)];
 face(inside,L(front[0],front[2],['#90c5ff0c','#7aaaff00','#39344420']),'#c8cbd439',.72);
 g.save();g.globalCompositeOperation='lighter';g.drawImage(art,-142-40*sa,-142,284,284);g.restore();
 const edge=cube(118);
 for(let j=0;j<4;j++){
  const k=(j+1)%4;
  shine(front[j],front[k],1.42,min(1,style.glass*.89));
  line([edge[j],edge[k]],'#b0c6ff21',.72);
  if(j<2||j===side)shine(front[j],rear[j],1.15,.79);
 }
 shine(rear[0],rear[1],1.1,.8);shine(rear[right],rear[right?2:3],1.1,.8);
 line([front[3],front[0],front[1]],'#f3f0e62e',.8);
 face([pt(-125,-124,126),pt(-99,-124,126),pt(-125,94,126)],'#d1e3ff09');
 const high=pt(-122,-125,126);radial(g,...high,40,2.2,'#cde8ff',.41);radial(g,...high,1.8,31,'#f6faff',.62);
 const high2=pt(124,123,126);radial(g,...high2,29,1.4,'#fff0ca',.38);
 line(outer,'#d0e1ff19',3.8)
}
function spark(x,y,r,h,a,raised=false){
 if(a<.008)return;const m=r*6.05;
 // Lift dim particles without flattening the highlight roll-off.
 const power=clip(a);
 ctx.globalAlpha=power+(style.light-1)*power*(1-power);
 ctx.drawImage(raised&&raisedSprites[h]||sprites[h],x-m,y-m,2*m,2*m)
}
function raisedText(c,str,x,y,size,maxWidth,edge,depth=1){
 // Canvas shadows are measured in backing pixels, independent of the
 // current transform. Use a crisp rim even at high device pixel ratios.
 const lift=depth*art.width/284;
 c.save();
 c.shadowOffsetX=.50*lift;c.shadowOffsetY=lift;c.shadowColor=edge;c.shadowBlur=0;
 c.fillStyle=lin(c,x,y-.4*size,x,y+.4*size,['#fff',c.fillStyle,'#bfddf8']);
 c.fillText(str,x,y,maxWidth);
 c.restore()
}
// A fixed reading plane keeps the figures and chart aligned as the user
// tilts to browse. The glass housing still reflects this entire surface.
function createTokenPanel(){
let data=null,idx=6,ys=[],total=0,tiny=0,browsing=false;
let amounts=[],readout=[];
function compact(n,weekly=false){
 if(n==null)return '--';
 if(n<1000)return String(n);
 // Match the display's two-decimal rounding, including 999.995K → 1.00M.
 let unit=1000,i=0;
 while(n>=unit*1000-unit/200){unit*=1000;i++}
 const digits=weekly&&n<10*unit-unit/2000?3:2,scale=10**digits;
 return (round(n/(unit/scale))/scale).toFixed(digits)+'KMBTP'[i]
}
// TokenArt.h uses one byte per column, with bit 0 at the top. The zero
// has an open centre and the one a full base so both read at small sizes.
const matrix={
 0:[62,65,65,65,62],1:[68,66,127,64,64],2:[98,81,73,73,70],3:[34,65,73,73,54],
 4:[24,20,18,127,16],5:[39,69,69,69,57],6:[62,73,73,73,50],7:[1,113,9,5,3],
 8:[54,73,73,73,54],9:[38,73,73,73,62],'-':[8,8,8,8,8],'.':[64],
 K:[127,8,20,34,65],M:[127,2,12,2,127],B:[127,73,73,73,54],
 T:[1,1,127,1,1],P:[127,9,9,9,6]
};
const sky=chatHue+3;
function numberPoints(text){
 const points=[];
 const columns=[...text].reduce((width,ch)=>width+matrix[ch].length+1,-1);
 const step=columns>34?5.32:columns>28?6.02:6.45;
 let x=-(columns-1)*step/2;
 for(const ch of text){
  const unit=ch>='A',dot=ch==='.',missing=ch==='-';
  const size=dot?2.58:unit?2.1:2.3;
  const hue=missing?chatHue+7:unit||dot?ice:sky;
  for(const bits of matrix[ch]){
   for(let row=0;row<7;row++)if(bits&(1<<row)){
    points.push([x,-64+(row-3)*5.4,size,hue,missing?.57:unit?.85:1])
   }
   x+=step
  }
  x+=step
 }
 return points
}
function lettering(c,str,x,y,size,weight,ink,align='center',maxWidth=225,mono=false,depth=0){
 c.globalAlpha=1;c.fillStyle=ink;c.textBaseline='middle';c.textAlign=align;
 const family=mono?'ui-monospace,"SFMono-Regular",Menlo,Consolas,"PingFang SC",monospace':
  '-apple-system,BlinkMacSystemFont,"Helvetica Neue","PingFang SC",sans-serif';
 c.font=weight+' '+size+'px '+family;
 if(depth&&str!=='--')raisedText(c,str,x,y,size,maxWidth,'#286fe1df',depth);
 else c.fillText(str,x,y,maxWidth)
}
function daily(c){
 const current=idx===6&&!data?.stale&&!browsing;
 const dateLabel=data?.days[idx].slice(5).replace('-','.');
 const label=english
  ? (!data?'TOKENS':current?'TOKENS TODAY':dateLabel+' TOKENS')
  : (!data?'TOKEN 用量':(current?'今日':dateLabel)+' TOKEN 用量');
 const left=-54,right=54;
 c.globalCompositeOperation='lighter';
 for(const point of readout)spark(...point,!!data);
 for(let j=-4;j<=4;j++)spark(0,-5+j*4.5,1.2,sky,.45-j*j*.022);
 c.globalCompositeOperation='source-over';
 lettering(c,label,0,-101,14+tiny*.48,520,current?'#8ab9cd':'#79c8b9','center',152,true);
 lettering(c,english?'Input':'输入',left,-21,13+tiny*.5,520,'#8ab9cd');
 lettering(c,english?'Output':'输出',right,-21,13+tiny*.5,520,'#d3aa6b');
 lettering(c,amounts[1],left,7,20.5,640,'#effaff','center',96,true,1.7);
 lettering(c,amounts[2],right,7,20.5,640,'#effaff','center',96,true,1.7)
}
const xs=Array.from({length:7},(_,i)=>32*(i-3));
function plotWeek(c){
 if(!data)return;
 c.save();c.globalCompositeOperation='source-over';
 lettering(c,english?'7-day total':'近 7 天合计',-99,48,10.1+tiny,500,'#9db5d0','left');
 lettering(c,compact(total,true),99,48,12.3+tiny*.5,600,'#e3f4ff','right',225,false,1.15);
 const stroke=lin(c,-96,0,96,0,['#99b4ff','#70efff','#b0c2ff','#92efff']);
 function path(start,end){
  c.beginPath();c.moveTo(xs[start],ys[start]);
  for(let i=start+1;i<=end;i++){
   const a=ys[i-1],b=ys[i];
   c.bezierCurveTo(xs[i-1]+12,a,xs[i]-12,b,xs[i],b)
  }
 }
 for(let k=0;k<7;k++){
  const selected=browsing&&k===idx;
  c.beginPath();c.moveTo(xs[k],selected?59:ys[k]);c.lineTo(xs[k],95);
  c.strokeStyle=selected?'#58ffc8b0':k===idx?'#ffbb6796':'#85cbff38';c.lineWidth=selected?1:.61;c.stroke()
 }
 path(0,6);c.lineTo(96,95);c.lineTo(-96,95);c.closePath();
 c.fillStyle=lin(c,0,62,0,96,['#4baeff66','#407fff2e','#3863fd05']);c.fill();
 c.beginPath();c.moveTo(-99,95);c.lineTo(99,95);c.lineWidth=.57;c.strokeStyle='#a5c9ff50';c.stroke();
 path(0,5);c.strokeStyle='#41a0ff2b';c.lineWidth=3.8;c.stroke();
 c.lineWidth=1.35;c.strokeStyle=stroke;c.stroke();
 c.setLineDash([2.5,2]);path(5,6);c.strokeStyle='#a4dfff';c.stroke();c.setLineDash([]);
 for(let k=0;k<7;k++){
  const x=xs[k],y=ys[k],hot=k===idx,selected=browsing&&hot;
  if(hot){
   radial(c,x,y,11,11,selected?'#23ffae':'#ff9b2a',.63);
   c.beginPath();c.arc(x,y,(selected?6:4.55)+.48*sin(t*3),0,tau);
   c.strokeStyle=selected?'#67ffe2':'#ffc878ac';c.lineWidth=selected?1.1:.67;c.stroke();
   if(selected){c.fillStyle='#58ffc8';c.fillRect(x-10,114,20,1.5)}
   spark(x,y,2.95,selected?17:5,1,true)
  }else{
   radial(c,x,y,7,7,'#259aff',.59);
   c.beginPath();c.arc(x,y,1.85,0,tau);c.fillStyle='#c0edff';c.fill()
  }
  lettering(c,k===6 && !data.stale && !selected?(english?'Now':'今'):data.days[k].slice(-2),x,106,9.8+tiny,hot?600:510,selected?'#74d8c3':hot?'#dbb976':'#9eb5ce')
 }
 c.restore()
}

return {
 update(next,day,inspect){
  idx=day;browsing=inspect;
  const values=[next?.week[day],next?.inputs?.[day],next?.outputs?.[day]].map(n=>compact(n));
  if(values[0]!==amounts[0])readout=numberPoints(values[0]);
  amounts=values;
  if(next===data)return;
  data=next;
  if(!data)return;
  total=data.week.reduce((sum,n)=>sum+n,0);
  const peak=max(1,...data.week);
  ys=data.week.map(n=>94-n/peak*30)
 },
 render(c){
  tiny=clip(11/S-9.8,0,4);
  daily(c);plotWeek(c)
 }
}
}
// The sprites are additive, so back-to-front sorting alone cannot hide a
// distant stroke. Accumulate soft coverage from the front at half resolution.
const transmission=new Float32Array(144*144);
function occlude(view,amount){
 transmission.fill(1);
 for(let j=view.length-1;j>=0;j--){
  const p=view[j],x=p[0]*.5+72,y=p[1]*.5+72,r=p[3],opacity=clip(p[4])*.67;
  if(x<4||x>=140||y<4||y>=140||opacity<.01)continue;
  const i=floor(x),k=floor(y),u=x-i,v=y-k,idx=k*144+i;
  const a=mix(transmission[idx],transmission[idx+1],u);
  const b=mix(transmission[idx+144],transmission[idx+145],u);
  p[4]*=1-.76*amount*(1-mix(a,b,v));
  const width=min(3,max(1,r*.65)),w=Math.ceil(width);
  for(let dy=-w;dy<=w;dy++)for(let dx=-w;dx<=w;dx++){
   const weight=1-((dx-u)**2+(dy-v)**2)/(width*width);
   if(weight>0)transmission[idx+dy*144+dx]*=1-opacity*weight
  }
 }
}
// Capture the last displayed light layers rather than caching image frames.
// This also keeps a second interruption continuous during the first fade.
let lit=[],priorLight=[],caption=null,priorCaption=null;
function aura(c,layer){
 const {light,network,alpha}=layer;
 c.globalAlpha=alpha;radial(c,0,-1,127,121,light,.091);
 if(network){
  radial(c,0,network.dy-3,42+9*network.ping,42+9*network.ping,'#208aff',.16+.14*network.ping);
  for(const n of network.nodes){
   radial(c,n.x,n.y-3,34,34,palette[n.hue],.087+.0014*n.z);
   if(n.received>.01)radial(c,0,network.dy-3,32,32,palette[n.hue],.18*n.received)
  }
 }
 c.globalAlpha=1
}
// A particle's source can itself be an in-between color. Collapse its
// weights only once per interruption, never round to the nearest hue.
function inks(p){
 if(!p.ink||p.blend>=1)return [[p.hue,1]];
 const hues=new Map([[p.hue,p.blend]]);
 for(const [h,w] of p.ink)hues.set(h,(hues.get(h)||0)+w*(1-p.blend));
 return [...hues].filter(([,w])=>w>.001)
}
function renderParticles(){
 const c=ctx,s=art.width/284;
 c.setTransform(s,0,0,s,art.width/2,art.height/2);c.clearRect(-143,-143,286,286);c.globalCompositeOperation='lighter';
 if(tab===2){tokenPanel.render(c);return}
 const trans=clip(age/duration),view=[],rx=extraPitch,ry=userYaw;
 const frame=tab?null:job===0?fireflies():job===4?parallelFrame():actionFrame();
 const light=tab?'#fa882c':job===2?solo.mark.color:job===4?'#2561ff':'#0062ff';
 const lightMix=priorLight.length?ease(trans):1;
 lit=lightMix<1?priorLight.map(l=>({...l,alpha:l.alpha*(1-lightMix)})):[];
 // Thinking and Testing already compute occlusion in their own cameras.
 // A second housing mask would make brightness drift each cycle.
 lit.push({light,skipMask:(!tab&&job===0)||frame?.selfMasked,network:frame?.nodes?frame:null,alpha:lightMix});
 for(const layer of lit)aura(c,layer);
 const count=frame?.nodes?taskPoints(frame.nodes):frame?.cloud?.length??N;
 ensureCapacity(count);
 for(let i=0;i<dots.length;i++){
  const d=dots[i],last=d.p;
  if(d.flight&&(!playing||t-d.flight.start>=d.flight.span))d.flight=null;
  const move=d.flight;
  if(i>=count&&(!move||!move.source.amp)){d.p=d.flight=null;continue}
  // New points split away from the outgoing surface. Excess points follow
  // the arriving shape while dimming, instead of flashing at the origin.
  const tar=i>=count&&['branch','split','expand'].includes(move?.kind)
   ?{...move.source,x:0,y:-8,z:0,amp:0}:point(i%count,frame);
  const old=move?.source||tar;
  const local=move?.kind==='branch',full=move?.kind==='state'||move?.kind==='expand';
  const u=move?clip((t-move.start)/move.span):1;
  const progress=move?ease((u-.09*d.r)/.91):1;
  const bend=move?sin(Math.PI*progress):0;
  let x=mix(old.x,tar.x,progress),y=mix(old.y,tar.y,progress),z=mix(old.z,tar.z,progress);
  if(move){
   // Dampen the outgoing velocity before bending the path around the Y
   // axis. Local node changes only curl within their own small radius.
   const carry=u*move.span*Math.exp(-6*u)*(1-progress);
   x+=old.vx*carry;y+=old.vy*carry;z+=old.vz*carry;
   if(full){
    const a=(.41+.48*d.q)*bend,X=x*cos(a)+z*sin(a);
    z=z*cos(a)-x*sin(a);x=X;
    const b=(.18+.34*d.r)*bend,Y=y*cos(b)+x*sin(b);
    x=x*cos(b)-y*sin(b);y=Y
   }
   const radius=full?min(1,Math.max(.13,1-Math.hypot(x,y,z)/107))*(13+18*d.q):local?2:5;
   const spread=bend*radius;
   x+=spread*sin(d.a+progress*2);y+=spread*cos(d.a+progress*2);
   z+=spread*1.45*sin(3*d.a-progress*2)
  }
  const sz=mix(old.sz,tar.sz,progress)*(1-(full?.22:.06)*bend);
  const amp=mix(old.amp,i<count?tar.amp:0,progress)*(1-(full?.13:0)*bend);
  const targetFlat=tar.flat??(tab?1:0),flatten=mix(old.flat??targetFlat,targetFlat,progress);
  const fixed=mix(old.fixed||0,tar.fixed||0,progress),cut=mix(old.cut??0,!tab&&job===2?1:0,progress);
  const dt=last?t-last.time:0;
  const speed=dt>.0001?min(1/dt,165/max(.001,Math.hypot(x-last.x,y-last.y,z-last.z))):0;
  const p=d.p={x,y,z,sz,amp,flat:flatten,hue:tar.hue,fixed,cut,time:t,ink:move?.ink,blend:progress,
   vx:speed?(x-last.x)*speed:last?.vx||0,vy:speed?(y-last.y)*speed:last?.vy||0,vz:speed?(z-last.z)*speed:last?.vz||0};
  // Give the hub and arcs more parallax than the anchored rings. Even
  // at full drag two neighbouring amber halos must remain separate.
  const tilt=tab===1?(i<glyph.length?0:.7):mix(mix(1,.16,flatten),.1,!tab&&job===4?fixed:0);
  const yaw=ry*tilt,pi=rx*tilt,X=x*cos(yaw)+z*sin(yaw),Z=z*cos(yaw)-x*sin(yaw);
  const Y=y*cos(pi)-Z*sin(pi),depth=Z*cos(pi)+y*sin(pi);
  const cam=v3(X,Y,depth),f=clip((cam[2]+87)/174);
  const fac=mix(435/(435-cam[2]),1,flatten);
  // The idle prompt already has its own camera. Other pinned points receive
  // only the user's change in viewing angle, never a second projection.
  x=mix(mix(cam[0],X*.99,flatten*.74)*fac,!tab&&job===4?X:x,fixed);
  y=mix(mix(cam[1],Y*.99,flatten*.74)*fac,!tab&&job===4?Y:y,fixed)-3;
  let alpha=amp*mix(.2+1.09*pow(f,1.36),1,flatten);
  const rr=style.size*sz*mix(.61+.87*f,1,flatten)*fac;
  alpha*=mix(1,clip((96-y)/13),cut);
  p.sx=x;p.sy=y;
  if(alpha<.008)continue;
  if(full&&last&&dt>0&&dt<.09&&bend>.04){
   const dx=last.sx-x,dy=last.sy-y,dist=Math.hypot(dx,dy);
   const length=min(.03/dt,11/max(1,dist));
   if(dist>.4)for(let j=1;j<=2;j++){
    const b=j*.5*length;
    view.push([x+dx*b,y+dy*b,cam[2]-.5*j,rr*(1-.18*j),
     alpha*bend*(j===1?.21:.09)*min(1,dist/3),old.hue,tar.hue,progress,p.ink])
   }
  }
  view.push([x,y,cam[2],rr,alpha,old.hue,tar.hue,progress,p.ink,tar.raised])
 }
 view.sort((a,b)=>a[2]-b[2]);
 const cover=lit.reduce((sum,l)=>sum+(l.skipMask?0:l.alpha),0);
 if(!tab&&cover>0)occlude(view,cover);
 for(const [x,y,z,r,a,h0,h1,f,ink,raised] of view){
  if(!ink||f>.999){spark(x,y,r,h1,a,raised)}
  else{
   for(const [h,w] of ink)spark(x,y,r,h,a*(1-f)*w);
   spark(x,y,r,h1,a*f,raised)
  }
 }
 c.globalAlpha=1;c.globalCompositeOperation='source-over';
 c.textAlign='center';c.textBaseline='middle';c.font='550 '+max(12.4,10.5/S)+'px -apple-system,"PingFang SC",sans-serif';
 caption=null;
 if(tab){
  c.globalAlpha=ease((trans-.48)*2);
  c.fillStyle='#d5b892';c.fillText(english?'WEEK LEFT':'本周剩余',0,-56);
  if(countdown){
   c.fillStyle='#8ab9cd';c.fillText('RESET IN',0,39);
   const size=max(16,11/S);
   c.fillStyle='#efffff';c.font='600 '+size+'px monospace';
   raisedText(c,countdown,0,58,size,120,'#286fe1df',1.5)
  }
  else if(quotaValue==null)c.fillText(english?'No data':'暂无数据',0,50);
  else if(!quotaReset)c.fillText(english?'Reset unknown':'重置时间未知',0,50);
  else c.fillText(english?'Reset '+quotaReset:quotaReset+' 重置',0,50,136)
 }else{
  if(priorCaption&&trans<.42)caption={...priorCaption,alpha:priorCaption.alpha*(1-ease(trans/.42))};
  if(job===0&&trans>=.46)caption={text:'CODEX',color:palette[ice],alpha:ease((trans-.46)/.54)};
  if(job===2&&trans>=.46)caption={text:(solo.recent?(english?'Recent · ':'刚刚 · '):'')+
   (english?solo.mark.en:solo.mark.label),
   color:solo.mark.color,alpha:ease((trans-.46)/.54)};
  if(badge){
   // Completion never takes a branch away from a live session.
   const mark=prismAction({state:badge});
   c.globalAlpha=1;
   radial(c,99,-99,20,20,mark.color,.25);
   for(const [x,y] of mark.points)spark(99+x*.85,-99+y*.85,1.62,mark.hue,.95)
  }
  if(caption){c.globalAlpha=caption.alpha;c.fillStyle=caption.color;c.fillText(caption.text,0,96)}
 }
 c.globalAlpha=1
}
const tokenYaw=.184;
function reminder(){
 const compass=Number.isInteger(waitSlot)&&waitSlot>=0&&waitSlot<8;
 const s=art.width/284,x=compass?-98:101,y=compass?(tab===2?-101:-96):-102,breath=.5+.5*sin(tau*t/2.16);
 ctx.save();
 ctx.setTransform(s,0,0,s,art.width/2,art.height/2);
 ctx.globalCompositeOperation='lighter';
 ctx.globalAlpha=1;
 radial(ctx,x,y,17,17,prismChatColors[2],.16+.21*breath);
 spark(x,y,3.7+2*breath,chatHue+2,.98);
 if(compass){
  const hue=Number.isInteger(waitColor)&&prismChatColors[waitColor]?chatHue+waitColor:chatHue+2;
  const angle=i=>i*tau/8-Math.PI/2;
  for(let i=0;i<8;i++)if(i!==waitSlot)spark(x+12*cos(angle(i)),y+12*sin(angle(i)),1.22,2,.42);
  for(let j=-4;j<=4;j++){
   const a=angle(waitSlot)+.092*j;
   spark(x+12*cos(a),y+12*sin(a),j?1.78:2.44,hue,.95-.12*abs(j))
  }
 }else{
  for(let i=0;i<16;i++){
   const a=i*tau/16,r=9+2.2*breath;
   spark(x+r*cos(a),y+r*sin(a),1.16,chatHue+2,.56+.33*breath)
  }
 }
 ctx.restore()
}
function draw(){
 if(!W)return;
 g.resetTransform();g.drawImage(bg,0,0);
 const yaw=tab===2?tokenYaw:.235+.045*sin(t*.33),pitch=tab===2?.121:.195+.025*sin(t*.38);
 ca=cos(yaw);sa=sin(yaw);ce=cos(pitch);se=sin(pitch);
 g.setTransform(S*D,0,0,S*D,screenX*D,screenY*D);
 renderParticles();
 if(waitingElsewhere)reminder();
 housing();
 g.resetTransform()
}
function resize(){
 const w=cv.clientWidth,h=cv.clientHeight;if(!w||!h)return;
 W=w;H=h;D=clip(devicePixelRatio||1,1.4,2.3);cv.width=round(W*D);cv.height=round(H*D);
 if(tab===2){
  S=min(W/350,(H-(W<530?99:85))/337);
  screenX=W*.5+6*S;screenY=H*.5-26*S+2;
  if(dates)Object.assign(dates.style,{width:224*S+'px',height:57*S+'px',
   top:screenY+57*S+'px',left:screenX-(40*sin(tokenYaw)+112)*S+'px'})
 }else{
  S=min((H-86)/392,W/406);screenX=W*.5+7*S;screenY=H*.5-14*S+3;
 }
 const n=round(284*max(S*D,2.5));if(n!==art.width)art.width=art.height=n;
 environment();draw()
}
// Isolate the old hub or surviving seat as the source of an expanding
// shape. Preserve all remaining visible points as a separate inward trail.
function isolate(first,length,count){
 const prior=dots.map(d=>d.p);
 const retiring=prior.filter((p,i)=>p?.amp&&(i<first||i>=first+length));
 ensureCapacity(count+retiring.length);
 dots.forEach((d,i)=>{
  d.p=i<length?prior[first+i]:i<count?null:retiring[i-count]||null;
  d.flight=null
 })
}
function change(span=.78,kind='state',branches=null,seat=-1){
 if(!tab&&job===2)ensureCapacity(actionFrame().cloud.length);
 if(!tab&&job===0)ensureCapacity(idleCloud.length);
 if(kind==='split')isolate(0,hubCount,taskPoints(tasks));
 if(kind==='expand')isolate(hubCount+seat*branchCount,branchCount,solo.cloud.length);
 if(!branches){
  priorCaption=kind==='quota'?null:caption;
  priorLight=lit.filter(l=>l.alpha>.002);
  duration=span;age=playing?0:span
 }
 const surface=dots.slice(0,kind==='expand'?55:dots.length).map(d=>d.p).filter(p=>p&&p.amp>.03);
 dots.forEach((d,i)=>{
  if(branches&&!branches.has(floor((i-hubCount)/branchCount)))return;
  let source=d.p;
  if(!source&&surface.length&&(kind==='state'||kind==='expand')){
   source={...surface[floor(d.q*surface.length)],amp:0}
  }
  if(!source&&(kind==='branch'||kind==='split')&&i<taskPoints(tasks)){
   const r=4+14*d.r;
   source={x:r*cos(d.a),y:r*sin(d.a)-8,z:12*(2*d.q-1),sz:1.4,amp:0,flat:.55,hue:2,vx:0,vy:0,vz:0}
  }
  d.flight=source&&playing?{kind,source,start:t,span,ink:inks(source)}:null
 });
 draw()
}
function leaveTab(){
 // Never carry a previous page's percentage, task, or trails across a tap.
 dots.forEach(d=>{d.flight=d.p=null});
 lit=[];priorLight=[];caption=priorCaption=null;age=duration
}
function setTokens(data,day=6,inspect=false){
 if(!tokenPanel)tokenPanel=createTokenPanel();
 tokenPanel.update(data,day,inspect);
 if(tab===2){draw();return}
 tab=2;setTasks([],false);
 resetView();userYaw=extraPitch=0;
 leaveTab();
 resize()
}
function setQuota(value,reset=''){
 if(tab===1&&quotaValue===value&&quotaReset===reset)return;
 const previous=tab;
 tab=1;quotaValue=value;quotaReset=reset;countdown='';
 genGlyph();setTasks([],false);resetView();
 if(previous===1)change(.46,'quota');
 else{leaveTab();if(previous===2)resize();else draw()}
}
function setCountdown(value){
 if(countdown===value)return;
 countdown=value;
 if(tab===1)draw()
}
function update(list,total=list.length,result=null) {
 const previous=tab;
 tab=0;
 const transient=!!(result?.seats.length||result?.returning);
 const mark=(total||transient)?result?.badge:null,badgeChanged=badge!==mark;
 badge=mark;
 const single=transient?null:total===1?list[0]:!total&&result?{state:result.state}:null;
 const next=single?2:total||transient?4:0;
 const seat=job===4&&single?.id?tasks.findIndex(task=>task.id===single.id):-1;
 const changed=single&&solo?.mark!==prismAction(single);
 const recentChanged=single&&solo?.recent!==!!single.recent;
 if(changed)solo=soloLayout(single);
 else if(recentChanged)solo.recent=!!single.recent;
 if(single&&solo.kind==='coding'&&(changed||next!==job)){
  solo.snippet=nextSnippet;
  // Reduced motion still shows a complete, readable first snippet.
  codingStart=t-(playing?0:3)
 }
 const shown=transient?[...list,...result.seats]:list;
 setTasks(next===4?shown:[],!previous&&next===job&&job===4);
 if(previous||next!==job||changed){
  if(next===0&&job!==0)idleStart=t;
  job=next;resetView();
  if(previous){leaveTab();if(previous===2)resize();else draw()}
  else if(next===4)change(.68,'split');
  else if(seat!==-1)change(.64,'expand',null,seat);
  else change()
 }else if(recentChanged||badgeChanged)draw()
}
cv.onpointerdown=e=>{
 if(drag||!e.isPrimary||e.button!==0)return;
 cv.setPointerCapture(e.pointerId);
 drag={id:e.pointerId,x:e.clientX,y:e.clientY}
};
cv.onpointermove=e=>{
 if(!drag||drag.id!==e.pointerId)return;
 const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
 if(Math.hypot(dx,dy)<=7){resetView();return}
 goYaw=.62*Math.tanh(dx/(94*S));
 goPitch=-.48*Math.tanh(dy/(89*S))
};
function release(e){
 if(!drag||drag.id!==e.pointerId)return;
 cancelDrag()
}
cv.onpointerup=cv.onpointercancel=cv.onlostpointercapture=release;
function cancelDrag(){drag=null;resetView()}
function resetView(){goYaw=goPitch=0}
function loop(now){
 if(!root.isConnected)return;
 requestAnimationFrame(loop);
 if(document.hidden||!W)return;
 const dt=lastTime?min(.067,(now-lastTime)*.001):(tab===2?.033:.016);
 if(dt<(tab===2?.03:.012))return;lastTime=now;
 if(playing){t+=dt*style.speed;age+=dt}
 const moving=abs(userYaw)+abs(extraPitch)>0;
 const e=1-Math.exp(-dt*(drag?15:7));
 userYaw=mix(userYaw,goYaw,e);extraPitch=mix(extraPitch,goPitch,e);
 if(!drag&&abs(userYaw)+abs(extraPitch)<.0001)userYaw=extraPitch=0;
 if(playing||drag||moving)draw()
}
resize();
new ResizeObserver(resize).observe(cv);
requestAnimationFrame(loop);
function settle(){leaveTab();draw()}
function setWaiting(value,slot,color){
 if(waitingElsewhere===value&&waitSlot===slot&&waitColor===color)return;
 waitingElsewhere=value;waitSlot=slot;waitColor=color;
 draw()
}
function setLanguage(lang,reset=quotaReset){
 english=lang==='en';
 quotaReset=reset;
 priorCaption=null;
 draw()
}
return {update,setQuota,setCountdown,setTokens,setWaiting,setLanguage,settle,resetView,cancelDrag,setPlaying(value){playing=value;lastTime=0;if(!value)settle()},get playing(){return playing}}
}
