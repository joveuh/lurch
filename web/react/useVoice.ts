import { useEffect, useState } from 'react'
import type { VoiceApi, VoiceState } from './voiceClient'

/** Follows the sidecar's state with a long poll, and says so when it can't be reached. */
export function useVoice(client: VoiceApi): { state: VoiceState | null; offline: boolean } {
  const [state, setState] = useState<VoiceState | null>(null)
  const [offline, setOffline] = useState(false)

  useEffect(() => {
    const abort = new AbortController()
    let stopped = false
    let seq = 0
    ;(async () => {
      while (!stopped) {
        try {
          const next = await client.state(seq, seq ? 25 : 0, abort.signal)
          if (stopped) return
          seq = next.seq
          setState(next)
          setOffline(false)
        } catch {
          if (stopped) return
          setOffline(true)
          await new Promise((resolve) => setTimeout(resolve, 2000))
        }
      }
    })()
    return () => {
      stopped = true
      abort.abort()
    }
  }, [client])

  return { state, offline }
}
