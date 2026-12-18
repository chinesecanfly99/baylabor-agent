/* Small original WebGL character. One indexed mesh reused for all articulated parts. */
let scene=null,speaking=false,utterance=null;
const synth=window.speechSynthesis;
function createScene(canvas){
 const gl=canvas.getContext('webgl',{antialias:true,alpha:true,powerPreference:'low-power'});
 if(!gl)return null;
 const program=gl.createProgram();
 function shader(type,src){
  const obj=gl.createShader(type);gl.shaderSource(obj,src);gl.compileShader(obj);
  if(!gl.getShaderParameter(obj,gl.COMPILE_STATUS))throw Error('Stage unavailable');
  gl.attachShader(program,obj);gl.deleteShader(obj);
 }
 shader(gl.VERTEX_SHADER,[
 'attribute vec3 point;uniform vec3 pos,size;uniform float tilt,turn,ratio,roundness,nod,taper;varying mediump vec3 normal,surface;',
 'void main(){float a=cos(tilt),b=sin(tilt),c=cos(turn),s=sin(turn);',
 'mat3 spin=mat3(c,0.,-s, 0.,1.,0., s,0.,c);mat3 rot=mat3(a,b,0.,-b,a,0.,0.,0.,1.);',
 'vec3 shape=sign(point)*pow(abs(point),vec3(roundness));',
 'float f=cos(nod),g=sin(nod);mat3 head=mat3(f,g,0.,-g,f,0.,0.,0.,1.);',
 'float k=1.-taper*shape.y;shape.xz*=k;',
 'vec3 v=spin*head*(pos+rot*(size*shape));',
 'vec3 grad=sign(point)*pow(abs(point),vec3(2.-roundness));',
 'grad.xz/=k;grad.y+=taper*dot(grad.xz,shape.xz)/k;',
 'surface=size*shape;normal=spin*head*rot*(grad/size);',
 'gl_Position=vec4(v.x/ratio,v.y,-v.z*.35,1.37-v.z*.072);}'].join('\n'));
 shader(gl.FRAGMENT_SHADER,[
 'precision mediump float;varying mediump vec3 normal,surface;uniform vec3 paint;uniform float gloss;',
 'uniform vec4 expression;uniform float pixel;',
 'float ink(float d){return 1.-smoothstep(-pixel*.72,pixel*.72,d);}',
 'float pill(vec2 p,vec2 halfLine,float r){return length(p-clamp(p,-halfLine,halfLine))-r;}',
 'float stroke(vec2 p,vec2 a,vec2 b){vec2 d=b-a;return length(p-a-d*clamp(dot(p-a,d)/dot(d,d),0.,1.));}',
 'void main(){vec3 n=normalize(normal);vec3 light=normalize(vec3(-.48,.84,.7));',
 'float hi=pow(max(0.,dot(n,normalize(light+vec3(0.,0.,1.)))),16.);',
 'float rim=pow(1.-max(0.,n.z),3.);float bounce=max(-n.y,0.);',
 'float diffuse=smoothstep(-.83,.86,dot(n,light));',
 'vec3 rgb=paint*mix(vec3(.61,.762,.757),vec3(1.,1.,1.),diffuse);',
 'float spec=pow(hi,5.);',
 'rgb+=bounce*vec3(.035,.061,.064)+gloss*(.45*hi+.52*spec)+rim*vec3(.091,.145,.138);',
 'if(gloss<0.)rgb=paint*(.94+.08*diffuse);',
 // Draw features directly on the curved visor, with subpixel coverage at every zoom.
 'if(expression.x<0. && surface.z>0.){',
 ' vec2 joint=vec2(-.014,-.038);',
 ' float check=min(stroke(surface.xy,vec2(-.065,.008),joint),stroke(surface.xy,joint,vec2(.064,.04)));',
 ' rgb=mix(rgb,vec3(1.,.98,.94),ink(check-.017));',
 '}else if(expression.x>0. && surface.z>0.){',
 ' vec2 p=vec2(abs(surface.x),surface.y);',
 ' vec2 q=vec2(p.x-.29,p.y-.035);',
 ' float eye=pill(q,vec2(0.,mix(.072,.093,expression.z)*expression.y),.058);',
 ' float closed=pill(q,vec2(.056,0.),.014);',
 ' rgb=mix(rgb,vec3(.783,1.,.923),ink(mix(closed,eye,expression.y)));',
 ' float cheek=pill(p-vec2(.435,-.138),vec2(.033,0.),.029);',
 ' rgb=mix(rgb,vec3(1.,.705,.473),ink(cheek));',
 ' vec2 v=vec2(p.x,p.y+.038);',
 ' float arc=-v.y>.54*v.x?abs(length(v)-.121):length(v-vec2(.106,-.058));',
 ' float lip=arc-.023;',
 ' if(expression.w>.001){lip=min(lip,(length(vec2(p.x,(p.y+.123)*.095/expression.w))-.095));}',
 ' rgb=mix(rgb,vec3(.70,1.,.894),ink(lip));',
 '}',
 'gl_FragColor=vec4(rgb,1.);}'].join('\n'));
 gl.linkProgram(program);if(!gl.getProgramParameter(program,gl.LINK_STATUS))return null;
 gl.useProgram(program);gl.enable(gl.DEPTH_TEST);
 const u={};for(const name of ['pos','size','paint','turn','tilt','gloss','ratio','roundness','nod','taper','expression','pixel'])u[name]=gl.getUniformLocation(program,name);
 const pts=[],ids=[],N=56,M=34;
 for(let i=0;i<=M;i++)for(let j=0;j<=N;j++){
  const a=i*Math.PI/M,b=j*2*Math.PI/N;
  pts.push(Math.sin(a)*Math.cos(b),Math.cos(a),Math.sin(a)*Math.sin(b));
  if(i&&j){const q=pts.length/3-1;ids.push(q,q-1,q-N-1,q-1,q-N-2,q-N-1)}
 }
 function buffer(type,values){gl.bindBuffer(type,gl.createBuffer());gl.bufferData(type,values,gl.STATIC_DRAW)}
 buffer(gl.ARRAY_BUFFER,new Float32Array(pts));buffer(gl.ELEMENT_ARRAY_BUFFER,new Uint16Array(ids));
 const loc=gl.getAttribLocation(program,'point');gl.vertexAttribPointer(loc,3,gl.FLOAT,false,0,0);gl.enableVertexAttribArray(loc);
 const pearl=[.98,1,.993],seafoam=[.685,.894,.856],jade=[.086,.673,.547],mint=[.422,.858,.766],
       visor=[.058,.222,.224],badge=[.018,.57,.458],gold=[1,.694,.245];
 function ball(x,y,z,w,h,d,col,r=0,g=.12,power=1,taper=0){
  gl.uniform1f(u.roundness,power);gl.uniform1f(u.taper,taper);
  gl.uniform3f(u.pos,x,y,z);gl.uniform3f(u.size,w,h,d);gl.uniform3fv(u.paint,col);
  gl.uniform1f(u.tilt,r);gl.uniform1f(u.gloss,g);gl.drawElements(gl.TRIANGLES,ids.length,gl.UNSIGNED_SHORT,0);
 }
 let yaw=0,last=0,alive=false,start=0,drag=null,frameId=0;
 canvas.onpointerdown=e=>{drag=e.clientX;canvas.setPointerCapture(e.pointerId)};
 canvas.onpointerup=canvas.onpointercancel=()=>drag=null;
 canvas.onpointermove=e=>{if(drag!=null){yaw=Math.max(-1.4,Math.min(1.4,yaw+(e.clientX-drag)*.012));drag=e.clientX}};
 const reduced=matchMedia('(prefers-reduced-motion: reduce)');
 function frame(now){
  if(!alive)return;
  frameId=requestAnimationFrame(frame);if(now-last<33||document.hidden||!canvas.clientWidth)return;
  last=now;
  // Supersample the small character. Bound the backing buffer on high-DPI displays.
  const cw=canvas.clientWidth,ch=canvas.clientHeight;
  if(!cw||!ch)return;
  const scale=Math.min(3.5,Math.sqrt(1400000/(cw*ch)),Math.max(2,window.devicePixelRatio*1.4));
  const w=Math.round(cw*scale),h=Math.round(ch*scale);
  if(!h)return;if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;gl.viewport(0,0,w,h)}
  gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.uniform1f(u.ratio,w/h);
  const t=reduced.matches?0:now/1000,breathe=Math.sin(t*2.1)*.026;
  if(drag===null)yaw*=.94;
  const listening=canvas.parentNode.dataset.phase==='listening';
  const enter=reduced.matches?0:Math.exp(-(now-start)/270);
  gl.uniform1f(u.turn,yaw+Math.sin(t*.88)*.086+1.16*enter);
  gl.uniform1f(u.nod,0);
  const float=breathe*.8+(speaking?.012*Math.sin(t*7):0),y=.082+float;
  // Boot soles sit below the pearl shell. Hands and head move independently.
  for(const side of [-1,1]){
   ball(side*.222,-.858+float,.015,.215,.132,.234,mint,side*.065,.18,.8);
   ball(side*.22,-.803+float,.036,.22,.11,.236,pearl,side*.12,.11,.82);
  }
  ball(0,-.608+float,0,.425,.317,.355,pearl,0,.145,.81);
  ball(0,-.371+float,0,.401,.102,.328,seafoam,0,.08,.78);
  gl.uniform1f(u.pixel,2.74/h);
  gl.uniform4f(u.expression,-1,0,0,0);
  ball(0,-.56+float,.339,.13,.119,.042,badge,0,.16,.83,-.23);
  gl.uniform4f(u.expression,0,0,0,0);
  ball(-.506,-.57+float,.072,.133,.233,.141,mint,-.635,.2);
  const wave=(speaking||enter>.15)?.25*Math.sin(t*6):.049*Math.sin(t*1.8);
  ball(.426,-.538+float,.045,.153,.184,.15,jade,-.72,.15);
  ball(.608+wave*.063,-.493+float+wave*.098,.155,.139,.25,.161,mint,-.956+wave,.24);
  gl.uniform1f(u.nod,(listening?.088:-.02)+.021*Math.sin(t*1.47)-.094*enter);
  for(const side of [-1,1]){
   ball(.805*side,y-.014,-.02,.17,.249,.231,jade,0,.242,.86);
   ball(.891*side,y-.014,.001,.094,.164,.187,mint,0,.21,.89);
  }
  // Spring stem, amber bud and a tapered leaf with a raised central vein.
  const sway=.04*Math.sin(t*1.79);
  ball(-.056,y+.639,-.044,.039,.127,.038,[.026,.487,.423],.604,.125);
  ball(-.165,y+.728,-.044,.056,.141,.045,[.026,.487,.423],1.18,.125);
  ball(-.311,y+.781,-.009,.119,.119,.119,gold,0,.34);
  ball(.201,y+.773,-.038,.158,.326,.085,[.043,.697,.489],-1.046+sway,.267,.98,.38);
  ball(.17,y+.74,.036,.014,.189,.01,[.447,.917,.71],-1.05+sway,.082);
  ball(0,y,0,.83,.574,.575,pearl,0,.218,.818);
  ball(0,y-.017,.36,.695,.427,.243,seafoam,0,.171,.819);
  const blink=reduced.matches?1:1-.97*Math.pow(Math.max(0,Math.cos(t*1.69)),110);
  const mouth=speaking?.04+.039*(1+Math.sin(18*t)):0;
  gl.uniform4f(u.expression,1,blink,listening?1:0,mouth);
  ball(0,y-.023,.39,.671,.398,.237,visor,0,.242,.816);
  gl.uniform4f(u.expression,0,0,0,0);

 }
 return {show:()=>{if(!alive){alive=true;start=performance.now();frameId=requestAnimationFrame(frame)}},
         hide:()=>{alive=false;cancelAnimationFrame(frameId)}};
}
function stageOpen(on){
 stopSpeaking();
 if(!on){scene?.hide();return}
 if(!scene){
  try{scene=createScene(byId('avatar'))}catch{}
  if(!scene){byId('avatar').hidden=true;byId('flatBay').innerHTML='<svg viewBox="0 0 400 400" aria-hidden="true"><use href="#bayMark"/></svg>'}
 }
 scene?.show();
}
// WebKit can list the same installed voice as default, compact and enhanced.
function coachVoices(lang){
 const voices=[],names=new Set(),uris=new Set(),target=lang==='en'?'en-us':lang.toLowerCase();
 const locale=v=>(v.lang||'').toLowerCase().replaceAll('_','-');
 const score=v=>Number(locale(v)===target)*8+Number(!!v.localService)*4+Number(!!v.default)*2+Number(/enhanced|premium|增强|增強/i.test(v.name));
 let all=[];
 try{all=Array.from(synth?.getVoices?.()||[])}catch{}
 const matches=v=>{
  const tag=locale(v);
  const cantonese=/^yue(-|$)|^zh(-hant)?-(hk|mo)(-|$)/.test(tag);
  if(lang==='zh-HK')return cantonese;
  return lang==='en'?/^en(-|$)/.test(tag):/^zh(-|$)/.test(tag)&&!cantonese;
 };
 for(const v of all.filter(matches).sort((a,b)=>score(b)-score(a))){
  const label=(v.name||'').normalize('NFKC').replace(/\s*\((?:enhanced|premium|compact|default|增强版?|增強版?|优质|優質|系统默认|系統預設)\)\s*$/i,'').trim();
  const name=label.toLowerCase().replace(/[\s·_-]/g,'').replace(/^(婷婷|tingting)$/,'tingting');
  if(!name||names.has(name)||v.voiceURI&&uris.has(v.voiceURI))continue;
  names.add(name);uris.add(v.voiceURI);
  voices.push({id:name,label:name==='tingting'&&lang!=='en'?'婷婷':label,voice:v});
 }
 return voices;
}
function populateVoices(){
 const select=byId('voiceList'),old=select.value,choices=coachVoices(currentLang);
 select.replaceChildren();
 if(!choices.length)select.add(new Option(tr('系统默认','粵語朗讀','System default'),''));
 for(const v of choices)select.add(new Option(v.label,v.id));
 if(choices.some(o=>o.id===old))select.value=old;
 select.disabled=choices.length<=1;
}
function selectStudio(offer){
 byId('coachSwitch').classList.toggle('selected',!offer);
 byId('offerSwitch').classList.toggle('selected',offer);
 byId('coachTitle').closest('section').hidden=offer;byId('offerTitle').closest('section').hidden=!offer;
 for(const id of ['tab-tools','tab-career']){
  const selected=byId('view-tools').classList.contains('show')&&(id==='tab-career')===offer;
  byId(id).classList.toggle('active',selected);byId(id).setAttribute('aria-current',String(selected));
 }
 stopVoice();stageOpen(!offer);
}
