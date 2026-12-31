export type PullRequest = { number: number; state: string; url: string }

export type Repo = {
  branch: string
  worktree: string | null
  dirty: number
  ahead: number | null
  pr: PullRequest | null
}

declare module 'claude-code' {
  interface PluginState {
    'ship-bar': { repo: Repo | null }
  }
}
