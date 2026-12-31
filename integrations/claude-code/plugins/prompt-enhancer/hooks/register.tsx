import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

const PANE = 'prompt-enhancer'
const isBusy = atom({ plugin: 'prompt-enhancer', key: 'isBusy' } as const, false)
const result = atom({ plugin: 'prompt-enhancer', key: 'result' } as const, null)

const INSTRUCTIONS = `You are rewriting a draft prompt the user is about to send to you. Do not carry out the task. Reply with the rewritten prompt only: no preamble, no code fences, no commentary.

Keep the user's language, intent and scope. Do not invent facts, files or requirements; where something is unknown, turn it into a question. Structure the rewrite as:

1. The task, restated precisely in one short paragraph.
2. "Skills to use:" the installed skills (exact names from your skills listing) that fit this task, each with a few words on why. Omit the section if none fit.
3. "Project context:" the files, modules, conventions, commands and constraints of the current project (from CLAUDE.md, the git status and this conversation) that bear on the task.
4. "Ask me before starting:" the key decisions you would need the user to make, as short questions.
5. "Done looks like:" a concrete, checkable description of the finished result.

The draft:
`

async function rewrite($: EngineInterface, draft: string): Promise<string | undefined> {
  const forked = await $.model.fork({ prompt: INSTRUCTIONS + draft })
  if (forked.isAnswered) {
    return forked.text.trim()
  }
  if (forked.reason !== 'nothing-to-fork') {
    $.ui.toast(`Enhance failed: ${forked.reason}`)
    return undefined
  }

  const usage = await $.session.usage({ breakdown: 'full' })
  const skills = usage.context.breakdown?.skills?.skillFrontmatter.map(s => s.name) ?? []
  const claudeMd = await $.fs.read('CLAUDE.md').catch(() => '')
  const completed = await $.model.complete({
    model: 'sonnet',
    system: `Installed skills: ${skills.join(', ') || 'none'}\n\nProject CLAUDE.md:\n${claudeMd || '(none)'}`,
    prompt: INSTRUCTIONS + draft,
  })
  if (!completed.isAnswered) {
    $.ui.toast(`Enhance failed: ${completed.reason}`)
    return undefined
  }

  return completed.text.trim()
}

async function withBusy<T>($: EngineInterface, work: () => Promise<T>): Promise<T | undefined> {
  if (await read($, isBusy)) {
    return undefined
  }
  await update($, isBusy, () => true)
  try {
    return await work()
  } finally {
    await update($, isBusy, () => false)
  }
}

// ponytail: no cancel; add an AbortController on model calls if enhances run long
async function enhance($: EngineInterface) {
  await withBusy($, async () => {
    const { text } = await $.prompt.read()
    if (!text.trim()) {
      $.ui.toast('Type a draft first, or use /enhance <draft>')
      return
    }
    const rewritten = await rewrite($, text)
    if (!rewritten) {
      return
    }
    const filled = await $.prompt.fill({ text: rewritten, mode: 'replace' })
    if (!filled.isFilled) {
      $.ui.toast(
        filled.refusal === 'no_composer'
          ? "This prompt box isn't reachable by mods. Use /enhance <draft>"
          : 'Could not replace the draft (a dialog is open?)',
      )
    }
  })
}

async function send($: EngineInterface) {
  const { text } = await $.prompt.read()
  if (!text.trim()) {
    return
  }
  await $.prompt.fill({ text: '', mode: 'replace' })
  await $.prompt.submit({ text, asUser: true })
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    await $.command.register({
      name: 'enhance',
      description: 'Rewrite a draft prompt with fitting skills, project context, questions and a definition of done',
      argumentHint: '<draft>',
    })

    return next(e)
  })

  on('command.run', { command: 'enhance' }, async ($, e) => {
    if (!e.args.trim()) {
      return { text: 'Usage: /enhance <draft prompt>' }
    }
    const rewritten = await withBusy($, () => rewrite($, e.args))
    if (!rewritten) {
      return {}
    }
    await update($, result, () => rewritten)
    await $.ui.open({ id: PANE, title: 'Enhanced prompt' })

    return {}
  })

  on('ui.render', { component: 'Pane', requestId: PANE }, async ($, e) => {
    const { Box, Button, Markdown, Text } = $.ui.resolve(e)
    const text = await read($, result)
    if (!text) {
      return <Text dimColor>Nothing enhanced yet. Run /enhance &lt;draft&gt;.</Text>
    }
    const close = async () => {
      await update($, result, () => null)
      await $.ui.close({ id: PANE })
    }

    return (
      <Box flexDirection="column">
        <Markdown text={text} />
        <Box>
          <Button
            key="send"
            label="Send"
            hotkey="s"
            variant="primary"
            onPress={async () => {
              await close()
              await $.prompt.submit({ text, asUser: true })
            }}
          />
          <Button
            key="copy"
            label="Copy"
            hotkey="c"
            onPress={async () => {
              const copied = await $.ui.copy({ text, surface: e.surface })
              $.ui.toast(copied.isCopied ? 'Copied' : `Copy failed: ${copied.reason}`)
            }}
          />
          <Button key="close" label="Close" role="dismiss" onPress={close} />
        </Box>
      </Box>
    )
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (e.props.hasSurvey) {
      return next(e)
    }
    const { Box, Button } = $.ui.resolve(e)
    const busy = await read($, isBusy)

    return (
      <Box>
        <Button
          key="enhance"
          label={busy ? 'Enhancing…' : 'Enhance'}
          hotkey="e"
          variant="primary"
          onPress={() => enhance($)}
        />
        <Button key="send" label="Send" hotkey="s" onPress={() => send($)} />
      </Box>
    )
  })
}
