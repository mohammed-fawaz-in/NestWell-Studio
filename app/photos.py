"""Real photos for the sample content.

These come from Pexels (free licence: commercial use ok, no attribution required, but credit
is in PHOTO_CREDITS.md anyway). They're downloaded once onto this machine, resized, and saved
in the uploads folder, so the site never hotlinks and works offline afterwards.

If a download fails the seed just keeps the drawn placeholder for that image.
"""
import os
import urllib.request

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

# pexels photo ids, grouped by room
PHOTOS = {
    "living": [7160605, 1571457, 30350512, 7340487, 6312357, 18470969],
    "kitchen": [19345426, 16056401, 10827396, 6283970, 10153052, 6283972, 14495889],
    "bedroom": [7031207, 19836807, 7214332, 12277301, 30688577, 31567419, 8251914],
    "office": [7014764, 8373803, 6000854],
}

CDN = "https://images.pexels.com/photos/{id}/pexels-photo-{id}.jpeg?auto=compress&cs=tinysrgb&w=1800"
MAX_SIDE = 1800


def filename(kind, pid):
    return f"photo-{kind}-{pid}.jpg"


def fetch_all(folder, log=print):
    """Download every photo we don't have yet. Returns how many files are available afterwards."""
    os.makedirs(folder, exist_ok=True)
    for kind, ids in PHOTOS.items():
        for pid in ids:
            path = os.path.join(folder, filename(kind, pid))
            if os.path.exists(path):
                continue
            try:
                req = urllib.request.Request(CDN.format(id=pid), headers={"User-Agent": "Mozilla/5.0 (interior-studio seed)"})
                with urllib.request.urlopen(req, timeout=25) as resp:
                    img = Image.open(resp)
                    img.load()
                img = ImageOps.exif_transpose(img).convert("RGB")
                img.thumbnail((MAX_SIDE, MAX_SIDE))
                img.save(path, "JPEG", quality=85, optimize=True, progressive=True)
                log(f"  got {kind} {pid}")
            except Exception as err:  # network, bad image, anything
                log(f"  skipped {kind} {pid} ({type(err).__name__})")
                if os.path.exists(path):
                    os.remove(path)
    return sum(len(available(folder, k)) for k in PHOTOS)


def available(folder, kind):
    names = [filename(kind, pid) for pid in PHOTOS.get(kind, [])]
    return [n for n in names if os.path.exists(os.path.join(folder, n))]


def pick(folder, kind, n):
    """Same n gives the same photo, so reruns are stable. None if nothing was downloaded."""
    files = available(folder, kind)
    return files[n % len(files)] if files else None


def make_before(folder, source, out_name):
    """Flat, dim, low-colour copy of a photo. Only for the sample before/after slider."""
    img = Image.open(os.path.join(folder, source)).convert("RGB")
    img = ImageEnhance.Color(img).enhance(0.3)
    img = ImageEnhance.Brightness(img).enhance(0.78)
    img = ImageEnhance.Contrast(img).enhance(0.8)
    img = img.filter(ImageFilter.GaussianBlur(0.8))
    img.save(os.path.join(folder, out_name), "JPEG", quality=82, optimize=True)
    return out_name
