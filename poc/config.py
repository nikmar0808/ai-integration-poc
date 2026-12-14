"""Provider settings, read from a .env file so keys never go into code or git."""
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Provider:
    name: str
    base_url: str
    api_key: str
    model: str
    # Notional paid-tier prices in US dollars per million tokens. The free
    # tier costs nothing; logging what it WOULD cost is the habit clients want.
    usd_per_m_input: float
    usd_per_m_output: float


def load_dotenv(path: str = ".env") -> None:
    """Minimal .env reader: KEY=value lines, '#' comments. Existing env wins."""
    p = Path(path)
    if not p.exists():
        return
    # utf-8-sig also copes with the byte-order mark Windows editors may add.
    for line in p.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


def _provider(prefix: str, name: str) -> Provider | None:
    key = os.environ.get(f"{prefix}_API_KEY", "")
    if not key:
        return None  # provider not configured: skip it
    return Provider(
        name=name,
        base_url=os.environ[f"{prefix}_BASE_URL"],
        api_key=key,
        model=os.environ[f"{prefix}_MODEL"],
        usd_per_m_input=float(os.environ.get(f"{prefix}_USD_PER_M_INPUT") or "0"),
        usd_per_m_output=float(os.environ.get(f"{prefix}_USD_PER_M_OUTPUT") or "0"),
    )


def providers_in_order() -> list[Provider]:
    """Primary first, then fallback. Unconfigured providers are left out."""
    load_dotenv()
    found = [_provider("GROQ", "groq"), _provider("GEMINI", "gemini")]
    return [p for p in found if p is not None]
