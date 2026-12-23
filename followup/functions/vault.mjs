import { getStore } from '@netlify/blobs';
import { vault, host } from '../lib/vault.mjs';

export default (request, context) => {
  if (context?.deploy?.published !== true || new URL(request.url).origin !== host)
    return new Response(null,{status:403,headers:{'Cache-Control':'private, no-store'}});
  return vault(request, getStore({name:'bay-vault-v1',consistency:'strong'}));
};
export const config={rateLimit:{action:'rate_limit',windowSize:60,windowLimit:20,aggregateBy:['ip']}};
