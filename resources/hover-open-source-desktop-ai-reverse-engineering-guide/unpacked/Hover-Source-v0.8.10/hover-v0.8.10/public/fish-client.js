import { AgentSession } from '@fishaudio/agent-client'
import { tools } from './voice-tools.js'
export { tools }
export async function startFish({ sessionToken, invoke, update, deviceId, microphone = true }) {
  const clientTools = Object.fromEntries(
    tools.map((name) => [
      name,
      async (args, { callId }) => {
        // The SDK may redeliver a call after reconnect. The native session
        // remembers the provider's ID and rejects any duplicate side effect.
        try {
          return await invoke(name, args, callId)
        } catch {
          return { error: 'The local tool stopped or needs attention in the desktop app.' }
        }
      },
    ]),
  )
  return AgentSession.start({
    sessionToken,
    clientTools,
    clientToolTimeoutMs: 90000,
    microphone,
    audio: deviceId ? { inputDeviceId: deviceId } : undefined,
    callbacks: {
      onModeChange: (mode) => update({ type: 'mode', mode }),
      // The SDK also fires onMessage for each final segment. Subscribe
      // to just one representation so an interrupted reply stays one line.
      onUserTranscript: ({ segmentId, text, final }) =>
        update({ type: 'text', role: 'user', segmentId, text, final }),
      onAgentResponseDelta: ({ segmentId, text }) =>
        update({ type: 'text', role: 'agent', segmentId, text, final: false }),
      onAgentResponse: ({ segmentId, text }) =>
        update({ type: 'text', role: 'agent', segmentId, text, final: true }),
      onDisconnect: ({ reason }) => update({ type: 'ended', reason }),
      onError: (e) => update({ type: 'error', message: e.code || 'Voice session unavailable' }),
      onStatusChange: (status) => update({ type: 'status', status }),
    },
  })
}
