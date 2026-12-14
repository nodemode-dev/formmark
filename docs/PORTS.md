# Ports

FormMark's own ports, and the check that no other Form app uses them. The family's rule: no two Form apps share a port.

| What | Port | Where it is set |
| --- | --- | --- |
| Window (Vite dev server) | 5430 | `frontend/vite.config.ts` `FRONTEND_PORT`, `strictPort`, `server.host` false |
| Window preview | 5431 | the same file, `FRONTEND_PORT + 1` |
| Engine | 8430 | `backend/app/core/config.py`, `FORMMARK_PORT` moves it |

## The check, 2026-12-13

- FormPortal's catalogue (`catalog/apps/*.json`, 45 apps on `main`): no app names 5430, 5431 or 8430. The nearest are FormBlocks (5410, 8410), FormAvatar (8420) and FormAT (5490, 5491, 8490).
- The live code of FormPath, FormDesign, FormTxt, FormWeb, FormDeck, FormTools, FormVis and FormPortal: none of the three numbers is used as a port (two unrelated hits: CMap character codes in FormPath and a sample value in a FormWeb section).
- The template's own ports were not kept: 6280 and 6281 were the template's, and 8280 is FormPublisher's engine.

Ports of outside programs FormMark may talk to (Ollama 11434, ComfyUI 8188, LM Studio 1234) are not FormMark's own and are not listed here.

When a port ever moves, change every place the family playbook lists: the engine default and its env default, Vite `server.port`, Tauri `build.devUrl`, CORS and origin lists, window-origin guards, the boot scripts, CI, `.env` examples, the shipped MCP configs, agent setup code, skills and docs, tests that name the port, the CHANGELOG and FormPortal's catalogue entry.
