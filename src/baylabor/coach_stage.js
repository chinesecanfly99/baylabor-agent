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
 'attribute vec3 point;uniform vec3 pos,size;uniform float tilt,turn,ratio,roundness,nod;varying vec3 normal;',
 'void main(){float a=cos(tilt),b=sin(tilt),c=cos(turn),s=sin(turn);',
 'mat3 spin=mat3(c,0.,-s, 0.,1.,0., s,0.,c);mat3 rot=mat3(a,b,0.,-b,a,0.,0.,0.,1.);',
 'vec3 shape=sign(point)*pow(abs(point),vec3(roundness));',
 'float f=cos(nod),g=sin(nod);mat3 head=mat3(f,g,0.,-g,f,0.,0.,0.,1.);',
 'vec3 v=spin*head*(pos+rot*(size*shape));',
 'normal=spin*head*rot*(sign(point)*pow(abs(point),vec3(2.-roundness))/size);',
 'gl_Position=vec4(v.x/ratio,v.y,-v.z*.35,1.22-v.z*.095);}'].join('\n'));
 shader(gl.FRAGMENT_SHADER,[
 'precision mediump float;varying vec3 normal;uniform vec3 paint;uniform float gloss;',
 'void main(){vec3 n=normalize(normal);vec3 light=normalize(vec3(-.48,.84,.7));',
 'float hi=pow(max(0.,dot(n,normalize(light+vec3(0.,0.,1.)))),16.);',
 'float rim=pow(1.-max(0.,n.z),3.);float bounce=max(-n.y,0.);',
 'float diffuse=smoothstep(-.83,.86,dot(n,light));',
 'vec3 rgb=paint*mix(vec3(.61,.78,.78),vec3(1.04,1.02,.99),diffuse);',
 'rgb+=bounce*vec3(.018,.045,.06)+hi*gloss+rim*vec3(.055,.11,.1);',
 'if(gloss<0.)rgb=paint*(.94+.08*diffuse);',
 'gl_FragColor=vec4(rgb,1.);}'].join('\n'));
 gl.linkProgram(program);if(!gl.getProgramParameter(program,gl.LINK_STATUS))return null;
 gl.useProgram(program);gl.enable(gl.DEPTH_TEST);
 const u={};for(const name of ['pos','size','paint','turn','tilt','gloss','ratio','roundness','nod'])u[name]=gl.getUniformLocation(program,name);
 const pts=[],ids=[],N=36;
 for(let i=0;i<=22;i++)for(let j=0;j<=N;j++){
  const a=i*Math.PI/22,b=j*2*Math.PI/N;
  pts.push(Math.sin(a)*Math.cos(b),Math.cos(a),Math.sin(a)*Math.sin(b));
  if(i&&j){const q=pts.length/3-1;ids.push(q,q-1,q-N-1,q-1,q-N-2,q-N-1)}
 }
 function buffer(type,values){gl.bindBuffer(type,gl.createBuffer());gl.bufferData(type,values,gl.STATIC_DRAW)}
 buffer(gl.ARRAY_BUFFER,new Float32Array(pts));buffer(gl.ELEMENT_ARRAY_BUFFER,new Uint16Array(ids));
 const loc=gl.getAttribLocation(program,'point');gl.vertexAttribPointer(loc,3,gl.FLOAT,false,0,0);gl.enableVertexAttribArray(loc);
 const pearl=[.994,1,.99],mint=[.31,.865,.765],deep=[.055,.255,.275],leaf=[.04,.714,.535],glow=[.715,1.08,.954],amber=[1,.706,.286];
 function ball(x,y,z,w,h,d,col,r=0,g=.057,power=1){
  gl.uniform1f(u.roundness,power);
  gl.uniform3f(u.pos,x,y,z);gl.uniform3f(u.size,w,h,d);gl.uniform3fv(u.paint,col);
  gl.uniform1f(u.tilt,r);gl.uniform1f(u.gloss,g);gl.drawElements(gl.TRIANGLES,ids.length,gl.UNSIGNED_SHORT,0);
 }
 let yaw=0,last=0,alive=false,start=0,drag=null;
 canvas.onpointerdown=e=>{drag=e.clientX;canvas.setPointerCapture(e.pointerId)};
 canvas.onpointerup=canvas.onpointercancel=()=>drag=null;
 canvas.onpointermove=e=>{if(drag!=null){yaw=Math.max(-1.4,Math.min(1.4,yaw+(e.clientX-drag)*.012));drag=e.clientX}};
 const reduced=matchMedia('(prefers-reduced-motion: reduce)');
 function frame(now){
  if(!alive)return;
  requestAnimationFrame(frame);if(now-last<33||document.hidden||!canvas.clientWidth)return;
  last=now;
  const scale=Math.min(window.devicePixelRatio,1.65),w=Math.floor(canvas.clientWidth*scale),h=Math.floor(canvas.clientHeight*scale);
  if(!h)return;if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;gl.viewport(0,0,w,h)}
  gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.uniform1f(u.ratio,w/h);
  const t=reduced.matches?0:now/1000,breathe=Math.sin(t*2.1)*.026;
  if(drag===null)yaw*=.94;
  const listening=canvas.parentNode.dataset.phase==='listening';
  const enter=reduced.matches?0:Math.exp(-(now-start)/270);
  gl.uniform1f(u.turn,yaw+Math.sin(t*.88)*.086+1.16*enter);
  gl.uniform1f(u.nod,0);
  const float=breathe+(speaking?.014*Math.sin(t*7):0),y=.122+float;
  // Short boots and a curved enamel chest badge.
  for(const side of [-1,1]){
   ball(side*.217,-.867+float,.042,.21,.125,.23,mint,side*.08,.045,.78);
   ball(side*.217,-.829+float,.068,.216,.13,.23,pearl,side*.08,.05,.78);
   const lift=side>0&&(speaking||enter>.12)?.16+.068*Math.sin(6*t):.019*Math.sin(2*t);
   ball(side*.516,-.574+float+lift,0,.145,.256,.143,mint,side*(-.64-lift*4),.05,.9);
   ball(side*.48,-.48+float+lift,-.03,.154,.18,.13,leaf);
  }
  ball(0,-.59+float,0,.43,.34,.358,pearl,0,.04,.82);
  ball(0,-.546+float,.318,.129,.143,.044,leaf,0,.04,.84);
  ball(-.035,-.565+float,.37,.052,.017,.019,glow,-.75,-1);
  ball(.027,-.542+float,.37,.08,.017,.019,glow,.84,-1);
  gl.uniform1f(u.nod,(listening?.095:-.023)+.026*Math.sin(t*1.4)-.11*enter);
  for(const side of [-1,1]){
   ball(side*.78,y-.038,0,.157,.225,.208,leaf,0,.035,.83);
   ball(side*.843,y-.038,.017,.112,.178,.174,mint,0,.075,.85);
  }
  ball(0,y,0,.828,.593,.568,pearl,0,.08,.78);
  ball(0,y-.012,.378,.704,.46,.237,[.61,.84,.798],0,.04,.79);
  ball(0,y-.012,.392,.685,.44,.243,deep,0,.047,.77);
  const blink=reduced.matches?1:1-.87*Math.pow(Math.max(0,Math.cos(t*1.69)),140);
  for(const side of [-1,1]){
   ball(side*.277,y+.022,.631,.061,(listening?.132:.115)*blink,.025,glow,0,-1,.78);
   if(blink>.77)ball(side*.277-.012,y+.076,.657,.025,.028,.006,[1,1,1],0,-1);
   ball(side*.426,y-.133,.596,.077,.025,.017,[1,.678,.514],0,-1,.8);
  }
  const mouth=speaking?.026+.038*(1+Math.sin(19*t)):0;
  if(speaking)ball(0,y-.12,.642,.078,mouth,.02,glow,0,-1);
  for(let i=-6;i<=6;i++)ball(i*.016,y-.152+i*i*.00178,.64,.022,.02,.013,glow,0,-1);
  ball(-.05,y+.625,0,.032,.139,.032,leaf,.57);
  ball(-.153,y+.741,0,.086,.086,.086,amber,0,.11);
  ball(.14,y+.694,.01,.23,.098,.083,leaf,.52+Math.sin(t*1.75)*.062,.062);
  ball(.133,y+.694,.082,.16,.013,.012,mint,.52+Math.sin(t*1.75)*.062);

 }
 return {show:()=>{if(!alive){alive=true;start=performance.now();requestAnimationFrame(frame)}},hide:()=>alive=false};
}
function stageOpen(on){
 stopSpeaking();
 if(!on){scene?.hide();return}
 if(!scene){
  try{scene=createScene(byId('avatar'))}catch{}
  if(!scene){byId('avatar').hidden=true;byId('flatBay').innerHTML='<svg viewBox="0 0 110 106" aria-hidden="true"><use href="#bayMark"/></svg>'}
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
