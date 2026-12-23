import { test } from 'node:test';
import assert from 'node:assert/strict';
import {createHash,randomBytes} from 'node:crypto';
import {host,vault} from '../lib/vault.mjs';
const token=()=>randomBytes(32).toString('hex');
const code=token(),erase=token(),eraseHash=createHash('sha256').update(erase).digest('hex');
const b64=n=>randomBytes(n).toString('base64');
const box={salt:b64(16),iv:b64(12),data:b64(152)};
const create={op:'put',code,eraseHash,box};
const read={op:'read',code};
const call=(data,store,origin=host)=>vault(new Request(host+'/.netlify/functions/vault',{method:'POST',headers:{'Content-Type':'application/json',origin},body:JSON.stringify(data)}),store);
test('encrypted snapshot is immutable and retrieval alone cannot delete it',async()=>{
 const blobs=new Map();
 const store={
  setJSON:async(k,v,opts)=>{assert.equal(opts.onlyIfNew,true);if(blobs.has(k))return {modified:false};
  blobs.set(k,v);return {modified:true}},
  get:async k=>blobs.get(k),delete:async k=>blobs.delete(k)
 };
 assert.equal((await call(create,store)).status,201);
 assert.ok(!JSON.stringify([...blobs]).includes(code));
 assert.ok(!JSON.stringify([...blobs]).includes(erase));
 assert.equal((await call(create,store)).status,409);
 const r=await call(read,store);
 assert.match(r.headers.get('cache-control'),/no-store/);
 assert.deepEqual(await r.json(),{box});
 assert.equal((await call({...read,code:token()},store)).status,404);
 assert.equal((await call({op:'remove',code,erase:token()},store)).status,404);
 assert.equal((await call(read,store)).status,200);
 assert.equal((await call({op:'remove',code,erase},store)).status,200);
 assert.equal((await call(read,store)).status,404);
});
test('reject unexpected plaintext, invalid objects and sources without store access',async()=>{
 for(const data of [{...create,pass:'demo'},{...create,box:{...box,original:'no'}},{...create,box:{...box,data:'1234'}},{op:'list',code},null,{...read,code:123}]){
  assert.equal((await call(data,null)).status,400);
 }
 assert.equal((await call(read,null,'https://example.org')).status,403);
 assert.equal((await call({...create,box:{...box,data:b64(250000)}},null)).status,413);
 assert.equal((await call(read,null)).status,503);
});
