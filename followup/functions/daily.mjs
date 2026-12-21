import { getStore } from '@netlify/blobs';
import { daily } from '../lib/jobs.mjs';
export default async (_req,context) => {
  if(context?.deploy?.published!==true)return;
  await daily(getStore({name:'bay-follow-v1',consistency:'strong'}));
};
export const config={schedule:'0 1 * * *'};
