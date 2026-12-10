import base64
import json
import os
import re
import urllib.parse
import urllib.request

IMAGE_INTENT_RE = re.compile(
    r"\b(generate|create|draw|make|sketch|paint|render)\b.*\b(image|picture|photo|pic|art|illustration|logo|wallpaper|portrait|diagram)\b"
    r"|\b(draw|sketch|paint)\s+(a|an|the|me)\b"
    r"|\b(image|picture|photo)\s+of\b",
    re.IGNORECASE,
)


def is_image_request(text: str) -> bool:
    return bool(IMAGE_INTENT_RE.search(text))


def _clean_image_prompt(text: str) -> str:
    cleaned = re.sub(
        r"^(please\s+)?(generate|create|draw|make|show|sketch|paint|render)(\s+me)?(\s+an?|\s+the)?\s+(image|picture|photo|pic|art|illustration|logo|wallpaper|portrait)?\s*(of\s+)?",
        "",
        text.strip(),
        flags=re.IGNORECASE,
    )
    return cleaned.strip() or text.strip()


def generate_image_markdown(user_text: str) -> str | None:
    """Generate an image via HF FLUX.1-schnell (if HF_TOKEN set) or Pollinations Flux, embedded as base64."""
    prompt = _clean_image_prompt(user_text)
    hf_token = os.getenv("HF_TOKEN")

    if hf_token:
        try:
            req = urllib.request.Request(
                "https://router.huggingface.co/hf-inference/models/black-forest-labs/FLUX.1-schnell",
                data=json.dumps({"inputs": prompt}).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {hf_token}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                img_bytes = resp.read()
            b64 = base64.b64encode(img_bytes).decode("ascii")
            return f"![{prompt}](data:image/jpeg;base64,{b64})"
        except Exception:
            pass

    try:
        encoded = urllib.parse.quote(prompt)
        url = f"https://image.pollinations.ai/prompt/{encoded}?model=flux&nologo=true"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=25) as resp:
            img_bytes = resp.read()
        b64 = base64.b64encode(img_bytes).decode("ascii")
        return f"![{prompt}](data:image/jpeg;base64,{b64})"
    except Exception:
        return None
