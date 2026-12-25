import { readFile, stat } from 'node:fs/promises'
import { extname } from 'node:path'
import { parseArgs } from 'node:util'
import { authorize, check, keychain, saved, session, UserError } from './auth.ts'
import { youtube } from './api.ts'

const help = `node <skill>/scripts/youtube.ts COMMAND [OPTIONS]
  auth [--client-file PATH] [--allow-publish]
  channel | logout
  upload --video PATH --title TEXT [--description-file PATH] [--tags A,B]
         [--made-for-kids yes|no] [--synthetic-media yes|no] [--thumbnail PATH]
  status --id VIDEO_ID
  thumbnail --id VIDEO_ID --thumbnail PATH
  publish --id VIDEO_ID (--privacy public|unlisted | --publish-at ISO8601)
Run from the project root with youtube-upload.json.
upload, thumbnail and publish only preview locally unless --execute is supplied.`

const commands: Record<string, string[]> = {
  auth: ['client-file', 'allow-publish'], channel: [], logout: [], status: ['id'],
  upload: ['video', 'title', 'description-file', 'tags', 'made-for-kids', 'synthetic-media', 'thumbnail', 'execute'],
  thumbnail: ['id', 'thumbnail', 'execute'], publish: ['id', 'privacy', 'publish-at', 'execute'],
}
type Options = Record<string, string | boolean | undefined>

function parse(command: string, args: string[]) {
  check(Object.hasOwn(commands, command), help)
  const options = Object.fromEntries(commands[command].map(key => [key, {
    type: ['allow-publish', 'execute'].includes(key) ? 'boolean' as const : 'string' as const,
  }]))
  try {
    const { values, tokens } = parseArgs({ args, options, tokens: true })
    check(tokens.length === Object.keys(values).length, '重複したオプションがあります。')
    return values as Options
  } catch {
    throw new UserError('オプションが不正です。\n' + help)
  }
}

async function project() {
  let config
  try {
    config = JSON.parse(await readFile('youtube-upload.json', 'utf8'))
  } catch {
    throw new UserError('プロジェクト直下の youtube-upload.json を確認してください。')
  }
  check(typeof config?.channelId === 'string' && /^UC[\w-]{22}$/.test(config.channelId) &&
    Object.keys(config).every(k => ['channelId', 'madeForKids', 'syntheticMedia'].includes(k)),
    'youtube-upload.json のキーとチャンネル ID を確認してください。')
  for (const value of [config.madeForKids, config.syntheticMedia]) {
    check(value === undefined || typeof value === 'boolean', '申告の既定値は true または false で指定してください。')
  }
  return config as { channelId: string, madeForKids?: boolean, syntheticMedia?: boolean }
}

function flag(value: Options[string], fallback?: boolean) {
  if (value === undefined) return fallback
  check(value === 'yes' || value === 'no', '申告は yes または no で指定してください。')
  return value === 'yes'
}

async function file(path: Options[string], max: number) {
  check(typeof path === 'string' && path, 'ファイルを指定してください。')
  const info = await stat(path).catch(() => null)
  check(info && info.isFile() && info.size > 0 && info.size <= max, 'ファイルの種類、サイズ、パスを確認してください。')
  return { path, size: info.size }
}

async function prepareUpload(args: Options, config: Awaited<ReturnType<typeof project>>) {
  const video = await file(args.video, 256 * 1024 ** 3)
  const types: Record<string, string> = {
    '.mp4': 'video/mp4', '.mov': 'video/quicktime', '.webm': 'video/webm',
    '.m4v': 'video/mp4', '.avi': 'video/x-msvideo', '.mkv': 'video/x-matroska', '.mpeg': 'video/mpeg',
  }
  const type = types[extname(video.path).toLowerCase()]
  check(type, '動画の拡張子を確認してください。')
  const title = String(args.title ?? '').trim()
  const description = args['description-file'] === undefined ? '' :
    await readFile((await file(args['description-file'], 20_000)).path, 'utf8')
  check(title && [...title].length <= 100 && !/[<>]/.test(title), 'タイトルは山括弧を除く1〜100文字です。')
  check([...description].length <= 5000 && !/[<>]/.test(description), '概要欄は山括弧を除く5000文字以内です。')
  const tags = args.tags === undefined ? undefined : String(args.tags).split(',').map(t => t.trim())
  if (tags) {
    const counted = tags.map(t => t.includes(' ') ? '"' + t + '"' : t).join(',')
    check(tags.every(Boolean) && [...counted].length <= 500, 'タグは空欄を除き合計500文字以内です。')
  }
  const status = {
    privacyStatus: 'private',
    selfDeclaredMadeForKids: flag(args['made-for-kids'], config.madeForKids),
    containsSyntheticMedia: flag(args['synthetic-media'], config.syntheticMedia),
  }
  return { video: { ...video, type }, metadata: { snippet: { title, description, tags }, status } }
}

