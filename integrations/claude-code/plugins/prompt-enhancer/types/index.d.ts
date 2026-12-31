export type Enhanced = string | null

declare module 'claude-code' {
  interface PluginState {
    'prompt-enhancer': { isBusy: boolean; result: Enhanced }
  }
}
