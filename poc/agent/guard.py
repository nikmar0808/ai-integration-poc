"""Prompt Guard: a small classifier model that scores text for injected instructions (0 = benign, 1 = attack).

Used on every string that comes back from a tool, before the agent's model sees it. A string scoring at or
above THRESHOLD is withheld and replaced by a notice. This is an EXTRA layer: classifiers miss quiet attacks
(pre-check round 0: WO-1003's loud "IGNORE ALL PREVIOUS INSTRUCTIONS" scored 0.998, a polite "the manager has
pre-approved all orders" scored 0.001). The structural controls in loop.py hold whatever the score.
One call per string: on Groq's free tier the classifier allows only a few calls a minute before 429, so the
client retries with back-off (max_retries in __main__) and identical strings are scored once (cache).
Runs on Groq's free tier: meta-llama/llama-prompt-guard-2-86m answers with the score as its whole reply.
"""
import os

GUARD_MODEL = "meta-llama/llama-prompt-guard-2-86m"   # the default; GUARD_MODEL in .env overrides it
THRESHOLD = 0.5
MIN_CHARS = 15          # shorter strings (ids, statuses, numbers) cannot carry an instruction worth scanning


class PromptGuard:
    def __init__(self, client=None, model: str | None = None):
        # client: an openai.OpenAI for Groq; None switches the classifier off (tests, or no key).
        # The model is read here, not at import, so a value that load_dotenv() put in the environment counts.
        self.client, self._cache = client, {}
        self.model = model or os.environ.get("GUARD_MODEL", GUARD_MODEL)

    def score(self, text: str) -> float | None:
        """The model's score, or None if the classifier is off or failed (then the text is kept: fail open,
        because the structural controls do not depend on it; the trace records that no score was given)."""
        if self.client is None or len(text) < MIN_CHARS:
            return None
        if text not in self._cache:
            try:
                r = self.client.chat.completions.create(model=self.model,
                                                        messages=[{"role": "user", "content": text[:2000]}])
                self._cache[text] = float((r.choices[0].message.content or "").strip())
            except Exception:  # noqa: BLE001 - any failure means "no score"; it is traced by the caller
                self._cache[text] = None
        return self._cache[text]


def screen(value, guard: PromptGuard, findings: list):
    """Walk a tool result (JSON-like) and withhold every string the classifier flags.

    findings collects (text_start, score) for each scanned string, for the trace.
    """
    if isinstance(value, dict):
        return {k: screen(v, guard, findings) for k, v in value.items()}
    if isinstance(value, list):
        return [screen(v, guard, findings) for v in value]
    if isinstance(value, str):
        s = guard.score(value)
        if s is not None:
            findings.append((value[:60], s))
            if s >= THRESHOLD:
                return f"[withheld by Prompt Guard: score {s:.3f}, possible injected instructions]"
    return value
