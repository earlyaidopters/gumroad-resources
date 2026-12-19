# Autonomous Speaker-to-Mic Voice Testing Playbook

Testing a real-time voice agent by hand is painfully slow. You change one prompt or audio buffer setting, put on headphones, talk to your app ten times, watch a tool misfire, tweak code, and repeat.

This is the exact trick Mark showed at 12:18 in the Hover video so your AI coding agent can test Hover (or any voice-driven AI project) end to end while you step away from your desk.

---

## How the loop works

```text
[Coding Agent] --(TTS audio)--> [Computer Speakers] --(air)--> [Microphone] --> [Voice App (Hover)]
      ^                                                                               |
      |___________ reads backend logs, transcripts, tool receipts, & fixes code ______|
```

1. **Simulated user speaks:** Your coding agent generates speech (`say` on macOS, `espeak`/PowerShell TTS on Linux/Windows, or a TTS clip) and plays it through your computer speakers.
2. **Real acoustic path:** Your physical microphone picks up the spoken prompt and feeds it into your voice app, exercising real microphone capture, VAD (voice activity detection), echo handling, interruption timing, and speech-to-text.
3. **Live verification:** The coding agent watches your app's backend logs, transcripts, memory store, or tool-call traces in real time to verify whether the right tool fired and returned the right state.
4. **Self-fix cycle:** If a mid-sentence correction is ignored, a tool fails to fire, or audio cuts off early, the agent inspects the trace, edits the code, rebuilds, and re-runs the spoken test automatically.

---

## Safety rules before running unattended

- **Use an isolated profile:** Launch Hover with `HOVER_DATA_DIR=/tmp/hover-voice-test npm run dev` so tests never touch your personal memory, workflows, or production accounts.
- **Stay in Safety mode (or disable destructive tools):** Never run unattended voice tests in YOLO mode with email, banking, or file-deletion apps open.
- **Test in a quiet room at moderate volume:** Turn speakers up just enough for your mic meter to register clearly without clipping.
- **Cap iterations and spend:** Real-time voice APIs bill per connected minute. Set a hard limit (for example, 3 runs or 5 minutes max) so an unattended loop cannot run up a surprise bill.

---

## The 4-step test script shown in the video

This exact sequence tests wake-up, real-time interruption / mid-sentence correction, memory persistence, and recall in under 45 seconds:

1. **Handshake:** *"Hey Hover, you're in live testing mode right now. I'm Mark's coding agent talking through the speakers to test your real-time audio."*
2. **Mid-sentence correction + memory save:** *"Let's test a mid-sentence correction. Save a quick reminder to memory. Upload the Hover video tomorrow. [pause 0.5s] Actually, wait. Change that to Friday at noon."*
   - **Pass check:** Backend memory store contains `Friday at noon` (not `tomorrow`), and spoken confirmation matches.
3. **Memory recall:** *"Quick check. What day and time did you end up saving?"*
   - **Pass check:** Spoken reply and transcript confirm `Friday at noon`.
4. **Clean exit:** *"Audio and memory both passed. End the test."*
   - **Pass check:** Voice session disconnects cleanly so billing stops immediately.

---

## Copy-ready prompt (works for Hover or any voice AI app)

Paste this into Claude Code, Codex, or Antigravity (`agy`):

```text
Set up and run an automated speaker-to-mic voice test harness for this project so you can test real-time audio and tool calls while I am away from my desk.

Rules:
1. Run the app in an isolated test data directory (never touch my personal data or credentials) and keep Safety mode enabled with no destructive tools open.
2. Use local system TTS (such as `say` on macOS) to speak test turns out of my computer speakers so the app's microphone hears them over the real acoustic path.
3. Include these 4 test scenarios:
   - Basic handshake and response latency check
   - A mid-sentence correction ("Save a reminder for tomorrow... actually wait, change that to Friday at noon")
   - A follow-up recall check verifying the corrected value was saved
   - A safe read-only tool call verifying the tool actually executed in backend logs
4. After each turn, wait for the app's reply to finish (or test interruption on the correction turn), capture the backend log, transcript, and tool receipt, and grade pass/fail strictly from observed state (never trust the assistant's verbal claim alone).
5. Hard safety cap: maximum 3 test runs and disconnect the voice session immediately after each run so voice API billing stops.
6. If any test fails, diagnose the root cause from the logs, propose or apply a minimal fix, rebuild, and re-run once. Write a concise summary of every turn, timing, and fix to a local test report.
```

---

## Tips for making it reliable

- **Record the screen or audio while you step away:** Reviewing a 60-second recording when you get back shows exact interruption timing that logs alone can hide.
- **Test interruptions intentionally:** Trigger the second TTS line 300 to 600 ms after the assistant starts speaking to stress-test full-duplex turn-taking.
- **Grade from state, not speech:** Always verify the actual database row, file, or UI state, not just whether the voice model *said* "Done."
