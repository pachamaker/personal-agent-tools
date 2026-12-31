export type Verdict = 'Strong' | 'Mixed' | 'Weak'
export type Flaw = { issue: string; fix: string }
export type Review = { verdict: Verdict; summary: string; strengths: string[]; flaws: Flaw[] }
export type PickedModel = 'session' | 'opus' | 'sonnet' | 'haiku'
export type Status = 'idle' | 'running' | 'error'

declare module 'claude-code' {
  interface PluginState {
    'self-critique': {
      review: Review | null
      status: Status
      error: string
      auto: boolean
      model: PickedModel
    }
  }
}
