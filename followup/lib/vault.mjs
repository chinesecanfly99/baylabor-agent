// Anonymous encrypted files. Neither the local password nor the recovery code is stored.
import { createHash } from 'node:crypto';
export const host = 'https://baylabor-agent.netlify.app';
const digest = text => createHash('sha256').update(text,'ascii').digest('hex');
const token = text => typeof text==='string' && /^[a-f0-9]{64}$/.test(text);
const reply = (status, value={}) => Response.json(value,{status,headers:{
  'Cache-Control':'private, no-store', 'X-Content-Type-Options':'nosniff', 'Referrer-Policy':'no-referrer'
}});
const exact=(o,fields)=> o && typeof o==='object' && !Array.isArray(o) &&
  Object.keys(o).sort().join('|')===fields.slice().sort().join('|') && fields.every(k=>Object.hasOwn(o,k));
const encoded=(value,min,max=min)=> {
  if(typeof value!=='string' || value.length>Math.ceil(max/3)*4 || value.length%4) return false;
  const b=Buffer.from(value,'base64');
  return b.length>=min && b.length<=max && b.toString('base64')===value;
};
const validBox=box=>exact(box,['salt','iv','data']) &&
 encoded(box.salt,16) && encoded(box.iv,12) && encoded(box.data,64,200000);

export async function vault(req,store){
  const u=new URL(req.url);
  if(req.method!=='POST'||u.origin!==host||u.search||req.headers.get('origin')!==host||
     !/^application\/json(?:;|$)/i.test(req.headers.get('content-type')||'')||
     (req.headers.has('sec-fetch-site') && req.headers.get('sec-fetch-site')!=='same-origin'))return reply(403);
  const limit=270000;
  if(Number(req.headers.get('content-length'))>limit)return reply(413);
  let body;
  try{
    let n=0;
    const chunks=[];
    for await (const piece of req.body){
      n+=piece.byteLength;
      if(n>limit)return reply(413);
      chunks.push(piece);
    }
    body=JSON.parse(Buffer.concat(chunks).toString('utf8'));
  }catch{return reply(400)}
  if(!token(body?.code))return reply(400);
  const key='file/'+digest(body.code);
  try{
    if(body.op==='put' && exact(body,['op','code','box','eraseHash']) && validBox(body.box) && token(body.eraseHash)){
      const result=await store.setJSON(key,{box:body.box,eraseHash:body.eraseHash},{onlyIfNew:true});
      return reply(result.modified?201:409);
    }
    if(body.op==='read' && exact(body,['op','code'])){
      const record=await store.get(key,{type:'json'});
      return record&&validBox(record.box)?reply(200,{box:record.box}):reply(404);
    }
    if(body.op==='remove' && exact(body,['op','code','erase']) && token(body.erase)){
      const record=await store.get(key,{type:'json'});
      if(!record || record.eraseHash!==digest(body.erase))return reply(404);
      await store.delete(key);
      return reply(200);
    }
    return reply(400);
  }catch{return reply(503)}
}
