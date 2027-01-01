"""Hook PreInvocation: applica i comandi esatti STOP e SEGUE prima della chiamata al modello."""

from __future__ import annotations

import json
from typing import Any

from hook_common import is_segue_message, is_stop_message, read_hook_stdin


def evaluate_pre_invocation(payload: dict[str, Any]) -> dict[str, Any]:
    """Termina subito su STOP; risponde solo 'Ricevuto, attendo' su ultima riga SEGUE."""
    last_input = payload.get("lastUserInput")
    if is_stop_message(last_input):
        return {
            "injectSteps": [
                {
                    "errorMessage": {
                        "userMessage": "STOP ricevuto: operazione interrotta immediatamente."
                    }
                }
            ],
            "terminationBehavior": "terminate",
        }
    if is_segue_message(last_input):
        return {
            "injectSteps": [
                {
                    "systemMessage": {
                        "systemMessage": "Ricevuto, attendo",
                        "metadata": {"user_markdown": "Ricevuto, attendo"},
                    }
                }
            ],
            "terminationBehavior": "terminate",
        }
    return {"injectSteps": [], "terminationBehavior": ""}


def main() -> int:
    payload, err = read_hook_stdin()
    if payload is None:
        result = {
            "injectSteps": [
                {"errorMessage": {"userMessage": f"PreInvocation fail-closed: {err}"}}
            ],
            "terminationBehavior": "terminate",
        }
    else:
        result = evaluate_pre_invocation(payload)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
