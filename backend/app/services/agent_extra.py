"""The agent programs FormMark lists beyond the shared finder's own table, added to it at run time so the finder file
stays the family's copy, unchanged and hash-checked. Loaded by app/services/agent_programs.py and by setup/agents.py."""

TITLES = {"claude": "Claude Code", "codex": "Codex", "cursor": "Cursor", "antigravity": "Antigravity", "grok": "Grok Build", "opencode": "OpenCode", "ollama": "Ollama"}
KINDS = ("claude", "codex", "cursor", "antigravity", "grok", "opencode", "ollama")


def register(lookup) -> None:
    lookup.register("opencode", "OpenCode", ("opencode",), setting="opencodeBin", install="curl -fsSL https://opencode.ai/install | bash",
                    install_windows="npm install -g opencode-ai", home=(".opencode/bin",), windows=("home:.opencode/bin",))
    lookup.register("ollama", "Ollama", ("ollama",), setting="ollamaBin", install="curl -fsSL https://ollama.com/install.sh | sh",
                    install_windows="irm https://ollama.com/install.ps1 | iex", windows=("local:Programs/Ollama",),
                    mac_files=("Ollama.app/Contents/Resources/ollama",))
    lookup.PROGRAMS["grok"]["title"] = TITLES["grok"]
