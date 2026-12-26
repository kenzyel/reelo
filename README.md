<div align="center">

  <h1>🎬 Reelo</h1>
  <p><strong>One workspace. From raw footage to short-form stories.</strong></p>
  <p>A local-first AI video workspace for clipping, editing, and creating product ads.</p>

  <p>
    <code>v0.1.0</code> &nbsp;·&nbsp;
    <code>Windows Desktop</code> &nbsp;·&nbsp;
    <code>Electron + Next.js</code> &nbsp;·&nbsp;
    <code>Python + Remotion</code>
  </p>

  <p><a href="#workspaces">Workspaces</a> · <a href="#gallery">Gallery</a> · <a href="#getting-started">Getting started</a> · <a href="#architecture">Architecture</a></p>

  <img src="docs/screenshots/studio.jpg" alt="Reelo Studio editing workspace, with 9:16 preview, transcript and subtitle inspector" width="100%" />

</div>

## What is Reelo?

Reelo combines AI-assisted short-form video editing, a vertical-video studio, and affiliate ad creation in one desktop application.

The local-first architecture keeps the workspace and project data on your machine by default. Its Python engine coordinates media processing and AI workflows, while the Remotion layer composes the visual output. Supported external AI services can be configured separately when needed.

## Workspaces

| Workspace | Highlights |
| :--- | :--- |
| **AI Clipper** | Import authorized source video, identify candidate clips, configure campaign briefs, transcribe speech, score selections, and reframe for 9:16. |
| **Reelo Studio** | Transcript-based editing, vertical preview, subtitle presets, kinetic graphics, overlay controls, audio mixing, compliance review, and MP4 export. |
| **Affiliate Ad Lab** | Organize product information and reference photos, analyze reviews, generate hook/script ideas, plan storyboards, and produce video drafts with voiceover. |
| **Brand & Aset** | Keep brand profiles, visual assets, and media resources organized. |
| **Engine & Queue** | Configure local or supported external providers, check environment availability, and monitor processing jobs. |
| **Dashboard** | Manage projects, review local storage, and see engine status in one place. |

> [!NOTE]
> Some workflows need optional model downloads, FFmpeg, provider credentials, or compatible hardware. Reelo includes an editing and orchestration workspace; actual output quality and performance depend on the configured backend.

## Gallery

Real screenshots of the current frontend build connected to a clean, isolated Reelo engine. No personal media, credentials, or projects are shown.

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/dashboard.jpg" alt="Reelo dashboard with project counters and local engine status" width="100%" /><br /><strong>Workspace Dashboard</strong><br /><sub>Projects · storage · engine status</sub></td>
    <td width="50%"><img src="docs/screenshots/clipper.jpg" alt="AI Clipper page with clip settings and auto-reframe controls" width="100%" /><br /><strong>AI Clipper</strong><br /><sub>Clip discovery · reframing · subtitle options</sub></td>
  </tr>
  <tr>
    <td colspan="2"><img src="docs/screenshots/affiliate.jpg" alt="Affiliate Ad Lab's product, reference photo and review mining workflow" width="100%" /><br /><strong>Affiliate Ad Lab</strong><br /><sub>Product grounding · hook and script · storyboard pipeline</sub></td>
  </tr>
</table>

## Getting started

### Requirements

- Node.js with npm
- Python 3.11 or newer
- FFmpeg available on the system path for video processing
- Windows desktop development environment
- Optional: compatible GPU, local models, and credentials for whichever external AI services you choose

### Clone and install

```powershell
git clone https://github.com/kenzyel/reelo.git
cd reelo
npm ci
python -m venv services/engine/.venv
.\services\engine\.venv\Scripts\python.exe -m pip install -e "services/engine[dev]"
```

Access to this private repository must already be authorized.

### Run the desktop application

```powershell
npm run build:web
npm run dev
```

For separate web and local-engine development, run these commands in two terminals:

```powershell
npm run dev:engine
npm run dev:web
```

The local engine normally listens on `127.0.0.1:8765`; the development web app uses port 3000. The Electron desktop shell manages its local services when launched.

### Build and test

```powershell
npm run build:web
npm run build:desktop
npm test
```

**Snapshot verification:** production web build and desktop TypeScript build passed, along with 46 JavaScript/TypeScript tests and 99 Python engine tests (**145 tests total**). Packaging a Windows installer is a separate step using `npm run build:exe`.

## Architecture

```text
                 REELO DESKTOP
  ┌──────────────────────────────────────┐
  │ Electron shell · local service host  │
  └──────────────────┬───────────────────┘
                     │
  ┌──────────────────▼───────────────────┐
  │ Next.js / React interface           │
  │ Clipper · Studio · Affiliate Lab    │
  └──────────────────┬───────────────────┘
                     │ HTTP / JSON
  ┌──────────────────▼───────────────────┐
  │ Python / FastAPI local engine       │
  │ SQLite · job queue · media pipeline  │
  └───────────────┬─────────────┬────────┘
                  │             │
          AI / media tools     Remotion
                              Video composition
```

| Repository path | Responsibility |
| :--- | :--- |
| `apps/web` | Next.js frontend and workspaces |
| `apps/desktop` | Electron application, static server, engine sidecar |
| `services/engine` | FastAPI engine, project storage, media processing, AI integrations, and tests |
| `packages/remotion` | Video composition, subtitles, overlays, kinetic graphics, and renderer |
| `docs/screenshots` | Screenshots of the current build |

## Privacy and media rights

Reelo stores project data locally. This source snapshot intentionally excludes API keys, vault keys, cookies, application databases, user media, model files, build output, and installer binaries. Cloud integrations are optional and require separate configuration.

Use only media that you own or have permission to process and publish. Review generated content and product claims before distribution.

## License

This is the current private development snapshot of Reelo. No public license for the application has been declared; third-party dependencies retain their respective licenses.

<div align="center">
  <sub>Built by <a href="https://github.com/kenzyel">kenzyel</a> · Reelo v0.1.0</sub>
</div>

