import os
import uuid

from flask import current_app
from PIL import Image, ImageOps, UnidentifiedImageError

# Pillow's own bomb check is on by default (it raises on absurdly large images), leaving it that way.


class UploadError(Exception):
    pass


def _folder():
    path = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(path, exist_ok=True)
    return path


def save_image(file_storage, keep_alpha=False, max_dimension=None):
    """Validate, re-encode and store an uploaded image. Returns the generated filename.

    Re-encoding through Pillow drops EXIF (gps etc.) and kills anything that isn't really an image,
    so we never trust the extension or the mimetype the browser sent.
    """
    if not file_storage or not file_storage.filename:
        raise UploadError("No file was selected.")

    ext = file_storage.filename.rsplit(".", 1)[-1].lower() if "." in file_storage.filename else ""
    if ext not in current_app.config["ALLOWED_IMAGE_EXTENSIONS"]:
        allowed = ", ".join(sorted(current_app.config["ALLOWED_IMAGE_EXTENSIONS"]))
        raise UploadError(f"Only these image types are allowed: {allowed}.")

    stream = file_storage.stream
    stream.seek(0, os.SEEK_END)
    size = stream.tell()
    stream.seek(0)
    limit = current_app.config["MAX_IMAGE_BYTES"]
    if size == 0:
        raise UploadError("That file is empty.")
    if size > limit:
        raise UploadError(f"Images must be under {limit // (1024 * 1024)} MB.")

    try:
        probe = Image.open(stream)
        probe.verify()  # verify() leaves the file unusable, so open it again
        stream.seek(0)
        image = Image.open(stream)
        image = ImageOps.exif_transpose(image)
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        raise UploadError("That file doesn't look like a valid image.")

    biggest = max_dimension or current_app.config["MAX_IMAGE_DIMENSION"]
    image.thumbnail((biggest, biggest), Image.LANCZOS)

    has_alpha = image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info)
    if keep_alpha and has_alpha:
        name, fmt, opts = f"{uuid.uuid4().hex}.png", "PNG", {"optimize": True}
        image = image.convert("RGBA")
    else:
        name, fmt, opts = f"{uuid.uuid4().hex}.jpg", "JPEG", {"quality": 85, "optimize": True, "progressive": True}
        if has_alpha:  # flatten onto white so transparent areas don't go black
            flat = Image.new("RGB", image.size, (255, 255, 255))
            flat.paste(image.convert("RGBA"), mask=image.convert("RGBA").split()[-1])
            image = flat
        else:
            image = image.convert("RGB")

    image.save(os.path.join(_folder(), name), fmt, **opts)
    return name


def delete_image(filename):
    if not filename:
        return
    safe = os.path.basename(filename)
    path = os.path.join(current_app.config["UPLOAD_FOLDER"], safe)
    try:
        if os.path.isfile(path):
            os.remove(path)
    except OSError:
        current_app.logger.warning("couldn't remove upload %s", safe)
