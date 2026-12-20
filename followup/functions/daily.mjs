import { getStore } from '@netlify/blobs';
import { daily } from '../lib/jobs.mjs';
export default async () => {
  await daily(getStore({name:'bay-follow-v1',consistency:'strong'}));
};
export const config={schedule:'0 1 * * *'};
