import { expect, test } from 'claude-code/testing'

const PANE = {
  plugin: 'self-critique',
  component: 'Pane',
  requestId: 'self-critique',
  props: {
    title: 'Self-Critique',
    isFocused: false,
    bodyColumns: 60,
    placement: 'dock',
    scroll: { offset: 0, bodyRows: 40 },
    view: {},
  },
} as const

const REPLY = JSON.stringify({
  verdict: 'Mixed',
  summary: 'Useful but skips the edge case.',
  strengths: ['Clear steps'],
  flaws: [{ issue: 'Ignores empty input', fix: 'Handle the empty list first' }],
})

test('reviews the last response and sends a fix, on every surface', async ($, on) => {
  const asked: string[] = []
  const submitted: string[] = []

  on('command.register', () => ({ value: { command: 'critique' } }))
  on('ui.open', () => ({ value: { isPlaced: true } }))
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.model', () => ({ value: 'claude-opus-5-5' }))
  on('session.messages', () => ({
    value: [
      { role: 'user', text: 'Sum a list', toolUses: [] },
      { role: 'assistant', text: 'Use reduce.', toolUses: [] },
    ],
  }))
  on('model.complete', (_, e) => {
    asked.push(`${e.model}|${e.prompt}`)

    return { value: { isAnswered: true, text: REPLY, usage: { input_tokens: 1, output_tokens: 1, cache_creation_input_tokens: 0, cache_read_input_tokens: 0 } } }
  })
  on('prompt.submit', (_, e) => {
    submitted.push(e.text)

    return { text: e.text }
  })

  await $.session.start({ cwd: '/', surface: 'desktop', isInteractive: true })

  for (const surface of ['terminal', 'desktop', 'vscode', 'mobile'] as const) {
    const ui = await $.ui.mount({ ...PANE, surface })
    await ui.press({ key: 'rerun' })

    expect((await ui.find({ type: 'Text', text: /^Mixed$/ }))?.text).toBe('Mixed')
    expect(await ui.find({ type: 'Text', text: /Ignores empty input/ })).toBeDefined()

    await ui.press({ key: 'fix-0' })
    expect(submitted.at(-1)).toContain('Ignores empty input')
    await ui.unmount()
  }

  expect(asked[0]).toContain('claude-opus-5-5|')
  expect(asked[0]).toContain('Use reduce.')
})
