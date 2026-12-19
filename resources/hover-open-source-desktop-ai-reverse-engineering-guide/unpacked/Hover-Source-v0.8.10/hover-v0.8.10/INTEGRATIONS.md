<a href="README.md">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/hover-dark.svg">
    <img src="docs/img/hover-light.svg" width="126" alt="Hover home">
  </picture>
</a>

# Connecting other apps

Start with one model for desktop and code requests. Add a voice service if you want to talk. A separate Google AI Studio key lets Decision 2 help choose controls. Changing your model or voice keeps your control mode intact.

![Three ways to connect Hover. Use a subscription through a CLI, add a hosted API key or connect a local model.](docs/img/connections-map.svg)

**Connecting a coding agent?** [Set up the MCP bridge](#connect-an-mcp-client). Only you can approve desktop actions in Hover. A connected client cannot change modes or answer its own approval request, even in YOLO mode.

[Setup](README.md) · [Read-only Python client](examples/read_status.py) · [Running the checks](TESTING.md) · [Security policy](SECURITY.md)

## Pick a configuration

<p align="center">
  <img src="docs/img/connections.png" alt="Hover Connections view showing Execution model, ChatGPT and Claude subscriptions, and Connection policy." width="88%">
</p>

| Goal | Model | Target selection | Voice | Other services |
| --- | --- | --- | --- | --- |
| Use an existing subscription | ChatGPT via Codex or Claude via Claude Code | Model, or Decision 2 with a Google key | Text only, Fish Audio Live 3, Fish Realtime, Gemini Live 1, Gemini Live Duplex 1 or Gemini 4 Live | Optional |
| Keep model requests on this computer | Local with **Device only** | Local model | Text only | Offline memory and local tools |
| Keep planning local and use Google for controls | Local with **Device only** off | Decision 2 | Any configured voice | Optional |
| Use a hosted endpoint | OpenAI API, Anthropic API, Gemini or a compatible HTTPS server | Model or Decision 2 | Any configured voice | Optional |
| Collect a public dataset without desktop input | Any online configuration | Direct Research tab or automatic routing | Optional | Firecrawl in the Research tab |
| Connect a read-only monitor | Any | Unused | Unused | Local bridge with both optional scopes off. The stop tool remains available. |

Use a trusted server for local models. A loopback connection only controls where this app sends requests. A server can have its own cloud forwarding, model downloads and logging.

### Switch accounts without moving secrets

Open **Connections > Execution**. Use the CLI default if you already have a subscription. Use **+** to create a separately named profile for another account. ChatGPT and Claude maintain their own sign-ins. Use the provider's own CLI to manage or revoke a session.

Test the draft and save. A failed connection test leaves the saved model unchanged. A stale draft must be refreshed if another window saves first. Finish an active run or voice session before switching. Switching models does not move API keys, switch the speech provider or delete local memory.

If a direct API key returns HTTP 401, check that service's credential and account access. A working Claude subscription and an Anthropic API key are separate credentials. The same distinction applies to ChatGPT and the OpenAI API.

### Check which service ran

The model button in the widget shows the selected model and whether it uses an API, CLI or local server. The response and **Session > History** show the route for a typed request. A direct launch can use the operating system alone. For multi-step tasks with Decision 2 enabled, Hover asks Google to evaluate the next action as the observed state changes. The daily Decision 2 budget applies. Model selection and authorization stay separate.

On a Mac, sign in to X in the browser and enable desktop control before using Grok. Hover submits the search once, then checks up to three public post links. The request uses your X browser session. Decision 2 receives the task and progress counts for this workflow. A request for an explanation or comparison can also send redacted public excerpts to the execution model. No paid X API integration is required.

If Best Buy Canada declines the live store view and Firecrawl is connected, Hover sends the product search term to Firecrawl Search. This can use Firecrawl credits. Hover filters the results to product links on Best Buy Canada. When Decision 2 is enabled it can rank returned titles. Research labels these as snippets. There is no checkout or further access to the refused page.

### Keep your model while changing voice

A voice session uses a separate connection. For example, select ChatGPT as the model, then choose Gemini Live 1 under the microphone on **Session**. A voice tool that requests desktop work goes through the same native policy and current desktop mode as a typed task. Choosing the Gemini model alone has no effect on your microphone or current voice choice.

| Voice service | Media | Local actions |
| --- | --- | --- |
| Fish Audio Realtime | Native Fish Realtime socket, English audio. The Fish key stays in the native process. Connected time is billable. | Six shared tools plus image generation, console navigation and local Studio adjustments. |
| Fish Audio Live 3 | The Agent SDK publishes the selected audio track over WebRTC. | Six shared client tools. Use a private agent with recording off. |
| Gemini Live 1 | Bidirectional audio over a native Google connection. | Six shared tools plus console and Studio controls. Tool results are blocking. |
| Gemini Live Duplex 1 | Live Interactions audio over WebRTC or streaming WebSocket. The session is billed even while muted. | Six asynchronous tools. Mute leaves the connection open. End the call to disconnect. |
| Gemini 4 Live | Classic bidirectional audio. | Same local tools as Gemini Live 1. |
| Text only | No voice connection. | Use the typed composer or a paired client. |

The shared tools can request a desktop task, stop one, ask about the screen, research public pages, save a fact and recall facts. None can approve an action. The Google key stays in the native process. The Duplex session requests no provider storage and starts without a video stream. A screen request can still send context to a configured model according to your desktop settings. Voice transcripts, cloud account billing and local action history are separate from each other.

The transcript renders native tool results separately from model text. A new voice connection resets its count and keeps earlier turns under **Earlier calls**. Use **Activity** to inspect the individual steps of a desktop task. An answer, a preview and a verified click have different meanings. If a reply is silent, check the transcript before trying the same action again.

For protocol details see [Google Live](https://aistudio.google.com/docs/live-api), [Duplex](https://aistudio.google.com/docs/live-api/duplex) and [tool behavior](https://aistudio.google.com/docs/live-api/tools#async-function-calling).

### Connect a model server

Use a preset or enter the API base and model. **List models** reads the server's directory when available. The app understands a root address, an API base and full request addresses ending in a known operation. A bare server root gets `/v1` except with native Ollama.

| Provider format | Generation relative to base | Model listing | Image input when enabled |
| --- | --- | --- | --- |
| Chat Completions | `/chat/completions` | `/models` | Inline image URL |
| OpenAI Responses | `/responses` | `/models` | Input image |
| Anthropic Messages | `/messages` | `/models` | Base64 image source |
| Ollama native | `/api/chat` | `/api/tags` | Image array |

Try `http://127.0.0.1:11434` for native Ollama or `http://127.0.0.1:1234/v1` for an LM Studio chat endpoint. The model must already be installed. Use a vision-capable model before enabling images. For a remote server use HTTPS. Save a key after selecting the intended API base, or bind `COMPATIBLE_API_KEY` with `COMPATIBLE_BASE_URL`. Changing the server or API path does not transfer its saved key.

A successful connection check proves a short text exchange. To check tool compatibility, choose **Safety** with a harmless visible button and request `Click Preview`. A model can support chat and still fail to return a valid structured action. Check the Activity view before enabling YOLO.

## Connect Gmail and Calendar

Install the [Google Workspace CLI](https://github.com/googleworkspace/cli) (`gws`). In Hover, open **Console > Connections > Integrations**, turn on **Enable Google Workspace** and click **Save settings**. Select **Sign in with Google** to grant read access to Gmail and Calendar.

<p align="center">
  <img src="docs/img/google-workspace.png" width="760" alt="Memory and Workspace with Enable Google Workspace on and the Sign in with Google button beneath it.">
</p>

If the button is missing, check the message under the switch. Hover hides it when the CLI is missing, Workspace is disabled or you’re already signed in. For Antigravity, [sign in through its CLI](#connect-the-antigravity-cli).

## Connect an MCP client

1. Put the app in its final location. Open **Connections > Integrations**. For a read-only first check, uncheck **Desktop requests** (checked by default) and leave **Public web research** off, then choose **Start bridge**.
2. Choose **Connect an MCP client**. Copy only the entry needed for your client. Preserve existing configuration and keep all session tokens out of it.
3. Reload the client, review its request to connect, then call `status`. The tool list reflects the scopes the bridge offers. Status also accounts for missing service credentials, disabled screen context and Device only.
4. To change permissions, stop the bridge, change the switches and start it again. Reconnect clients to pick up the new permissions and session. An old session cannot approve a pending action.

| Client | Copy format | Where it goes |
| --- | --- | --- |
| [Google Antigravity](#connect-the-antigravity-cli) | Antigravity CLI command | Run the copied command in your terminal, then restart `agy`. |
| Codex | Codex TOML | Merge the `mcp_servers.reflexdesk` table into the active profile's `config.toml`. |
| Claude Code | Desktop client JSON | Merge the `reflexdesk` entry under `mcpServers` in the project's `.mcp.json`. Review project approval in the client. |
| Other desktop clients using `mcpServers` | Desktop client JSON | Merge the entry into the client's MCP settings. |
| VS Code | VS Code JSON | Merge the entry under `servers` in the MCP configuration. |
| A client with separate command and argument boxes | Executable path | Paste the absolute path as the command and add the single argument `mcp`. |

The generated configuration includes a local executable path. Keep that machine-specific configuration private. Use the shipped stdio relay for clients that cannot rotate a bearer token. The relay reads the private descriptor at startup.

### Connect the Antigravity CLI

You give the prompt to Antigravity. It calls Hover’s tools over the local MCP bridge. Your Google sign-in stays with Antigravity. Hover still uses the model selected in **Connections > Execution** for its own tasks.

1. Install the [Antigravity CLI](https://antigravity.google/docs/install/?tab=cli). In a terminal, run `agy login` and sign in with Google. If you’re already signed in, check with [`agy login --status`](https://antigravity.google/docs/cli/reference/).
2. In Hover, go to **Console > Connections > Integrations > Local bridge**. For a first check, turn off **Desktop requests**, leave **Public web research** off and click **Start bridge**.
3. Choose **Connect an MCP client**. Set **Format** to **Antigravity CLI command** and click **Copy**. Run the copied line in your terminal. Use the path Hover gives you, which depends on where you built or installed it.

<p align="center">
  <img src="docs/img/antigravity.png" width="490" alt="Connect an MCP client with Antigravity CLI command selected and the Copy button at the bottom right.">
</p>

For example, a Mac with Hover in Applications uses this command.

```sh
agy mcp add reflexdesk -- '/Applications/Hover.app/Contents/MacOS/reflexdesk' mcp
```

Run `agy mcp list` and look for `reflexdesk`, Hover’s server name. Start a new `agy` session and try this prompt.

> Use the reflexdesk status tool to tell me whether Hover is idle.

When Hover has no task running, expect `state: idle`. This check needs no Gemini API key. [Verification record V20](docs/VERIFICATION.md#records) covers a signed-in status call with desktop and web access off.

To allow desktop requests, stop the bridge, enable **Desktop requests**, start the bridge again and reconnect Antigravity. You approve each desktop action in Hover, even in YOLO mode.

### About subscription sign-ins

Codex and Claude modes run the vendor's own command line tool on your machine, one call at a time, with tools and file access switched off and a scrubbed environment. Hover does not read, copy or store those tools' credentials. Whether a subscription may be used for automated work is set by each vendor's terms, which change. If you are unsure, use an API key or a local model.

### Connect Claude Code in a private project scope

For a local registration in the current project, open the app, enable the bridge and use the executable path shown under Integrations. On macOS with the app in Applications, these commands register the stdio relay, check its status and leave the shared project file alone.

```sh
claude mcp add --scope local --transport stdio reflexdesk -- /Applications/Hover.app/Contents/MacOS/reflexdesk mcp
claude mcp get reflexdesk
```

For a JSON workflow, `claude mcp add-json --scope local` accepts the individual server entry from the desktop client JSON with `type` set to `stdio`. A shared project entry still requires review. Manage or remove the local registration with the same client and project scope.

### Check the connection from Python

With the bridge running, the example reads the server identity, available tools and current status. It cannot click, approve, query the web or read the screen. It uses the Python MCP SDK through `uv`. The first run may download dependencies.

```sh
uv run --no-project --python 3.12 examples/read_status.py /Applications/Hover.app
```

For a portable Windows build, point to the extracted program.

```powershell
uv run --no-project --python 3.12 examples/read_status.py ".\Hover.exe"
```

### Client requests

| Tool | Arguments | Result |
| --- | --- | --- |
| `status` | `{}` | State, mode, current permissions, local review and Device only flags |
| `stop` | `{}` | Stop acknowledgement and dismissal of any pending review |
| `run_desktop_task` | `{"goal":"Click Preview"}` | Status message and step count. Connected clients require local review in Safety and YOLO, even for a routine button. |
| `research_with_firecrawl` | `{"query_or_url":"https://example.com","mode":"extract","columns":"page title, purpose","limit":1}` | Public source rows, page count, mode, `truncated` and `untrusted` flags |

Research can spend Firecrawl credits. Valid client modes are `auto`, `search`, `scrape`, `extract` and `dataset`. The default page limit is three and the maximum is five. The response includes up to 100 rows with a 96,000 byte row budget. Treat every value as untrusted data. Review the selected table in Research for full exports.

Use an MCP SDK for Streamable HTTP. Read the current descriptor only from this user's private application data directory. POST to `http://127.0.0.1:<port>/mcp` with its bearer token and an appropriate MCP protocol version. The HTTP service rejects browser origins, redirects are unnecessary, and the Browser Guard code cannot authenticate an MCP client. Bind no public reverse proxy to this endpoint.

A denied tool or invalid argument returns JSON-RPC error `-32602`. Remove the invalid field or request the right permission locally. An accepted call that cannot finish can return `isError`. When the connection drops, check the app and its activity history before deciding whether to repeat the request. An action may already have happened.

### Voice and browser access

[Voice connections](#keep-your-model-while-changing-voice) have their own tools. Pairing an MCP client does not give it the microphone, the transcript or the full set of voice tools. Desktop approvals stay in the app.

For protected browser workflows, pair Browser Guard on the specific page. The extension watches hidden text, comments and dynamic changes. Re-pair after navigation or restarting the bridge. The extension can signal a stop. An ordinary desktop accessibility tree cannot see every hidden instruction.
