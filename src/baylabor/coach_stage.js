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
 'attribute vec3 point;uniform vec3 pos,size;uniform float tilt,turn,ratio;varying vec3 normal;',
 'void main(){float a=cos(tilt),b=sin(tilt),c=cos(turn),s=sin(turn);',
 'mat3 spin=mat3(c,0.,-s, 0.,1.,0., s,0.,c);mat3 rot=mat3(a,b,0.,-b,a,0.,0.,0.,1.);',
 'vec3 v=spin*(pos+rot*(size*point));normal=spin*rot*(point/size);',
 'gl_Position=vec4(v.x/ratio,v.y,-v.z*.35,1.22-v.z*.095);}'].join('\n'));
 shader(gl.FRAGMENT_SHADER,[
 'precision mediump float;varying vec3 normal;uniform vec3 paint;uniform float gloss;',
 'void main(){vec3 n=normalize(normal);vec3 light=normalize(vec3(-.48,.84,.7));',
 'float hi=pow(max(0.,dot(n,normalize(light+vec3(0.,0.,1.)))),38.);',
 'float rim=pow(1.-max(0.,n.z),3.);float bounce=max(-n.y,0.);',
 'vec3 rgb=paint*(.69+.39*dot(n,light)) + bounce*vec3(.05,.13,.13)+hi*gloss+rim*vec3(.12,.21,.21);',
 'gl_FragColor=vec4(rgb,1.);}'].join('\n'));
 gl.linkProgram(program);if(!gl.getProgramParameter(program,gl.LINK_STATUS))return null;
 gl.useProgram(program);gl.enable(gl.DEPTH_TEST);
 const u={};for(const name of ['pos','size','paint','turn','tilt','gloss','ratio'])u[name]=gl.getUniformLocation(program,name);
 const pts=[],ids=[],N=36;
 for(let i=0;i<=22;i++)for(let j=0;j<=N;j++){
  const a=i*Math.PI/22,b=j*2*Math.PI/N;
  pts.push(Math.sin(a)*Math.cos(b),Math.cos(a),Math.sin(a)*Math.sin(b));
  if(i&&j){const q=pts.length/3-1;ids.push(q,q-1,q-N-1,q-1,q-N-2,q-N-1)}
 }
 function buffer(type,values){gl.bindBuffer(type,gl.createBuffer());gl.bufferData(type,values,gl.STATIC_DRAW)}
 buffer(gl.ARRAY_BUFFER,new Float32Array(pts));buffer(gl.ELEMENT_ARRAY_BUFFER,new Uint16Array(ids));
 const loc=gl.getAttribLocation(program,'point');gl.vertexAttribPointer(loc,3,gl.FLOAT,false,0,0);gl.enableVertexAttribArray(loc);
 const pearl=[.95,1,1],mint=[.1,.82,.68],deep=[.029,.21,.24],leaf=[.04,.66,.44],glow=[.78,1.36,1.22],amber=[1,.63,.25];
 function ball(x,y,z,w,h,d,col,r=0,g=.18){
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
  gl.uniform1f(u.turn,yaw+Math.sin(t*.8)*.13+(reduced.matches?0:1.9*Math.exp(-(now-start)/180)));
  const y=.16+breathe+(speaking?.024*Math.sin(t*8):0);
  ball(0,-.54+breathe,0,.447,.44,.35,pearl);
  ball(0,-.58+breathe,.34,.136,.136,.045,leaf);
  ball(-.033,-.591+breathe,.391,.055,.018,.019,glow,-.75);
  ball(.029,-.568+breathe,.391,.077,.018,.019,glow,1);
  for(const side of [-1,1]){
   ball(side*.249,-.90+breathe,.07,.195,.127,.21,deep);
   const lift=side>0&&speaking?.13+.075*Math.sin(6*t):.02*Math.sin(2*t);
   ball(side*.53,-.476+breathe+lift,0,.147,.264,.15,mint,side*(.55+lift*4));
   ball(side*.738,y,0,.148,.216,.21,leaf);
   ball(side*.842,y,.04,.059,.131,.126,mint);
  }
  ball(0,y,0,.789,.603,.552,pearl);
  ball(0,y,.337,.692,.457,.271,deep,.0,.09);
  const blink=(!reduced.matches&&t%4.6<.14)?.02:.118;
  for(const side of [-1,1]){
   ball(side*.27,y+.026,.595,.056,blink,.031,glow);
   ball(side*.425,y-.104,.544,.081,.026,.025,[1,.55,.4]);
   ball(side*.26,y+.21,.589,.071,.014,.012,mint,side*-.17);
  }
  if(speaking)ball(0,y-.108,.614,.086,.044+.034*Math.sin(21*t),.022,glow);
  else for(let i=-5;i<=5;i++)ball(i*.019,y-.133+i*i*.0021,.613,.019,.017,.018,glow);
  ball(-.046,y+.663,0,.032,.147,.032,leaf,.38);
  ball(-.10,y+.799,0,.082,.085,.081,amber);
  ball(.13,y+.682,.02,.197,.089,.06,leaf,.56+Math.sin(t*1.8)*.04);
 }
 return {show:()=>{if(!alive){alive=true;start=performance.now();requestAnimationFrame(frame)}},hide:()=>alive=false};
}
function stopSpeaking(){
 if(utterance&&synth)synth.cancel();
 utterance=null;speaking=false;
}
function stageOpen(on){
 stopSpeaking();
 if(!on){scene?.hide();return}
 if(!scene){
  try{scene=createScene(byId('avatar'))}catch{}
  if(!scene){byId('avatar').hidden=true;byId('flatBay').innerHTML=byId('buddy').innerHTML}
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
function speakReply(){
 stopSpeaking();
 if(!synth||!byId('readAloud').checked||!byId('view-tools').classList.contains('show'))return;
 const turn=byId('coachFeed').querySelector('.item-box:last-child .hr-q');if(!turn)return;
 const line=turn.cloneNode(true);line.querySelectorAll('button,strong').forEach(el=>el.remove());
 const utter=new SpeechSynthesisUtterance(line.textContent.trim());
 const voice=synth.getVoices().find(v=>v.voiceURI===byId('voiceList').value);
 if(voice)utter.voice=voice;
 utter.lang=voice?.lang||(currentLang==='en'?'en-US':currentLang);utter.rate=.98;
 utter.onstart=()=>{if(utterance===utter)speaking=true};
 utter.onerror=utter.onend=()=>{if(utterance===utter){speaking=false;utterance=null}};
 utterance=utter;synth.speak(utter);
}
function stageLabels(){
 text('voiceLabel',tr('朗读回复','朗讀回覆','Read aloud'));
 text('replay',tr('重播','重播','Replay'));text('silence',tr('停止','停止','Stop'));
 text('micCoach',tr('语音输入','語音輸入','Dictate'));
 text('coachTitle',tr('和小湾练一次','同小灣練一次','Rehearse with Bay'));
 text('coachSub',tr('把 HR 刚说的话告诉我，或者先试着说出你的回应。','講低人事部剛才說的話，或者先試講你的回應。','Share what HR said or try your own reply.'));
 text('offerSwitch',tr('比较两份 Offer','比較兩份 Offer','Compare offers'));
 text('coachSwitch',tr('谈判演练','談判演練','Rehearse'));
 text('avatarHint',tr('拖动小湾转身','拖動小灣轉身','Drag to turn'));
 text('coachAssist',localDossiers[activeDossierId]?.optIn?tr('AI 辅助已开','AI 輔助已開','AI on'):tr('启用本案 AI 辅助','啟用本案 AI 輔助','Enable case AI'));
 populateVoices();
}
function selectStudio(offer){
 byId('coachSwitch').classList.toggle('selected',!offer);
 byId('offerSwitch').classList.toggle('selected',offer);
 byId('coachTitle').closest('section').hidden=offer;byId('offerTitle').closest('section').hidden=!offer;
 stopVoice();stageOpen(!offer);
}
function initStudio(){
 const read=byId('readAloud');
 read.disabled=!synth;read.checked=false;
 read.onchange=()=>{
  if(read.checked&&!confirm(tr('将朗读最新沟通草稿。部分系统声音可能使用网络服务，请留意周围环境和隐私。','將朗讀最新溝通草稿。部分系統聲音可能使用網上服務，請留意私隱。','Read the latest HR draft aloud? Some system voices use a network service. Check your surroundings and privacy.')))read.checked=false;
  if(read.checked)speakReply();else stopSpeaking();
 };
 if(synth)synth.addEventListener('voiceschanged',populateVoices);
 for(const k of ['replay','silence','voiceList'])byId(k).disabled=!synth;
 byId('voiceList').onchange=speakReply;
 document.addEventListener('visibilitychange',()=>{if(document.hidden){stopSpeaking();stopVoice()}});
 window.addEventListener('pagehide',stopSpeaking);
 byId('offerTitle').closest('section').hidden=true;
}
