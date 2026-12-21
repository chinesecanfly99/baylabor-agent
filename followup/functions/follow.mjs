import { getStore } from '@netlify/blobs';
import { api } from '../lib/jobs.mjs';
export default (req,context) => {
  if(context?.deploy?.published!==true||new URL(req.url).origin!=='https://baylabor-agent.netlify.app'){
    return new Response(null,{status:403,headers:{'Cache-Control':'no-store'}});
  }
  return api(req,getStore({name:'bay-follow-v1',consistency:'strong'}));
};
export const config={rateLimit:{action:'rate_limit',windowSize:60,windowLimit:40,aggregateBy:['ip']}};
