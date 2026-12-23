import { useCallback, useEffect, useState } from 'react'
import type { ModelListing, VoiceApi, VoiceSettings, VoiceState } from './voiceClient'

interface Props {
  client: VoiceApi
  state: VoiceState
  className?: string
}

const VOICE_NOTE: Record<VoiceSettings['voice_path'], (settings: VoiceSettings) => string> = {
  app: () => 'The recording is turned into words first. This page can also send the words itself.',
  handy: (s) => `Handy transcribes. A transcript that starts with "${s.wake_words[0] ?? 'the wake word'}" becomes a command.`,
  direct: () => 'The recording goes to the model as sound. Only a local model that accepts audio can take it.',
}

/**
 * Settings for the app: Claude or a local model, one list of what oMLX and
 * Ollama are serving, auto mode, and which voice path to test.
 */
export function ModelSourceSwitch({ client, state, className = '' }: Props) {
  const settings = state.settings
  const [listing, setListing] = useState<ModelListing | null>(null)
  const [problem, setProblem] = useState('')

  const loadModels = useCallback(() => {
    client.models().then(setListing, () => setProblem(`${state.app} isn't answering.`))
  }, [client])

  useEffect(() => {
    if (settings.source === 'local') loadModels()
  }, [settings.source, loadModels])

  const save = (patch: Partial<VoiceSettings>) => {
    client.saveSettings(patch).then(
      (res) => setProblem(res.problems.join(' ')),
      () => setProblem(`${state.app} isn't answering.`),
    )
  }

  const picked = settings.local_model
  const pickedValue = picked ? `${picked.source}|${picked.id}` : ''
  const takesAudio = !!picked && settings.audio_models.includes(picked.id)
  const notes = (listing?.groups ?? []).map((group) => group.note).filter(Boolean)

  return (
    <div className={`flex flex-col gap-3 text-sm text-ink ${className}`}>
      <div role="group" aria-label="Model source" className="inline-flex self-start overflow-hidden rounded-md border border-line">
        {(['claude', 'local'] as const).map((source) => (
          <button
            key={source}
            type="button"
            aria-pressed={settings.source === source}
            onClick={() => save({ source })}
            className={`px-3 py-1.5 ${settings.source === source ? 'bg-ink font-semibold text-white' : 'bg-white'}`}
          >
            {source === 'claude' ? 'Claude (Max plan or API key)' : 'Local model'}
          </button>
        ))}
      </div>

      {settings.source === 'local' && (
        <label className="flex flex-col gap-1">
          <span className="text-ink-2">Local model</span>
          <select
            value={pickedValue}
            onFocus={loadModels}
            onChange={(event) => {
              const [source, ...rest] = event.target.value.split('|')
              save({ local_model: event.target.value ? { source: source as 'omlx' | 'ollama', id: rest.join('|') } : null })
            }}
            className="rounded-md border border-line bg-white px-2 py-1.5"
          >
            <option value="">Pick a model</option>
            {picked && !listing && <option value={pickedValue}>{picked.id}</option>}
            {listing?.groups.map((group) => (
              <optgroup key={group.source} label={group.label}>
                {group.models.length === 0 && <option disabled>{group.note || 'No models'}</option>}
                {group.models.map((model) => (
                  <option key={model.id} value={`${group.source}|${model.id}`}>
                    {model.label}
                  </option>
                ))}
              </optgroup>
            ))}
          </select>
          {notes.length > 0 && <span className="text-ink-2">{notes.join('. ')}</span>}
        </label>
      )}

      <label className="flex items-start gap-2">
        <input type="checkbox" checked={settings.auto_mode} onChange={(event) => save({ auto_mode: event.target.checked })} className="mt-0.5" />
        <span>
          <span className="font-semibold">Auto mode. </span>
          {settings.auto_mode
            ? 'It clicks and types by itself, and stops before anything that sends, submits, books, pays or deletes.'
            : 'Every click and keystroke asks you first.'}
        </span>
      </label>

      <label className="flex flex-col gap-1">
        <span className="text-ink-2">Voice input</span>
        <select
          value={settings.voice_path}
          onChange={(event) => save({ voice_path: event.target.value as VoiceSettings['voice_path'] })}
          className="rounded-md border border-line bg-white px-2 py-1.5"
        >
          <option value="app">The mic, turned into words first</option>
          <option value="handy">Handy transcribes first</option>
          <option value="direct">Audio straight to the model</option>
        </select>
        <span className="text-ink-2">{VOICE_NOTE[settings.voice_path](settings)}</span>
      </label>

      {settings.voice_path === 'direct' && settings.source === 'local' && picked && (
        <label className="flex items-start gap-2">
          <input
            type="checkbox"
            checked={takesAudio}
            onChange={(event) => {
              const next = new Set(settings.audio_models)
              if (event.target.checked) next.add(picked.id)
              else next.delete(picked.id)
              save({ audio_models: [...next] })
            }}
            className="mt-0.5"
          />
          <span>{picked.id} takes audio</span>
        </label>
      )}

      {problem && <p className="inline-block self-start rounded-md bg-bad-wash px-2 py-1 text-bad-ink">{problem}</p>}
    </div>
  )
}
