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
 'gl_Position=vec4(v.x/ratio,v.y,-v.z*.35,1.42-v.z*.072);}'].join('\n'));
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
 'vec3 rgb=paint*mix(vec3(.805,.741,.71),vec3(1.,1.,1.),diffuse);',
 'float spec=pow(hi,5.);',
 'rgb+=bounce*vec3(.023,.021,.02)+gloss*(.23*hi+.12*spec)+rim*vec3(.059,.056,.055);',
 'if(gloss<0.)rgb=paint*(.94+.08*diffuse);',
 // Draw features directly on the curved visor, with subpixel coverage at every zoom.
 'if(expression.x<0. && surface.z>0.){',
 ' vec2 joint=vec2(-.014,-.038);',
 ' float check=min(stroke(surface.xy,vec2(-.065,.008),joint),stroke(surface.xy,joint,vec2(.064,.04)));',
 ' rgb=mix(rgb,vec3(1.,.98,.94),ink(check-.017));',
 '}else if(expression.x>0. && surface.z>0.){',
 ' vec2 p=vec2(abs(surface.x),surface.y);',
 ' vec2 e=vec2(abs(p.x-.287),p.y+.014);',
 ' float arc=e.y>=.364*e.x?abs(length(e)-.103):length(e-vec2(.0968,.0352));',
 ' float closed=pill(e-vec2(0.,.04),vec2(.083,0.),.016);',
 ' float attentive=pill(e-vec2(0.,.04),vec2(0.,.069),.049);',
 ' float eyes=mix(closed,mix(arc-.025,attentive,expression.z),expression.y);',
 ' rgb=mix(rgb,vec3(1.,.95,.845),ink(eyes));',
 ' float cheek=pill(p-vec2(.44,-.095),vec2(.037,0.),.029);',
 ' rgb=mix(rgb,vec3(1.,.658,.46),ink(cheek));',
 ' vec2 mouth=vec2(p.x,(p.y+.075)*.098/expression.w);',
 ' float lip=max(length(mouth)-.1,mouth.y-.026+2.2*mouth.x*mouth.x);',
 ' rgb=mix(rgb,vec3(1.,.749,.583),ink(lip));',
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
 const pearl=[1,.975,.938],cream=[1,0.945,0.886],apricot=[0.91,0.639,0.404],gold=[1,0.859,0.608],
       cocoa=[0.314,0.224,0.208],badge=[0.91,0.529,0.286];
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
  const float=breathe*.74+(speaking?.012*Math.sin(t*7):0),y=.19+float;
  // A striped tail curls behind the body, with a little follow-through at the tip.
  for(let i=0;i<=8;i++){
   const q=i/8;
   ball(-.235-.63*Math.sin(q*1.38),-.72+float+.207*q*q*q+.052*q*Math.sin(t*2.3),-.168,
        .142,.142,.14,[4,6].includes(i)?pearl:apricot,0,.1);
  }
  for(const side of [-1,1]){
   ball(side*.215,-.889+float,.063,.188,.111,.219,gold,side*.042,.15,.8);
   ball(side*.21,-.828+float,.08,.206,.135,.222,pearl,side*.055,.13,.82);
  }
  ball(0,-.599+float,0,.419,.354,.355,pearl,0,.13,.815);
  ball(0,-.34+float,0,.408,.106,.37,apricot,0,.19,.82);
  gl.uniform1f(u.pixel,2.8/h);
  gl.uniform4f(u.expression,-1,0,0,0);
  ball(0,-.56+float,.339,.13,.119,.042,badge,0,.16,.83,-.23);
  gl.uniform4f(u.expression,0,0,0,0);
  ball(-.475,-.542+float,.085,.133,.201,.137,gold,-.42,.17);
  const wave=(speaking||enter>.15)?.22*Math.sin(t*6):.056*Math.sin(t*1.8);
  ball(.419,-.502+float,.16,.128,.15,.14,apricot,-.58,.13);
  ball(.524+wave*.054,-.411+float+wave*.08,.326,.127,.227,.13,gold,-.76+wave,.21);
  gl.uniform1f(u.nod,(listening?.104:-.017)+.024*Math.sin(t*1.47)-.1*enter);
  for(const side of [-1,1]){
   const flick=side*(-.334+.036*Math.sin(t*2.8+side));
   // Tapered ear shells and recessed inner panels turn with the head.
   ball(.546*side,y+.418,-.061,.252,.397,.18,apricot,flick,.3,.91,.5);
   ball(.547*side,y+.413,.036,.179,.301,.11,gold,flick,.22,.88,.46);
   ball(.802*side,y-.074,-.004,.148,.252,.226,apricot,0,.245,.83);
   ball(.883*side,y-.074,.017,.115,.202,.184,gold,0,.26,.85);
  }
  ball(0,y,0,.823,.565,.584,pearl,0,.235,.819);
  ball(0,y-.045,.374,.688,.432,.231,cream,0,.135,.81);
  const blink=reduced.matches?1:1-.97*Math.pow(Math.max(0,Math.cos(t*1.69)),110);
  const mouth=speaking?.062+.038*(1+Math.sin(18*t)):.102;
  gl.uniform4f(u.expression,1,blink,listening?1:0,mouth);
  ball(0,y-.05,.39,.662,.407,.24,cocoa,0,.095,.768);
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
function populateVoices(){
 const select=byId('voiceList'),old=select.value;
 select.replaceChildren(new Option(tr('系统默认音色','系統預設聲音','Default voice'),''));
 for(const v of synth?.getVoices()||[]){
  if(v.lang.toLowerCase().startsWith(currentLang==='en'?'en':'zh')||currentLang==='zh-HK'&&v.lang.startsWith('yue'))select.add(new Option(v.name,v.voiceURI));
 }
 if([...select.options].some(o=>o.value===old))select.value=old;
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