async function prepareImage(path: Options[string]) {
  const image = await file(path, 50 * 1024 ** 2)
  const data = await readFile(image.path)
  const png = data.subarray(0, 8).equals(Buffer.from('89504e470d0a1a0a', 'hex'))
  check(png || (data.length >= 4 && data.readUIntBE(0, 3) === 0xffd8ff), 'サムネイルは PNG または JPEG を指定してください。')
  return { type: png ? 'image/png' : 'image/jpeg', data }
}

export function publication(args: Options) {
  const date = args['publish-at']
  if (date === undefined) {
    check(args.privacy === 'public' || args.privacy === 'unlisted', '公開範囲を指定してください。')
    return { privacyStatus: args.privacy }
  }
  check(args.privacy === undefined && typeof date === 'string' &&
    /^\d{4}-\d\d-\d\dT([01]\d|2[0-3]):[0-5]\d:[0-5]\d(Z|[+-]([01]\d|2[0-3]):[0-5]\d)$/.test(date) &&
    Date.parse(date) > Date.now() + 60_000 &&
    new Date(date.slice(0, 10)).toISOString().startsWith(date.slice(0, 10)),
    '予約は --publish-at のみで、タイムゾーンを含む1分以上先の実在日時を指定してください。')
  return { privacyStatus: 'private', publishAt: date }
}

function print(value: object) {
  console.log(JSON.stringify(value, null, 2))
}

export async function main([command, ...rest]: string[]) {
  if (!command || command === '--help') return console.log(help)
  const args = parse(command, rest)
  const config = await project()
  const { channelId } = config
  if (command === 'auth') {
    const store = await keychain(channelId)
    const { credentials, access } = await authorize(args['client-file'] as string | undefined, channelId, !!args['allow-publish'])
    const channel = await youtube(access, channelId).channel()
    store.setPassword(JSON.stringify(credentials))
    return print({ ...channel, publish: credentials.publish })
  }
  if (command === 'logout') {
    const removed = (await keychain(channelId)).deleteCredential()
    return print({ channelId, removed })
  }

  const id = String(args.id ?? '')
  if (commands[command].includes('id')) check(/^[\w-]{11}$/.test(id), '11文字の動画 ID を指定してください。')
  const upload = command === 'upload' ? await prepareUpload(args, config) : undefined
  const change = command === 'publish' ? publication(args) : undefined
  const image = command === 'thumbnail' || args.thumbnail !== undefined ? await prepareImage(args.thumbnail) : undefined
  if (!args.execute && (upload || change || image)) {
    return print({ preview: true, channelId, command, id: args.id, ...upload, change, thumbnail: args.thumbnail })
  }

  const credentials = await saved(channelId)
  check(credentials.channelId === channelId, '認証設定のチャンネル ID が一致しません。')
  if (change) check(credentials.publish, '公開・予約には auth --allow-publish が必要です。')
  const api = youtube(session(credentials), channelId)
  const channel = await api.channel()
  if (command === 'channel') return print({ ...channel, publish: credentials.publish })
  if (command === 'status') {
    const item = await api.video(id)
    return print({ ...channel, id, title: item.snippet.title, status: item.status, processing: item.processingDetails?.processingStatus })
  }
  if (change) return print({ ...channel, id, status: await api.publish(id, change) })
  let target = id
  if (upload) {
    const created = await api.upload(upload.video, upload.metadata)
    target = created.id
    print({ ...channel, id: target, url: 'https://youtu.be/' + target, status: created.status })
    check(created.status?.privacyStatus === 'private', '非公開状態を確認できません。YouTube Studio を確認してください。')
  }
  if (image) {
    await api.thumbnail(target, image)
    print({ id: target, thumbnail: 'set' })
  }
}

if (import.meta.main) {
  main(process.argv.slice(2)).catch(error => {
    // Raw exceptions may contain a session URL, OAuth form, or credentials.
    console.error(error instanceof UserError ? error.message :
      '処理に失敗しました。ファイル・ネットワーク・キーチェーンを確認してください。')
    if (process.argv.includes('--execute')) console.error('再実行前に投稿状況を確認してください。動画 ID があれば再投稿は不要です。')
    process.exitCode = 1
  })
}
