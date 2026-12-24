import { useState } from 'react'
import type { VoiceApi, VoiceCard, VoiceState } from './voiceClient'

const KIND_LABEL: Record<VoiceCard['kind'], string> = {
  answer: 'Answer',
  noted: 'Note',
  stopped: 'Stopped',
  question: 'Question',
  confirm: 'Needs your Go',
  error: 'Problem',
}

const KIND_STYLE: Record<VoiceCard['kind'], string> = {
  answer: 'border-line bg-white',
  noted: 'border-line bg-white',
  stopped: 'border-line bg-white',
  question: 'border-amber-400 bg-amber-50',
  confirm: 'border-amber-400 bg-amber-50',
  error: 'border-red-300 bg-bad-wash',
}

interface Props {
  client: VoiceApi
  state: VoiceState
  /** How many cards show before the rest fold into a count. */
  max?: number
  className?: string
}

/**
 * The messages the model may put on screen: a final answer, a question, a
 * confirmation before a risky step, or an error. Progress is one status line
 * that is replaced in place and never adds a card. Every card has an X.
 */
export function VoiceCards({ client, state, max = 3, className = '' }: Props) {
  const [showAll, setShowAll] = useState(false)
  const [opened, setOpened] = useState<ReadonlySet<string>>(new Set())

  const newestFirst = [...state.cards].reverse()
  const shown = showAll ? newestFirst : newestFirst.slice(0, max)
  const folded = newestFirst.length - shown.length

  const toggle = (id: string) =>
    setOpened((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })

  if (!state.running && newestFirst.length === 0) return null

  return (
    <div className={`flex w-80 max-w-full flex-col gap-2 text-sm text-ink ${className}`} aria-label={`${state.app} messages`}>
      {state.running && (
        <div className="flex items-center gap-2 rounded-md border border-line bg-white px-3 py-2">
          <p className="min-w-0 flex-1 truncate text-ink-2" role="status" aria-live="polite">
            {state.status || 'Working'}
          </p>
          <button
            type="button"
            onClick={() => void client.stop()}
            className="shrink-0 rounded-md bg-red-700 px-2 py-1 font-semibold text-white"
          >
            Stop
          </button>
        </div>
      )}

      {shown.map((card) => {
        const open = opened.has(card.id)
        return (
          <div key={card.id} className={`rounded-md border px-3 py-2 ${KIND_STYLE[card.kind]}`} data-kind={card.kind}>
            <div className="flex items-start gap-2">
              <span className="flex-1 text-xs uppercase tracking-wide text-ink-2">{KIND_LABEL[card.kind]}</span>
              <button
                type="button"
                aria-label="Close this message"
                onClick={() => void client.dismiss(card.id)}
                className="-mr-1 -mt-1 shrink-0 rounded px-1 text-lg leading-none text-ink-2"
              >
                ×
              </button>
            </div>
            <p className="mt-1 whitespace-pre-wrap [overflow-wrap:anywhere]">{open && card.more ? card.more : card.text}</p>
            {card.more && (
              <button type="button" onClick={() => toggle(card.id)} className="mt-1 underline">
                {open ? 'Show less' : 'Show more'}
              </button>
            )}
            {card.buttons.length > 0 && (
              <div className="mt-2 flex gap-2">
                {card.buttons.map((button) => (
                  <button
                    key={button.id}
                    type="button"
                    onClick={() => void client.answer(card.id, button.id)}
                    className={
                      button.id === 'go'
                        ? 'rounded-md bg-ink px-3 py-1 font-semibold text-white'
                        : 'rounded-md border border-line bg-white px-3 py-1'
                    }
                  >
                    {button.label}
                  </button>
                ))}
              </div>
            )}
            {card.kind === 'question' && card.waiting && <p className="mt-1 text-ink-2">Say your answer on the mic.</p>}
          </div>
        )
      })}

      {(folded > 0 || (showAll && newestFirst.length > max)) && (
        <button type="button" onClick={() => setShowAll((value) => !value)} className="self-start text-ink-2 underline">
          {showAll ? `Show the newest ${max}` : `${folded} more`}
        </button>
      )}
    </div>
  )
}
