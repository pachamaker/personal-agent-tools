import { expect, test } from 'claude-code/testing'
import type { TestBody } from 'claude-code/testing'

const BAND = {
  plugin: 'ship-bar',
  component: 'AbovePrompt',
  requestId: 'above-prompt',
  props: {
    hasSurvey: false, isCollapsed: false,
    isWorking: false,
    maxRows: 10,
    bodyColumns: 100,
    scroll: { offset: 0, bodyRows: 10 },
    view: {},
  },
} as const

const GIT: Record<string, string> = {
  'rev-parse': '/repo/.claude/worktrees/wt1\n/repo/.git\n',
  status: '# branch.oid abc\n# branch.head feat/x\n# branch.upstream origin/feat/x\n# branch.ab +2 -0\n1 .M N... 100644 100644 100644 a b App.swift\n',
}

const fakeHost = (on: Parameters<TestBody>[1]) => {
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('process.run', (_, e) => {
    const [cmd, sub] = e.argv
    if (cmd === 'printenv') return { value: { exitCode: 0, stdout: '/tmp/example\n', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
    if (cmd === 'git') return { value: { exitCode: 0, stdout: GIT[sub ?? ''] ?? '', stderr: '', isStdoutTruncated: false, isStderrTruncated: false } }
    return { value: { exitCode: 1, stdout: '', stderr: 'no pull requests found', isStdoutTruncated: false, isStderrTruncated: false } }
  })
}

test('the band shows the repo and its Commit button sends the commit prompt', async ($, on) => {
  fakeHost(on)
  const sent: string[] = []
  on('prompt.submit', (_, e) => {
    sent.push(e.text)
    return { text: e.text }
  })

  await $.session.start({ cwd: '/repo/.claude/worktrees/wt1', surface: 'desktop', isInteractive: true })

  for (const surface of ['terminal', 'desktop'] as const) {
    const ui = await $.ui.mount({ ...BAND, surface })
    expect((await ui.find({ type: 'Text', text: /feat\/x/ }))).toBeDefined()
    expect((await ui.find({ type: 'Text', text: /worktree wt1/ }))).toBeDefined()
    expect((await ui.find({ type: 'Text', text: /1 uncommitted/ }))).toBeDefined()
    expect(await ui.find({ type: 'Button', key: 'push' })).toBeUndefined()
    await ui.press({ key: 'commit' })
    await ui.unmount()
  }

  expect(sent).toHaveLength(2)
  expect(sent[0]).toMatch(/Conventional Commits/)
})

test('Bash may not cd from the worktree into the main checkout', async ($, on) => {
  fakeHost(on)
  on('tool.call', () => ({ result: {} }))
  await $.session.start({ cwd: '/repo/.claude/worktrees/wt1', surface: 'desktop', isInteractive: true })

  const stray = await $.tool.call({ tool: 'Bash', command: 'cd /repo && make build' })
  expect(stray.deny).toMatch(/Use \/repo\/\.claude\/worktrees\/wt1 instead/)

  const mainSub = await $.tool.call({ tool: 'Bash', command: 'cd "/repo/NextUpCore"; swift test' })
  expect(mainSub.deny).toMatch(/Use \/repo\/\.claude\/worktrees\/wt1\/NextUpCore instead/)

  const own = await $.tool.call({ tool: 'Bash', command: 'cd /repo/.claude/worktrees/wt1/NextUpCore && swift test' })
  expect(own.deny).toBeUndefined()
})
