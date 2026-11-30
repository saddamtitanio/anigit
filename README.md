# Backtrack (AniGit)

Version control for Krita animations: a visual timeline of commits, comparison, branching, merging,
search, and sharing with a team — like Git for animators.

## Download the App (No Python Needed)

| Platform | Download | How to open |
| --- | --- | --- |
| **Windows** | [**Download Backtrack.exe**](https://github.com/saddamtitanio/anigit/releases/latest/download/Backtrack.exe) | Double-click `Backtrack.exe` (if SmartScreen appears: **More info → Run anyway**) |
| **macOS** | [**Download Backtrack-macOS.zip**](https://github.com/saddamtitanio/anigit/releases/latest/download/Backtrack-macOS.zip) | Unzip, then **Right-click `Backtrack.app` → Open** |
| **Linux** | [**Download Backtrack-Linux**](https://github.com/saddamtitanio/anigit/releases/latest/download/Backtrack-Linux) | Run `chmod +x Backtrack-Linux && ./Backtrack-Linux` |

*(You can also browse all downloads under [**Releases**](https://github.com/saddamtitanio/anigit/releases) in the right sidebar.)*

---

## Repository Layout

```
gui/       the desktop app animators use
backend/   local backend: .kra files, history, merge
server/    shared remote: accounts, files, branches
docs/      feature lists for frontend, backend, AI search, and server
```

- [Frontend features](docs/frontend-features.md)
- [Backend features](docs/backend-features.md)
- [AI features](docs/ai-features.md)
- [Server features](docs/server-features.md) and [server setup](server/README.md)
- [Accessibility requirements](docs/accessibility.md) (applies to the frontend)
