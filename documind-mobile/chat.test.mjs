import { test } from 'node:test';
import assert from 'node:assert/strict';
import { ask } from './chat.ts';

test('chat lifecycle with a mocked DocuMind service', async t => {
  let request;
  let response = {chat_id: 12, reply: 'Hello'};
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    request = {url, ...options};
    return Response.json(response);
  });
  const first = await ask(undefined, 'Hi', 'learning');
  assert.match(request.url, /\/chats\/0\/send$/);
  assert.equal(request.credentials, 'include');
  assert.equal(request.body.get('response_mode'), 'learning');
  response = {chat_id:12, reply:'Summary', documents:['notes.pdf']};
  const second = await ask(first, 'Summarize', 'auto', {name:'notes.pdf',uri:'file:///notes.pdf'});
  assert.equal(request.body.has('file'),true);
  assert.match(request.url, /\/chats\/12\/send$/);
  assert.equal(second.turns.length,2);
  await ask(second, 'Explain', 'auto');
  assert.equal(request.body.get('mode'),'rag');
  response = {chat_id:13,reply:'Image',image:{url:'/images/4'}};
  const fresh = await ask(second, 'Paint', 'image');
  assert.equal(request.body.get('mode'),'image');
  assert.equal(fresh.turns.length,1);
  assert.match(fresh.turns[0].image,/\/images\/4$/);
  response = {};
  await assert.rejects(ask(undefined,'Hi','auto'),/Unexpected/);
});
