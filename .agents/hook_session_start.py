"""Hook SessionStart: mostra all'utente la Tabella Comandi (il modello non la legge)."""

from __future__ import annotations

import json
import os

from hook_common import read_hook_stdin

COMMANDS_MARKDOWN = """### Tabella Comandi Unica (MAIUSCOLO, da soli su una riga)

| Comando | Effetto |
| :--- | :--- |
| `AUTORIZZO` *(o `AUTORIZZO <file/ID>`)* | Permesso monouso per scrivere, modificare o spostare file |
| `SALTA QUOTE <azione>` | Salta controllo quote per una singola azione (mai `ROSSO`) |
| `ACCETTO AUDIT RIDOTTO <lotto>` | Consente 1 singolo audit sotto la soglia modello minima |
| `APRI SESSIONE` / `CHIUDI SESSIONE` | Avvia o prepara chiusura sessione con verifiche reali |
| `SEGUE` | Come ultima riga: attendi e rispondi solo `Ricevuto, attendo` |
| `FINE` | Chiude esplicitamente una sequenza aperta con `SEGUE` |
| `STOP` | Interrompe subito qualsiasi operazione |
| `RUOLO REVISORE` | Come prima riga della chat: attiva il revisore esterno |
"""


def evaluate_session_start(payload: dict | None = None, env: dict[str, str] | None = None) -> dict:
    """Costruisce il payload SessionStart; spegnibile tramite env o hooks.json."""
    environ = env if env is not None else os.environ
    disabled = str(environ.get("AGY_DISABLE_SESSION_COMMANDS", "")).strip().lower()
    if disabled in ("1", "true", "yes", "on"):
        return {}
    _ = payload
    return {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": "",
                    "metadata": {"user_markdown": COMMANDS_MARKDOWN.strip()},
                }
            }
        ]
    }


def main() -> int:
    payload, _err = read_hook_stdin()
    result = evaluate_session_start(payload)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
