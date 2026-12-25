import { test } from 'node:test'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { mkdtempSync, writeFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { createHash } from 'node:crypto'
import { youtube } from '../scripts/api.ts'
import { authorize, session } from '../scripts/auth.ts'
import { publication } from '../scripts/youtube.ts'

const channelId = 'UC' + 'a'.repeat(22)
const id = 'example1234'
const api = youtube(async () => 'fake', channelId)
const future = '2099-05-01T19:00:00+09:00'
const item = {
  id, snippet: { channelId, title: 'sample' },
  status: { privacyStatus: 'private', license: 'youtube', embeddable: true, publicStatsViewable: false },
  processingDetails: { processingStatus: 'succeeded' },
}
const cli = join(import.meta.dirname, '../scripts/youtube.ts')
function temp(t: import('node:test').TestContext) {
  const dir = mkdtempSync(join(tmpdir(), 'youtube-test-'))
  t.after(() => rmSync(dir, { recursive: true, force: true }))
  return dir
}

test('project-local preview works without OAuth and never defaults to public', t => {
  const cwd = temp(t)
  const run = (...args: string[]) => JSON.parse(execFileSync(process.execPath,
    [cli, 'upload', '--video', 'sample.mp4', '--title', 'テスト', ...args],
    { cwd, encoding: 'utf8', stdio: 'pipe' }))
  writeFileSync(join(cwd, 'sample.mp4'), 'mock')
  assert.throws(() => run(), /youtube-upload.json/)
  writeFileSync(join(cwd, 'youtube-upload.json'), JSON.stringify({ channelId, madeForKids: true }))
  writeFileSync(join(cwd, 'desc.md'), '解説')
  const data = run('--tags', 'a,b', '--description-file', 'desc.md', '--synthetic-media', 'no')
  assert.equal(data.preview, true)
  assert.equal(data.channelId, channelId)
  assert.deepEqual(data.metadata, {
    snippet: { title: 'テスト', description: '解説', tags: ['a', 'b'] },
    status: { privacyStatus: 'private', selfDeclaredMadeForKids: true, containsSyntheticMedia: false },
  })
  assert.deepEqual(run('--made-for-kids', 'no').metadata.status, { privacyStatus: 'private', selfDeclaredMadeForKids: false })
  assert.throws(() => run('--privacy', 'public'))
  assert.throws(() => run('--tags', 'a'.repeat(501)))
  assert.throws(() => run('--thumbnail', 'sample.mp4'))
  assert.throws(() => run('--title', 'duplicate'))
})

test('reject past, invalid calendar dates, missing zone and conflicting privacy', () => {
  for (const date of ['2000-01-01T10:00:00Z', '2099-02-29T10:00:00Z', '2099-01-01T10:00:00']) {
    assert.throws(() => publication({ 'publish-at': date }))
  }
  assert.throws(() => publication({ 'publish-at': future, privacy: 'public' }))
  assert.deepEqual(publication({ 'publish-at': future }), { privacyStatus: 'private', publishAt: future })
  assert.deepEqual(publication({ privacy: 'unlisted' }), { privacyStatus: 'unlisted' })
})

test('do not accept a different account or a video owned by another channel', async t => {
  const mock = t.mock.method(globalThis, 'fetch', async () =>
    Response.json({ items: [{ id, snippet: { channelId: 'another' } }] }))
  await assert.rejects(api.channel(), /一致/)
  await assert.rejects(api.publish(id, { privacyStatus: 'public' }), /チャンネル/)
  assert.equal(mock.mock.callCount(), 2)
})

test('schedule with UTC-equivalent response, preserving writable status fields', async t => {
  const change = publication({ 'publish-at': future })
  t.mock.method(globalThis, 'fetch', async (url: string, init: RequestInit) => {
    if (!init.method) return Response.json({ items: [item] })
    assert.ok(url.endsWith('/videos?part=status'))
    assert.equal(init.method, 'PUT')
    assert.deepEqual(JSON.parse(String(init.body)), { id, status: { ...item.status, ...change } })
    return Response.json({ id, status: { ...change, publishAt: new Date(future).toISOString() } })
  })
  assert.equal((await api.publish(id, change)).publishAt, new Date(future).toISOString())
})

test('do not replace a reservation or publish an unprocessed video', async t => {
  for (const current of [
    { ...item, status: { ...item.status, publishAt: future } },
    { ...item, processingDetails: { processingStatus: 'processing' } },
  ]) {
    const mock = t.mock.method(globalThis, 'fetch', async () => Response.json({ items: [current] }))
    await assert.rejects(api.publish(id, { privacyStatus: 'public' }))
    assert.equal(mock.mock.callCount(), 1)
    mock.mock.restore()
  }
})

test('thumbnail is a binary upload gated on processing success', async t => {
  const image = { type: 'image/jpeg', data: Buffer.from([255, 216, 255, 217]) }
  let status = 'failed'
  let sent = 0
  t.mock.method(globalThis, 'fetch', async (url: string, init: RequestInit) => {
    if (!init.method) return Response.json({ items: [{ ...item, processingDetails: { processingStatus: status } }] })
    assert.ok(url.endsWith('thumbnails/set?uploadType=media&videoId=' + id))
    assert.equal(init.body, image.data)
    sent++
    return Response.json({})
  })
  await assert.rejects(api.thumbnail(id, image))
  assert.equal(sent, 0)
  status = 'succeeded'
  await api.thumbnail(id, image)
  assert.equal(sent, 1)
})

test('probe interrupted PUT and resume without creating another video', async t => {
  const path = join(temp(t), 'test.mp4')
  writeFileSync(path, '0123456789')
  const location = 'https://www.googleapis.com/upload/example'
  const calls: string[] = []
  t.mock.method(globalThis, 'fetch', async (url: string, init: RequestInit) => {
    if (init.method === 'POST') {
      calls.push('insert')
      return new Response(null, { headers: { location } })
    }
    assert.equal(url, location)
    calls.push(new Headers(init.headers).get('content-range')!)
    if (calls.length === 2) return new Response(null, { status: 503 })
    if (calls.length === 3) return new Response(null, { status: 308, headers: { range: 'bytes=0-4' } })
    assert.equal(String(init.body), '56789')
    return Response.json(item)
  })
  const response = await api.upload({ path, type: 'video/mp4', size: 10 }, { status: item.status })
  assert.equal(response.id, id)
  assert.deepEqual(calls, ['insert', 'bytes 0-9/10', 'bytes */10', 'bytes 5-9/10'])
})

test('do not forward credentials to an unexpected resumable upload host', async t => {
  const path = join(temp(t), 'test.mp4')
  writeFileSync(path, 'data')
  const mock = t.mock.method(globalThis, 'fetch', async () =>
    new Response(null, { headers: { location: 'https://example.org/fake' } }))
  await assert.rejects(api.upload({ path, type: 'video/mp4', size: 4 }, {}), /アップロード先/)
  assert.equal(mock.mock.callCount(), 1)
})

test('OAuth loopback checks state and PKCE, refreshes without a browser', async t => {
  const dir = temp(t)
  const path = join(dir, 'client.json')
  writeFileSync(path, JSON.stringify({ installed: { client_id: 'client', client_secret: 'dummy' } }))
  const localFetch = globalThis.fetch
  let params: URLSearchParams
  t.mock.method(globalThis, 'fetch', async (url: string, init: RequestInit) => {
    assert.equal(url, 'https://oauth2.googleapis.com/token')
    const body = init.body as URLSearchParams
    if (body.get('grant_type') === 'refresh_token') {
      assert.equal(body.get('refresh_token'), 'mock-refresh')
      return Response.json({ access_token: 'renewed', expires_in: 3600 })
    }
    const hash = createHash('sha256').update(body.get('code_verifier')!).digest('base64url')
    assert.equal(params.get('code_challenge'), hash)
    assert.equal(body.get('code'), 'mock-code')
    return Response.json({ access_token: 'first', refresh_token: 'mock-refresh', scope: params.get('scope'), expires_in: 3600 })
  })
  const auth = await authorize(path, channelId, false, (url, fail) => {
    params = new URL(url).searchParams
    const callback = params.get('redirect_uri') + '/?code=mock-code&state='
    async function simulateBrowser() {
      assert.ok(callback.startsWith('http://127.0.0.1:'))
      assert.ok(!url.includes('dummy') && !url.includes('force-ssl'))
      assert.equal((await localFetch(callback + 'wrong')).status, 400)
      await localFetch(callback + params.get('state'))
    }
    simulateBrowser().catch(fail)
  })
  assert.equal(await auth.access(), 'first')
  assert.equal(await session(auth.credentials)(), 'renewed')
  assert.ok(!JSON.stringify(auth.credentials).includes('first'))
})
