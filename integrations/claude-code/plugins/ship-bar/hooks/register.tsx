import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { PullRequest, Repo } from '../types'

const repo = atom({ plugin: 'ship-bar', key: 'repo' } as const, null)

const WORKTREES = '/.claude/worktrees/'
const CD = /(?:^|[\s;&|(])cd\s+(?:"([^"]+)"|'([^']+)'|([^\s;&|)]+))/g

async function refresh($: EngineInterface): Promise<{ root: string; mainRoot: string }> {
  const paths = await $.process.run(['git', 'rev-parse', '--show-toplevel', '--path-format=absolute', '--git-common-dir'])
  if (paths.exitCode !== 0) {
    await update($, repo, () => null)
    return { root: '', mainRoot: '' }
  }
  const [root = '', commonDir = ''] = paths.stdout.trim().split('\n')
  const mainRoot = commonDir.replace(/\/\.git\/?$/, '')

  const status = await $.process.run(['git', 'status', '--porcelain=v2', '--branch'])
  const lines = status.stdout.split('\n').filter(Boolean)
  const header = (name: string) =>
    lines.find(l => l.startsWith(`# branch.${name} `))?.slice(`# branch.${name} `.length)
  const ab = header('ab')?.match(/^\+(\d+)/)

  // ponytail: gh needs the network on every turn end; cache by branch+HEAD if it gets slow.
  const view = await $.process
    .run(['gh', 'pr', 'view', '--json', 'number,state,url'], { timeoutMs: 5000 })
    .catch(() => undefined)
  const pr: PullRequest | null = view?.exitCode === 0 ? JSON.parse(view.stdout) : null

  const next: Repo = {
    branch: header('head') ?? '(unknown)',
    worktree: root === mainRoot ? null : root.slice(root.lastIndexOf('/') + 1),
    dirty: lines.filter(l => !l.startsWith('#')).length,
    ahead: ab ? Number(ab[1]) : null,
    pr,
  }
  await update($, repo, () => next)
  return { root, mainRoot }
}

export const register: Register = on => {
  let root = ''
  let mainRoot = ''
  let home = ''

  const strayCd = (command: string) => {
    for (const m of command.matchAll(CD)) {
      let path = (m[1] ?? m[2] ?? m[3] ?? '').replace(/\/+$/, '')
      if (path === '~' || path.startsWith('~/')) path = home + path.slice(1)
      const isMain = path === mainRoot || path.startsWith(mainRoot + '/')
      if (isMain && !path.startsWith(mainRoot + WORKTREES)) return path
    }
    return undefined
  }

  on('session.start', async ($, e, next) => {
    const started = await next(e)
    home = (await $.process.run(['printenv', 'HOME'])).stdout.trim()
    ;({ root, mainRoot } = await refresh($))
    return started
  })

  on('turn.complete', async ($, e, next) => {
    const done = await next(e)
    ;({ root, mainRoot } = await refresh($))
    return done
  })

  on('tool.call', { tool: 'Bash' }, ($, e, next) => {
    const stray = mainRoot && root !== mainRoot ? strayCd(e.command) : undefined
    if (!stray) return next(e)

    return {
      deny:
        `ship-bar: this session works in the worktree ${root}. ` +
        `\`cd ${stray}\` enters the main checkout, so edits and builds would land on another branch. ` +
        `Use ${root + stray.slice(mainRoot.length)} instead, or ask the person if the main checkout is really meant.`,
    }
   }).catch(($, e, next) => next(e))

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    const r = await read($, repo)
    if (e.props.hasSurvey || r === null) return next(e)

    const { Box, Button, Text } = $.ui.resolve(e)
    const send = (text: string) => () => $.prompt.submit({ text, asUser: true })

    const isTrunk = r.branch === 'main' || r.branch === 'master'
    const isOpen = r.pr?.state === 'OPEN'
    const canCommit = r.dirty > 0
    const canPush = !canCommit && !isTrunk && (r.ahead === null || r.ahead > 0 || r.pr === null)
    const canMerge = !canCommit && isOpen && r.ahead === 0

    return (
      <Box flexDirection="row" flexWrap="wrap" columnGap={1}>
        <Text bold>⎇ {r.branch}</Text>
        <Text color={r.worktree ? 'subtle' : 'warning'}>
          {r.worktree ? `· worktree ${r.worktree}` : '· main checkout'}
        </Text>
        {r.dirty > 0 && <Text color="warning">· {r.dirty} uncommitted</Text>}
        {r.ahead === null && !isTrunk && <Text dimColor>· not pushed</Text>}
        {r.ahead !== null && r.ahead > 0 && <Text dimColor>· {r.ahead} unpushed</Text>}
        {r.pr && (
          <Text color={r.pr.state === 'MERGED' ? 'merged' : isOpen ? 'success' : 'subtle'}>
            · PR #{r.pr.number} {r.pr.state.toLowerCase()}
          </Text>
        )}
        {!e.props.isWorking && canCommit && (
          <Button
            key="commit"
            label="Commit"
            hotkey="c"
            variant="primary"
            onPress={send(
              'Commit the uncommitted changes as focused Conventional Commits, one per logical change ' +
                '(split along PR boundaries if the work spans several).',
            )}
          />
        )}
        {!e.props.isWorking && canPush && (
          <Button
            key="push"
            label={isOpen ? 'Push' : 'Push + PR'}
            hotkey="p"
            variant="primary"
            onPress={send(
              isOpen
                ? `Push this branch to its open PR #${r.pr?.number}.`
                : 'Push this branch and open a PR into main.',
            )}
          />
        )}
        {!e.props.isWorking && canMerge && (
          <Button
            key="merge"
            label={`Merge #${r.pr?.number}`}
            hotkey="m"
            onPress={send(`Squash-merge PR #${r.pr?.number} into main.`)}
          />
        )}
      </Box>
    )
  })
}
