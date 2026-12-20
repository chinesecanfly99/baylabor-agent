import { test } from 'node:test';
import assert from 'node:assert/strict';
import { BlobsServer } from '@netlify/blobs/server';
import { getStore } from '@netlify/blobs';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { api, daily } from '../lib/jobs.mjs';

test('SDK storage survives a local Blobs server restart and conditional updates',async()=>{
 const directory=await mkdtemp(join(tmpdir(),'bay-local-test-'));
 let server;
 const start=async()=>{
  server=new BlobsServer({directory,logger:()=>{}});
  const {port}=await server.start();
  return getStore({name:'bay-follow-v1',consistency:'strong',siteID:'local',apiURL:'http://127.0.0.1:'+port,token:'local-test'});
 };
 const token='9'.repeat(64),now=Date.parse('2026-10-01T01:01:00Z');
 const offline=async()=>{throw Error('offline')};
 const req=data=>new Request('https://baylabor-agent.netlify.app/.netlify/functions/follow',{method:'POST',headers:{origin:'https://baylabor-agent.netlify.app','Content-Type':'application/json'},body:JSON.stringify({token,...data})});
 try{
  const s=await start();
  assert.equal((await (await api(req({op:'start',theme:'pay',due:'2026-10-02',area:'PRC'}),s,now,offline)).json()).state,'queued');
  await server.stop();
  const next=await start();
  assert.equal((await daily(next,now+86400000,offline)).done,1);
  const x=await (await api(req({op:'check'}),next,now+86400000,offline)).json();
  assert.equal(x.runBy,'scheduled');assert.equal(x.state,'partial');
  assert.ok(x.actions.includes('manual'));
  assert.equal((await api(req({op:'stop'}),next,now+86400000,offline)).status,200);
  assert.equal((await (await api(req({op:'check'}),next,now+86400000,offline)).json()).state,'missing');
 }finally{
  await server?.stop();
  await rm(directory,{recursive:true,force:true});
 }
});
