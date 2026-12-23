import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createHash, randomBytes } from 'node:crypto';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { getStore } from '@netlify/blobs';
import { BlobsServer } from '@netlify/blobs/server';
import { host, vault } from '../lib/vault.mjs';

const digest = value => createHash('sha256').update(value, 'ascii').digest('hex');
const token = () => randomBytes(32).toString('hex');
const bytes = count => randomBytes(count).toString('base64');
const snapshot = () => ({ salt: bytes(16), iv: bytes(12), data: bytes(152) });

test('a local Blobs vault preserves the original box across restarts and deletes it only on approval', async () => {
  const directory = await mkdtemp(join(tmpdir(), 'bay-vault-test-'));
  let server, store;
  const start = async () => {
    server = new BlobsServer({ directory, logger: () => {} });
    const { port } = await server.start();
    const apiURL = 'http://127.0.0.1:' + port;
    store = getStore({
      name: 'bay-vault-v1', consistency: 'strong', siteID: 'local', token: 'local-test', apiURL,
      fetch(input, init) {
        const url = new URL(input);
        // BlobsServer returns localhost signed URLs even for a numeric API host.
        if (url.hostname === 'localhost') url.hostname = '127.0.0.1';
        assert.equal(url.origin, apiURL);
        return globalThis.fetch(url, { ...init, redirect: 'error' });
      },
    });
  };
  const restart = async () => {
    await server.stop();
    await start();
  };
  const code = token(), erase = token(), alternate = token();
  const box = snapshot(), otherBox = snapshot();
  const eraseHash = digest(erase), key = 'file/' + digest(code);
  const upload = { op: 'put', code, eraseHash, box };
  const read = { op: 'read', code };
  const remove = { op: 'remove', code, erase };

  // Only a successful recovery can return ciphertext. The public host here is
  // request metadata for the in-process handler, never a network destination.
  const check = async (payload, status, origin = host) => {
    const request = new Request(host + '/.netlify/functions/vault', {
      method: 'POST', headers: { origin, 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const response = await vault(request, store);
    assert.equal(response.status, status);
    assert.match(response.headers.get('cache-control'), /\bno-store\b/);
    const headers = JSON.stringify([...response.headers]);
    const body = await response.text();
    const recovery = payload.op === 'read' && status === 200;
    for (const value of [code, erase, eraseHash, alternate, digest(alternate),
      ...Object.values(box), ...Object.values(otherBox)]) {
      assert.ok(!headers.includes(value), 'private value in headers');
      if (!recovery) assert.ok(!body.includes(value), 'private value in response body');
    }
    assert.deepEqual(JSON.parse(body), recovery ? { box } : {});
  };

  try {
    await start();
    await check(upload, 201);
    await check(upload, 409);
    await check({ ...upload, box: otherBox, eraseHash: digest(alternate) }, 409);
    await restart();

    const listing = await store.list();
    assert.deepEqual(listing.blobs.map(item => item.key), [key]);
    assert.deepEqual(await store.get(key, { type: 'json' }), { box, eraseHash });
    await check({ ...read, code: token() }, 404);
    await check(read, 403, 'https://unauthorized.invalid');
    await check({ ...read, box: otherBox }, 400);
    await check(read, 200);
    await check({ ...remove, erase: code }, 404);
    await check({ ...remove, erase: alternate }, 404);
    await check(read, 200);
    await check(remove, 200);
    await check(read, 404);
    await check(remove, 404);
    await restart();
    await check(read, 404);
    assert.deepEqual((await store.list()).blobs, []);
  } finally {
    try {
      await server?.stop();
    } finally {
      await rm(directory, { recursive: true, force: true });
    }
  }
});
