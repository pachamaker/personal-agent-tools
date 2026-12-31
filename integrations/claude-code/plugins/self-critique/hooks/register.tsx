import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register, SessionMessage } from 'claude-code'

import type { Flaw, PickedModel, Review, Status, Verdict } from '../types'

const PANE = 'self-critique'
const TITLE = 'Self-Critique'

const review = atom({ plugin: 'self-critique', key: 'review' } as const, null)
const status = atom({ plugin: 'self-critique', key: 'status' } as const, 'idle')
const error = atom({ plugin: 'self-critique', key: 'error' } as const, '')
const auto = atom({ plugin: 'self-critique', key: 'auto' } as const, false)
const model = atom({ plugin: 'self-critique', key: 'model' } as const, 'session')

const MODELS: { value: PickedModel; label: string }[] = [
  { value: 'session', label: 'Same as session' },
  { value: 'opus', label: 'Opus' },
  { value: 'sonnet', label: 'Sonnet' },
  { value: 'haiku', label: 'Haiku' },
]

const VERDICT_COLOR: Record<Verdict, string> = { Strong: 'success', Mixed: 'warning', Weak: 'error' }

const RUBRIC = `You are a demanding reviewer of an AI assistant's response. Judge it against what the user asked: correctness, completeness, whether it actually did what was asked, clarity, and anything risky or unverified it glossed over.

Reply with JSON only, no prose and no code fence, in exactly this shape:
{"verdict":"Strong"|"Mixed"|"Weak","summary":"one or two sentences","strengths":["..."],"flaws":[{"issue":"what is wrong","fix":"the concrete change that fixes it"}]}

Strong: no flaw worth acting on. Mixed: useful but with flaws worth fixing. Weak: wrong, incomplete or misleading. List at most 5 strengths and 5 flaws, most important first. A flaw's fix must be specific enough to act on without further questions.`

let runId = 0

const hasText = (m: SessionMessage | undefined, role: SessionMessage['role']) =>
  m?.role === role && m.text.trim() !== ''

function lastExchange(messages: readonly SessionMessage[]) {
  const end = messages.findLastIndex(m => hasText(m, 'assistant'))
  if (end < 0) return null
  const start = messages.slice(0, end).findLastIndex(m => hasText(m, 'user'))

  const response = messages
    .slice(start + 1, end + 1)
    .filter(m => hasText(m, 'assistant'))
    .map(m => m.text)
    .join('\n\n')

  return { ask: messages[start]?.text ?? '', response }
}

function parseReview(text: string): Review | null {
  const json = text.slice(text.indexOf('{'), text.lastIndexOf('}') + 1)
  let raw: unknown
  try {
    raw = JSON.parse(json)
  } catch {
    return null
  }
  const r = raw as Partial<Review> | null
  const isStrings = (a: unknown): a is string[] => Array.isArray(a) && a.every(s => typeof s === 'string')
  const isFlaws = (a: unknown): a is Flaw[] =>
    Array.isArray(a) && a.every(f => typeof f?.issue === 'string' && typeof f?.fix === 'string')
  if (
    !r ||
    !['Strong', 'Mixed', 'Weak'].includes(r.verdict as string) ||
    typeof r.summary !== 'string' ||
    !isStrings(r.strengths) ||
    !isFlaws(r.flaws)
  ) {
    return null
  }

  return { verdict: r.verdict as Verdict, summary: r.summary, strengths: r.strengths, flaws: r.flaws }
}

async function fail($: EngineInterface, id: number, message: string) {
  if (id !== runId) return
  await update($, error, () => message)
  await update($, status, (): Status => 'error')
}

