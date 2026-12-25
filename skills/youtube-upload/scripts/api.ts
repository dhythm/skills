import { open } from 'node:fs/promises'
import { setTimeout as sleep } from 'node:timers/promises'
import { check, UserError } from './auth.ts'

const host = 'https://youtube.googleapis.com'
const api = host + '/youtube/v3/'
const media = host + '/upload/youtube/v3/'
const chunkSize = 8 * 1024 * 1024
type Status = {
  privacyStatus: string, publishAt?: string, uploadStatus?: string,
  license?: string, embeddable?: boolean, publicStatsViewable?: boolean,
}
type Video = {
  id: string, status: Status, snippet: { channelId: string, title: string },
  processingDetails?: { processingStatus: string }
}
export type FileInfo = { path: string, size: number, type: string }

async function result<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const data = await response.json().catch(() => null) as {error?: {errors?: {reason?: string}[]}}
    const reason = data?.error?.errors?.[0]?.reason
    const label = reason && /^[a-zA-Z0-9_]{1,64}$/.test(reason) ? ' ' + reason : ''
    throw new UserError('YouTube API HTTP ' + response.status + label)
  }
  return await response.json() as T
}

export function youtube(access: () => Promise<string>, channelId: string) {
  async function request(url: string, init: RequestInit = {}) {
    const headers = new Headers(init.headers)
    headers.set('Authorization', 'Bearer ' + await access())
    return fetch(url, { ...init, headers, redirect: 'manual', signal: AbortSignal.timeout(180_000) })
  }

  async function channel() {
    const response = await request(api + 'channels?part=snippet&mine=true')
    const { items } = await result<{items: {id: string, snippet: { title: string }}[]}>(response)
    check(items?.length === 1 && items[0].id === channelId,
      '認証したチャンネルがプロジェクトの設定と一致しません。投稿を中止しました。')
    return { channelId, name: items[0].snippet.title }
  }

  async function video(id: string) {
    const response = await request(api + 'videos?part=snippet,status,processingDetails&id=' + id)
    const { items } = await result<{items: Video[]}>(response)
    const item = items?.[0]
    check(item?.id === id && item.snippet.channelId === channelId, '指定チャンネルに対象の動画がありません。')
    return item
  }

  async function upload(file: FileInfo, metadata: object) {
    const handle = await open(file.path, 'r')
    try {
      const start = await request(media + 'videos?uploadType=resumable&part=snippet,status', {
        method: 'POST', headers: {
          'Content-Type': 'application/json', 'X-Upload-Content-Length': String(file.size),
          'X-Upload-Content-Type': file.type,
        }, body: JSON.stringify(metadata),
      })
      if (!start.ok) await result(start)
      const url = start.headers.get('location')
      check(url && [host, 'https://www.googleapis.com'].includes(new URL(url).origin),
        'アップロード先を確認できません。')
      let offset = 0
      let failures = 0
      let probe = false
      while (offset < file.size) {
        const end = Math.min(file.size, offset + chunkSize)
        const body = Buffer.alloc(probe ? 0 : end - offset)
        if (!probe) {
          const { bytesRead } = await handle.read(body, 0, body.length, offset)
          check(bytesRead === body.length, '動画が変更されたか、読み取れません。')
        }
        const range = probe ? '*' : offset + '-' + (end - 1)
        const response = await request(url, {
          method: 'PUT', headers: { 'Content-Type': file.type, 'Content-Range': 'bytes ' + range + '/' + file.size },
          body,
        }).catch(error => {
          if (error instanceof UserError) throw error
          return null
        })
        // Query the same session after an ambiguous PUT. Never repeat videos.insert.
        if (!response || [500, 502, 503, 504].includes(response.status)) {
          check(++failures <= 3, '転送結果が不明です。再投稿前に YouTube Studio を確認してください。')
          await sleep(1000 * 2 ** (failures - 1))
          probe = true
          continue
        }
        if (response.status !== 308) {
          const created = await result<Video>(response)
          check(/^[\w-]{11}$/.test(created.id), '動画 ID が不明です。YouTube Studio を確認してください。')
          return created
        }
        const received = response.headers.get('range')
        const next = received ? Number(/^bytes=0-(\d+)$/.exec(received)?.[1]) + 1 : 0
        check(next >= offset && next <= end && next < file.size, '受信範囲を確認できません。')
        if (next > offset) failures = 0
        else if (!probe) check(++failures <= 3, '転送が進みません。YouTube Studio を確認してください。')
        offset = next
        probe = false
      }
      throw new UserError('転送結果が不明です。YouTube Studio を確認してください。')
    } finally {
      await handle.close()
    }
  }

  async function thumbnail(id: string, image: { type: string, data: Buffer<ArrayBuffer> }) {
    for (let attempt = 0; attempt < 21; attempt++) {
      if (attempt) await sleep(15_000)
      const item = await video(id)
      const status = item.processingDetails?.processingStatus
      check(!['failed', 'terminated'].includes(status ?? '') &&
        !['failed', 'rejected', 'deleted'].includes(item.status.uploadStatus ?? ''), '動画処理が失敗しました。')
      if (status !== 'succeeded') continue
      const response = await request(media + 'thumbnails/set?uploadType=media&videoId=' + id, {
        method: 'POST', headers: { 'Content-Type': image.type }, body: image.data,
      })
      await result(response)
      return
    }
    throw new UserError('動画は処理中です。後ほど同じ ID で thumbnail だけを実行してください。')
  }

  async function publish(id: string, change: Status) {
    const current = await video(id)
    check(current.status.privacyStatus === 'private' && !current.status.publishAt,
      '未予約の非公開動画だけを公開・予約できます。現在の設定を確認してください。')
    check(current.processingDetails?.processingStatus === 'succeeded', '処理が完了してから公開・予約してください。')
    // Updating status resets these writable properties if omitted.
    const { license, embeddable, publicStatsViewable } = current.status
    check(license && typeof embeddable === 'boolean' && typeof publicStatsViewable === 'boolean',
      '既存の動画設定を確認できません。YouTube Studio で設定してください。')
    const status = { license, embeddable, publicStatsViewable, ...change }
    if (status.publishAt) check(Date.parse(status.publishAt) > Date.now() + 60_000, '予約時刻まで1分以上必要です。')
    const response = await request(api + 'videos?part=status', {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id, status }),
    })
    const updated = await result<Video>(response)
    check(updated.id === id && updated.status.privacyStatus === change.privacyStatus &&
      (!change.publishAt || Date.parse(updated.status.publishAt ?? '') === Date.parse(change.publishAt)),
      'API の応答が指定と異なります。再実行前に YouTube Studio を確認してください。')
    return updated.status
  }

  return { channel, video, upload, thumbnail, publish }
}
