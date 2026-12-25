import { execFile } from 'node:child_process'
import { createHash, randomBytes } from 'node:crypto'
import { readFile } from 'node:fs/promises'
import { createServer } from 'node:http'
import { once } from 'node:events'
import type { AddressInfo } from 'node:net'

export class UserError extends Error {}
export function check(value: unknown, message: string): asserts value {
  if (!value) throw new UserError(message)
}

type Client = { client_id: string, client_secret: string }
type Credentials = Client & { refresh_token: string, channelId: string, publish: boolean }
type Token = { access_token: string, expires_in: number, refresh_token?: string, scope?: string }

export async function keychain(channelId: string) {
  try {
    const { Entry } = await import('@napi-rs/keyring')
    return new Entry('com.dhythm.youtube-upload', channelId)
  } catch {
    throw new UserError('OS の資格情報ストアを利用できません。npm ci とキーチェーンの状態を確認してください。')
  }
}

export async function saved(channelId: string) {
  try {
    const data = (await keychain(channelId)).getPassword()
    if (data) return JSON.parse(data) as Credentials
  } catch (error) {
    if (error instanceof UserError) throw error
  }
  throw new UserError('保存済みの認証を取得できません。キーチェーンを確認し、必要に応じて auth を実行してください。')
}

async function exchange(params: Record<string, string>): Promise<Token> {
  const response = await fetch('https://oauth2.googleapis.com/token', {
    method: 'POST', redirect: 'error', body: new URLSearchParams(params),
    signal: AbortSignal.timeout(30_000),
  })
  check(response.ok, 'OAuth 認証に失敗しました。クライアント設定と有効期限を確認して auth を再実行してください。')
  const result = await response.json() as Token
  check(result.access_token && result.expires_in > 0, 'アクセストークンを取得できません。')
  return result
}

export function session(credentials: Credentials, initial?: Token) {
  let token = initial
  let expires = Date.now() + (token?.expires_in ?? 0) * 1000
  return async () => {
    if (!token || Date.now() + 60_000 >= expires) {
      const { client_id, client_secret, refresh_token } = credentials
      token = await exchange({ client_id, client_secret, refresh_token, grant_type: 'refresh_token' })
      expires = Date.now() + token.expires_in * 1000
    }
    return token.access_token
  }
}

function openBrowser(url: string, fail: (err: Error) => void) {
  const program = process.platform === 'darwin' ? 'open' : process.platform === 'win32' ? 'rundll32.exe' : 'xdg-open'
  const args = process.platform === 'win32' ? ['url.dll,FileProtocolHandler', url] : [url]
  execFile(program, args, error => {
    if (error) fail(new UserError('既定のブラウザを開けません。デスクトップで auth を実行してください。'))
  })
}

export async function authorize(file: string | undefined, channelId: string, publish: boolean,
                                launch = openBrowser) {
  check(/^UC[\w-]{22}$/.test(channelId), 'YouTube のチャンネル ID（UC で始まる24文字）を指定してください。')
  let client: Client
  if (file) {
    try {
      client = JSON.parse(await readFile(file, 'utf8')).installed
    } catch {
      throw new UserError('OAuth クライアントの JSON ファイルを読み込めません。')
    }
  } else {
    client = await saved(channelId)
  }
  check(client?.client_id && client.client_secret, 'デスクトップ アプリ用の OAuth クライアントが必要です。')
  const { client_id, client_secret } = client
  const scopes = (publish ? ['youtube.force-ssl'] : ['youtube.upload', 'youtube.readonly'])
    .map(scope => 'https://www.googleapis.com/auth/' + scope)
  const state = randomBytes(32).toString('base64url')
  const verifier = randomBytes(48).toString('base64url')
  const server = createServer()
  server.listen(0, '127.0.0.1')
  await once(server, 'listening')
  const redirect_uri = 'http://127.0.0.1:' + (server.address() as AddressInfo).port
  const params = new URLSearchParams({
    client_id, redirect_uri, state, response_type: 'code', prompt: 'consent',
    access_type: 'offline', scope: scopes.join(' '), code_challenge_method: 'S256',
    code_challenge: createHash('sha256').update(verifier).digest('base64url'),
  })
  let timer: NodeJS.Timeout | undefined
  let code: string
  try {
    code = await new Promise<string>((resolve, reject) => {
      timer = setTimeout(() => reject(new UserError('認証がタイムアウトしました。')), 300_000)
      server.on('request', (req, res) => {
        const url = new URL(redirect_uri + (req.url ?? '/'))
        if (req.method !== 'GET' || req.headers.host !== new URL(redirect_uri).host ||
            url.pathname !== '/' || url.searchParams.get('state') !== state) {
          res.writeHead(400).end()
          return
        }
        res.writeHead(200, { 'Content-Type': 'text/plain', 'Cache-Control': 'no-store' })
          .end('Return to the terminal to check the result. You can close this tab.')
        const value = url.searchParams.get('code')
        if (value) resolve(value)
        else reject(new UserError('認証がキャンセルされました。'))
      })
      launch('https://accounts.google.com/o/oauth2/v2/auth?' + params, reject)
    })
  } finally {
    clearTimeout(timer)
    server.close()
  }
  const token = await exchange({
    client_id, client_secret, code, redirect_uri, code_verifier: verifier, grant_type: 'authorization_code',
  })
  check(token.refresh_token && scopes.every(scope => token.scope?.split(' ').includes(scope)),
    '必要な OAuth 権限または更新トークンが得られませんでした。')
  const credentials = { client_id, client_secret, refresh_token: token.refresh_token, channelId, publish }
  return { credentials, access: session(credentials, token) }
}
