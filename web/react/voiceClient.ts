// Talks to the app's server (lurch.py serve). No dependencies.

export type CardKind = 'answer' | 'noted' | 'stopped' | 'question' | 'confirm' | 'error'

export interface VoiceCard {
  id: string
  kind: CardKind
  text: string
  /** The full text when `text` was cut for the screen. */
  more: string | null
  run_id: string | null
  ts: number
  buttons: { id: 'go' | 'cancel'; label: string }[]
  /** True while a confirmation or a question still waits for the owner. */
  waiting: boolean
}

export interface LocalModelRef {
  source: 'omlx' | 'ollama'
  id: string
}

export interface VoiceSettings {
  source: 'claude' | 'local'
  claude_model: string
  local_model: LocalModelRef | null
  local_runner: 'loop' | 'claude-code'
  omlx_url: string
  omlx_key_set: boolean
  ollama_url: string
  voice_path: 'app' | 'handy' | 'direct'
  wake_words: string[]
  audio_models: string[]
  auto_mode: boolean
  stop_words: string[]
  always_ask_apps: string[]
  enter_sends_apps: string[]
  max_actions: number
  max_minutes: number
}

export interface VoiceRun {
  id: string
  text: string
  via: string
  source: string
  started: number
  state: 'running' | 'done' | 'stopped' | 'error'
  actions: number
}

export interface VoiceState {
  /** The app's name, from identity.json. */
  app: string
  seq: number
  version: string
  running: boolean
  run: VoiceRun | null
  /** One line that is replaced in place while a command runs. Empty when idle. */
  status: string
  /** Open cards, oldest first. */
  cards: VoiceCard[]
  settings: VoiceSettings
}

export interface ModelGroup {
  source: 'omlx' | 'ollama'
  label: string
  running: boolean
  /** Why the list is empty, such as "Ollama isn't running". Empty when all is well. */
  note: string
  models: { id: string; label: string }[]
}

export interface ModelListing {
  groups: ModelGroup[]
  selected: LocalModelRef | null
}

/** What the components need. VoiceClient implements it; tests can pass a stub. */
export interface VoiceApi {
  state(since?: number, wait?: number, signal?: AbortSignal): Promise<VoiceState>
  command(text: string, via?: string): Promise<{ run_id?: string; answered?: string; error?: string }>
  stop(): Promise<unknown>
  dismiss(cardId: string): Promise<unknown>
  answer(cardId: string, reply: string): Promise<unknown>
  saveSettings(patch: Partial<VoiceSettings> & { omlx_key?: string }): Promise<{ settings: VoiceSettings; problems: string[] }>
  models(): Promise<ModelListing>
}

export class VoiceError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

const TOKEN_HEADER = 'X-Lurch-Token'

export class VoiceClient implements VoiceApi {
  private tokenPromise: Promise<string> | null

  /**
   * @param baseUrl where the sidecar listens
   * @param token   leave out on a page that is on the server's allowed list: the server hands its token to it
   */
  constructor(private baseUrl = 'http://127.0.0.1:51236', token?: string) {
    this.tokenPromise = token ? Promise.resolve(token) : null
  }

  private token(): Promise<string> {
    if (!this.tokenPromise) {
      this.tokenPromise = fetch(`${this.baseUrl}/voice/token`)
        .then(async (res) => {
          if (!res.ok) throw new VoiceError('The app did not hand this page its token.', res.status)
          return ((await res.json()) as { token: string }).token
        })
        .catch((err) => {
          this.tokenPromise = null // try again on the next call
          throw err
        })
    }
    return this.tokenPromise
  }

  private async request<T>(method: 'GET' | 'POST', path: string, body?: unknown, signal?: AbortSignal, raw?: Blob): Promise<T> {
    const headers: Record<string, string> = { [TOKEN_HEADER]: await this.token() }
    if (raw) headers['Content-Type'] = raw.type || 'audio/wav'
    else if (body !== undefined) headers['Content-Type'] = 'application/json'
    const res = await fetch(this.baseUrl + path, {
      method,
      headers,
      body: raw ?? (body !== undefined ? JSON.stringify(body) : undefined),
      signal,
    })
    const data = (await res.json().catch(() => ({}))) as Record<string, unknown>
    if (!res.ok && !(path === '/voice/settings' && res.status === 400)) {
      throw new VoiceError(String(data.message ?? data.error ?? 'The app refused the request.'), res.status)
    }
    return data as T
  }

  state(since = 0, wait = 0, signal?: AbortSignal) {
    return this.request<VoiceState>('GET', `/voice/state?since=${since}&wait=${wait}`, undefined, signal)
  }
  /** Send what the owner said. While a question card waits, the words answer it instead. */
  command(text: string, via = 'page') {
    return this.request<{ run_id?: string; answered?: string; error?: string }>('POST', '/voice/command', { text, via })
  }
  stop() {
    return this.request('POST', '/voice/stop', {})
  }
  dismiss(cardId: string) {
    return this.request('POST', `/voice/cards/${cardId}/dismiss`, {})
  }
  answer(cardId: string, reply: string) {
    return this.request('POST', `/voice/cards/${cardId}/answer`, { reply })
  }
  saveSettings(patch: Partial<VoiceSettings> & { omlx_key?: string }) {
    return this.request<{ settings: VoiceSettings; problems: string[] }>('POST', '/voice/settings', patch)
  }
  models() {
    return this.request<ModelListing>('GET', '/voice/models')
  }
  /** A plain answer with no screen control, through whichever model source is picked. */
  ask(text: string) {
    return this.request<{ answer: string }>('POST', '/voice/ask', { text })
  }
  /** The mic in Handy mode: start or stop Handy and treat its next transcript as a command. */
  handyListen() {
    return this.request<{ ok: boolean; error?: string }>('POST', '/voice/handy/listen', {})
  }
  /** Audio straight to the model. Only works when the voice path and the model allow it. */
  sendAudio(wav: Blob) {
    return this.request<{ run_id?: string }>('POST', '/voice/audio', undefined, undefined, wav)
  }
}
