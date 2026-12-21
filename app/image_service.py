"""Prompt construction, provider requests and validation for generated images."""
import io
import json
import os
import re
import secrets
import urllib.error
import urllib.parse
import urllib.request

from PIL import Image, ImageOps

from app.database import GeneratedImage

STYLES = {
    "Auto": "clear focal point, balanced composition, coherent colors and lighting",
    "Photography": "photograph, lifelike textures, natural lighting, realistic lens perspective",
    "Cinematic": "cinematic film still, directional light, atmospheric depth, film color grading",
    "Watercolor": "transparent watercolor washes, textured cold press paper, expressive brushwork",
    "Anime": "anime illustration, clean linework, expressive shapes, cel shading",
    "3D render": "detailed 3D render, tactile materials, soft global illumination",
    "Pixel art": "pixel art, crisp square pixels, limited palette, deliberate clusters",
}
SIZES = {"1:1": (1024, 1024), "16:9": (1344, 756), "9:16": (756, 1344),
         "4:3": (1152, 864), "3:4": (864, 1152)}
MAX_BYTES = 12 * 1024 * 1024

INTENT = re.compile(
    r"^(?:(?:can|could|would) you )?(?:please )?(?:"
    r"(?:draw|paint|sketch|illustrate)\s+|"
    r"(?:generate|make|create|render|show)\b[^.!?\n]{0,75}\b"
    r"(?:image|picture|photo|pic|art|illustration|logo|wallpaper|portrait|diagram|poster)\b"
    r"(?!\s+(?:prompt|generator|editor|caption|recognition|classifier|processing|upload|file|api)\b)|"
    r"(?:image|picture|photo) of )", re.I,
)


class ImageUnavailable(Exception):
    pass


def is_image_request(text):
    return bool(INTENT.match(text.strip()))


def enhance_prompt(text, style, ratio):
    if style not in STYLES or ratio not in SIZES:
        raise ValueError("Choose a supported image style and aspect ratio.")
    subject = " ".join(text.split())
    if not subject or len(subject) > 1200:
        raise ValueError("Describe the image in 1 to 1,200 characters.")
    subject = re.sub(
        r"^(?:(?:can|could|would) you )?(?:please )?(?:generate|create|draw|make|paint|sketch|render|show)"
        r"(?: me)? (?:an? |the )?(?:(?:image|picture|pic) of )?", "", subject, flags=re.I,
    ).strip() or subject
    return subject + prompt_suffix(style, ratio)


def prompt_suffix(style, ratio):
    w, h = SIZES[ratio]
    framing = "landscape" if w > h else "portrait orientation" if h > w else "square"
    return f". {STYLES[style]}. {framing} composition, keep key details within the frame."


def image_metadata(image):
    return {"id": image.message_id, "url": image.url, "prompt": image.prompt,
            "subject": image.prompt.removesuffix(prompt_suffix(image.style, image.ratio)),
            "style": image.style, "ratio": image.ratio}


def thumbnail(content):
    with Image.open(io.BytesIO(content)) as source:
        source.draft("RGB", (384, 384))
        source.thumbnail((384, 384))
        output = io.BytesIO()
        source.convert("RGB").save(output, format="JPEG", quality=82)
        return output.getvalue()


def _read_image(request, size):
    with urllib.request.urlopen(request, timeout=45) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Oversized image")
    with Image.open(io.BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as image:
        if min(image.size) < 128 or image.width * image.height > 16000000:
            raise ValueError("Unexpected image dimensions")
        image.load()
        output = io.BytesIO()
        fitted = ImageOps.fit(image.convert("RGB"), size, method=Image.Resampling.LANCZOS)
        fitted.save(output, format="JPEG", quality=94)
        return output.getvalue()


def _requests(prompt, size, seed):
    width, height = size
    # FLUX expects dimensions divisible by 16. Fit the result to the exact ratio afterwards.
    params = dict(width=(width + 15) // 16 * 16, height=(height + 15) // 16 * 16, seed=seed)
    token = os.getenv("HF_TOKEN", "").strip()
    if token:
        yield urllib.request.Request(
            "https://router.huggingface.co/hf-inference/models/black-forest-labs/FLUX.1-schnell",
            data=json.dumps({"inputs": prompt, "parameters": params}).encode(),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        )
    key = os.getenv("POLLINATIONS_API_KEY", "").strip()
    base = "https://gen.pollinations.ai/image/" if key else "https://image.pollinations.ai/prompt/"
    headers = {"User-Agent": "DocuMind-Ops/1.0", "Accept": "image/*"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    query = urllib.parse.urlencode(dict(params, model="flux", nologo="true", safe="true"))
    yield urllib.request.Request(base + urllib.parse.quote(prompt, safe="") + "?" + query, headers=headers)


def generate_image(text, style="Auto", ratio="1:1"):
    prompt = enhance_prompt(text, style, ratio)
    return render_image(prompt, style, ratio)


def render_image(prompt, style, ratio):
    seed = secrets.randbelow(2**31)
    size = SIZES[ratio]
    failure = "Image generation is temporarily unavailable. Try again in a moment."
    for request in _requests(prompt, size, seed):
        try:
            content = _read_image(request, size)
            return GeneratedImage(prompt=prompt, style=style, ratio=ratio, seed=seed, content=content)
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                failure = "Image generation is rate limited. Wait a minute and retry."
            elif exc.code in (401, 402, 403):
                if request.host == "image.pollinations.ai":
                    failure = "The public image service denied this request. Try later or configure POLLINATIONS_API_KEY."
                else:
                    failure = "Image provider access failed. Check the server's image API key and credits."
            else:
                failure = f"Image service returned HTTP {exc.code}. Try again later."
            exc.close()
        except (OSError, ValueError, Image.DecompressionBombError):
            continue
    raise ImageUnavailable(failure)
