import { expect, test } from 'claude-code/testing'

const BAND = {
  plugin: 'prompt-enhancer',
  component: 'AbovePrompt',
  props: {
    hasSurvey: false, isCollapsed: false,
    isWorking: false,
    maxRows: 4,
    bodyColumns: 80,
    scroll: { offset: 0, bodyRows: 4 },
    view: {},
  },
} as const

const usage = {
  input_tokens: 0,
  output_tokens: 0,
  cache_creation_input_tokens: 0,
  cache_read_input_tokens: 0,
}

test('Enhance rewrites the draft in place and Send submits it', async ($, on) => {
  let draft = ''
  let filled: string[] = []
  let submitted: string[] = []

  on('prompt.read', () => ({ value: { text: draft, cursor: draft.length } }))
  on('model.fork', (_, e) => ({
    value: { isAnswered: true, text: `  ENHANCED: ${e.prompt.slice(-13)}\n`, usage },
  }))
  on('prompt.fill', (_, e) => {
    filled.push(e.text)
    draft = e.text
    return { isFilled: true }
  })
  on('prompt.submit', (_, e) => {
    submitted.push(e.text)
    return { text: e.text }
  })

  for (const surface of ['terminal', 'desktop'] as const) {
    draft = 'add dark mode'
    filled = []
    submitted = []
    const ui = await $.ui.mount({ ...BAND, surface })

    await ui.press({ key: 'enhance' })
    expect(filled).toEqual(['ENHANCED: add dark mode'])
    expect(submitted).toEqual([])

    await ui.press({ key: 'send' })
    expect(submitted).toEqual(['ENHANCED: add dark mode'])
    expect(filled.at(-1)).toBe('')
    await ui.unmount()
  }
})
