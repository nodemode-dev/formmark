# Security policy

## Supported versions

Security fixes go into the newest release. Please update before reporting, and check whether the problem is still there.

| Version | Supported |
| --- | --- |
| 0.1.x (latest release) | Yes |
| Anything older | No |

## Reporting a vulnerability

**Do not open a public issue for a security problem.** Use GitHub's private reporting instead: on the repository's **Security** tab, choose **Report a vulnerability**. Include what you found, the steps to reproduce it, the version and platform, and what an attacker could do with it.

You can expect an acknowledgement within a week. We will keep you informed while it is fixed and credit you in the release notes, unless you would rather not be named.

## What counts

FormMark runs on your own computer, so what matters most are the ways something outside it could get in:

- **The engine** binds to 127.0.0.1 (port 8440 from source) and asks every request that changes something for the window's key. Anything that makes it reachable from another computer, or lets a web page you visit call it, is a vulnerability.
- **Agents**: the MCP server (`./formmark mcp`) and the command line (`./formmark cli`) doing anything a command's description and its read-only mark do not allow.
- **The agent dock**: its terminal and agent tabs. A tab's key reaching anything but the MCP server, a key outliving its tab, or the window's own key reaching a program's environment or command line.
- **Files**: reading the engine's saved notes in a way that crashes the engine, exhausts memory or writes outside its data folder.
- **Provider keys**: a key reaching a log, a project file, a URL, a child program's environment or any address but its own provider's; a key kept in plain text; the encrypted keys file readable by anyone but you, or its key kept beside it. Keys go to the system keychain first, and only where none answers to the AES-GCM file (0600) whose key lives in your config folder, or on Android is wrapped by the Android Keystore.
- **Android**: another app reaching the engine through the engine provider without the same signing key, a shared file read from anything but a `content:` address, or a shared file copied without its size cap.

Bugs that need someone to already control your computer, or to run a modified build, are ordinary bugs: please open an issue for those.

## What FormMark sends over the network

Nothing. FormMark has no account, no telemetry and no update check. When an agent program in the dock is missing, the dock shows the line that installs it; FormMark never runs that line. A program you start in a tab talks to its own service as it does anywhere. The Assistant and List Models, when you use them, talk to the language model provider you chose in Preferences, Providers, and to nothing else. Any other request from FormMark itself to an address but 127.0.0.1 is a vulnerability.
