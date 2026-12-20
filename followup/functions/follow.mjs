import { getStore } from '@netlify/blobs';
import { api } from '../lib/jobs.mjs';
export default req => api(req, getStore({ name:'bay-follow-v1', consistency:'strong' }));
export const config={rateLimit:{action:'rate_limit',windowSize:60,windowLimit:40,aggregateBy:['ip']}};