async function critique($: EngineInterface) {
  const id = ++runId
  await update($, status, (): Status => 'running')

  const exchange = lastExchange(await $.session.messages())
  if (!exchange) return fail($, id, 'No response to review yet.')

  const picked = await read($, model)
  const prompt = `<user_request>\n${exchange.ask}\n</user_request>\n\n<assistant_response>\n${exchange.response}\n</assistant_response>`

  try {
    const reply = await $.model.complete({
      model: picked === 'session' ? await $.session.model() : picked,
      system: RUBRIC,
      prompt,
      maxTokens: 2000,
      timeoutMs: 120000,
    })
    if (!reply.isAnswered) return fail($, id, `The reviewer gave no answer (${reply.reason}).`)

    const parsed = parseReview(reply.text)
    if (!parsed) return fail($, id, 'The reviewer answered in an unexpected format. Try Rerun.')
    if (id !== runId) return

    await update($, review, () => parsed)
    await update($, status, (): Status => 'idle')
  } catch (err) {
    await fail($, id, err instanceof Error ? err.message : String(err))
  }
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({ name: 'critique', description: "Review Claude's last response in a side pane" })

    return next(e)
  })

  on('command.run', { command: 'critique' }, async $ => {
    await $.ui.open({ id: PANE, title: TITLE })
    void critique($)

    return { text: 'Self-Critique pane opened.' }
  })

  on('turn.complete', async ($, e, next) => {
    if (e.agentId === undefined && e.reason === 'answer' && e.answer.trim() && (await read($, auto))) {
      void $.ui.open({ id: PANE, title: TITLE })
      void critique($)
    }

    return next(e)
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const ui = $.ui.resolve(e)
    const { Box, Text, Button } = ui
    const current = await read($, review)
    const state = await read($, status)
    const isAuto = await read($, auto)
    const picked = await read($, model)
    const pickedAt = MODELS.findIndex(m => m.value === picked)

    return (
      <Box flexDirection="column" gap={1}>
        <Box flexDirection="row" gap={1} flexWrap="wrap">
          <Button key="rerun" label="Rerun" onPress={() => void critique($)} />
          <Button key="auto" label={`Auto: ${isAuto ? 'on' : 'off'}`} onPress={() => update($, auto, isOn => !isOn)} />
          {'Select' in ui ? (
            <ui.Select
              key="model"
              label="Model"
              options={MODELS}
              value={picked}
              onSelect={(value: string) => {
                const pick = MODELS.find(m => m.value === value)
                if (pick) void update($, model, () => pick.value)
              }}
            />
          ) : (
            // Mobile draws no Select: a button that cycles through the models.
            <Button
              key="model"
              label={`Model: ${MODELS[pickedAt]?.label}`}
              onPress={() => update($, model, () => MODELS[(pickedAt + 1) % MODELS.length]?.value ?? 'session')}
            />
          )}
        </Box>

        {state === 'running' && <Text dimColor>Reviewing the last response…</Text>}
        {state === 'error' && <Text color="error">{await read($, error)}</Text>}
        {state !== 'running' && !current && state !== 'error' && <Text dimColor>No review yet. Press Rerun.</Text>}

        {current && (
          <Box flexDirection="column" gap={1}>
            <Text bold color={VERDICT_COLOR[current.verdict]}>
              {current.verdict}
            </Text>
            <Text>{current.summary}</Text>

            <Box flexDirection="column">
              <Text bold>Strengths</Text>
              {current.strengths.length === 0 && <Text dimColor>None noted.</Text>}
              {current.strengths.map(s => (
                <Text>+ {s}</Text>
              ))}
            </Box>

            <Box flexDirection="column" gap={1}>
              <Text bold>Flaws</Text>
              {current.flaws.length === 0 && <Text dimColor>None found.</Text>}
              {current.flaws.map((flaw, i) => (
                <Box flexDirection="column">
                  <Text>- {flaw.issue}</Text>
                  <Text dimColor>Fix: {flaw.fix}</Text>
                  <Button
                    key={`fix-${i}`}
                    label="Make this fix"
                    onPress={() =>
                      void $.prompt.submit({
                        text: `Revise your last response to fix this issue: ${flaw.issue}\nProposed fix: ${flaw.fix}`,
                        asUser: true,
                      })
                    }
                  />
                </Box>
              ))}
            </Box>
          </Box>
        )}
      </Box>
    )
  })
}
