MIME_ICON_MAP: dict[str, str] = {
    "inode/directory": "folder",
    "inode/symlink": "emblem-symbolic-link",
    "application/octet-stream": "text-x-generic",

    "text/plain": "text-x-generic",
    "text/html": "text-html",
    "text/css": "text-css",
    "text/javascript": "application-javascript",
    "text/x-python": "text-x-python",
    "text/x-java": "text-x-java",
    "text/x-c": "text-x-c",
    "text/x-c++": "text-x-cpp",
    "text/x-shellscript": "text-x-script",
    "text/x-rust": "text-x-rust",
    "text/markdown": "text-markdown",
    "text/csv": "text-x-spreadsheet",
    "text/xml": "text-xml",
    "text/x-json": "application-json",
    "text/x-yaml": "text-x-yaml",
    "text/x-toml": "text-x-toml",
    "text/x-php": "text-x-php",
    "text/x-ruby": "text-x-ruby",
    "text/x-perl": "text-x-perl",
    "text/x-lua": "text-x-lua",
    "text/x-go": "text-x-go",
    "text/x-sql": "text-x-sql",
    "text/x-makefile": "text-x-makefile",
    "text/x-diff": "text-x-patch",

    "image/jpeg": "image-jpeg",
    "image/png": "image-png",
    "image/gif": "image-gif",
    "image/webp": "image-webp",
    "image/bmp": "image-bmp",
    "image/tiff": "image-tiff",
    "image/svg+xml": "image-svg+xml",
    "image/x-icon": "image-x-ico",
    "image/avif": "image-avif",
    "image/heic": "image-heic",
    "image/heif": "image-heif",
    "image/x-portable-pixmap": "image-x-portable-pixmap",
    "image/x-xcf": "image-x-xcf",
    "image/vnd.adobe.photoshop": "image-x-psd",
    "image/x-raw": "image-x-raw",

    "audio/mpeg": "audio-mpeg",
    "audio/mp4": "audio-mp4",
    "audio/flac": "audio-flac",
    "audio/ogg": "audio-ogg",
    "audio/wav": "audio-wav",
    "audio/x-wav": "audio-wav",
    "audio/x-aiff": "audio-x-aiff",
    "audio/x-m4a": "audio-mp4",
    "audio/x-ms-wma": "audio-x-wma",
    "audio/x-matroska": "audio-x-matroska",
    "audio/opus": "audio-opus",
    "audio/webm": "audio-webm",
    "audio/aac": "audio-aac",
    "audio/x-midi": "audio-x-midi",
    "audio/x-vorbis+ogg": "audio-ogg",
    "audio/x-flac": "audio-flac",
    "audio/x-mod": "audio-x-mod",

    "video/mp4": "video-mp4",
    "video/x-matroska": "video-x-matroska",
    "video/webm": "video-webm",
    "video/x-msvideo": "video-x-msvideo",
    "video/quicktime": "video-quicktime",
    "video/x-ms-wmv": "video-x-wmv",
    "video/x-flv": "video-x-flv",
    "video/ogg": "video-ogg",
    "video/3gpp": "video-3gpp",
    "video/mpeg": "video-mpeg",
    "video/avi": "video-x-msvideo",
    "video/x-m4v": "video-mp4",

    "application/pdf": "application-pdf",
    "application/zip": "application-zip",
    "application/gzip": "application-x-gzip",
    "application/x-tar": "application-x-tar",
    "application/x-bzip2": "application-x-bzip",
    "application/x-7z-compressed": "application-x-7z",
    "application/x-rar-compressed": "application-x-rar",
    "application/x-xz": "application-x-xz",
    "application/zstd": "application-x-zstd",
    "application/x-compress": "application-x-compress",

    "application/json": "application-json",
    "application/xml": "text-xml",
    "application/x-yaml": "text-x-yaml",
    "application/x-toml": "text-x-toml",

    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "application-vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "application-vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "application-vnd.openxmlformats-officedocument.presentationml.presentation",
    "application/msword": "application-msword",
    "application/vnd.ms-excel": "application-vnd.ms-excel",
    "application/vnd.ms-powerpoint": "application-vnd.ms-powerpoint",
    "application/vnd.oasis.opendocument.text": "application-vnd.oasis.opendocument.text",
    "application/vnd.oasis.opendocument.spreadsheet": "application-vnd.oasis.opendocument.spreadsheet",
    "application/vnd.oasis.opendocument.presentation": "application-vnd.oasis.opendocument.presentation",

    "application/x-executable": "application-x-executable",
    "application/x-sharedlib": "application-x-executable",
    "application/x-object": "application-x-object",
    "application/x-python-bytecode": "text-x-python",
    "application/java-archive": "application-java-archive",
    "application/x-java-applet": "application-java-archive",

    "application/x-font-ttf": "font-ttf",
    "application/x-font-opentype": "font-otf",
    "application/x-font-type1": "font-type1",
    "font/ttf": "font-ttf",
    "font/otf": "font-otf",
    "font/woff": "font-woff",
    "font/woff2": "font-woff2",

    "application/x-cue": "text-x-cue",
    "application/x-subrip": "text-x-subrip",
    "application/xml+dtd": "text-xml",
    "text/x-bibtex": "text-x-bibtex",
    "text/x-tex": "text-x-tex",
    "text/x-latex": "text-x-tex",

    "message/rfc822": "mail-attachment",

    "application/x-iso9660-image": "application-x-cd-image",
    "application/x-cd-image": "application-x-cd-image",

    "application/x-desktop": "application-x-desktop",
    "application/x-shared-library": "application-x-executable",
}


def mime_to_icon(mime_type: str, is_dir: bool = False) -> str:
    if is_dir:
        return "folder"

    exact = MIME_ICON_MAP.get(mime_type)
    if exact:
        return exact

    top = mime_type.split("/")[0] if "/" in mime_type else mime_type
    sub = mime_type.split("/")[1] if "/" in mime_type else ""

    generic_map = {
        "text": "text-x-generic",
        "image": "image-x-generic",
        "audio": "audio-x-generic",
        "video": "video-x-generic",
        "font": "font-x-generic",
        "application": "application-x-generic",
        "model": "application-x-generic",
        "inode": "folder",
    }

    return generic_map.get(top, "text-x-generic")


def get_mime_category(mime_type: str) -> str:
    top = mime_type.split("/")[0] if "/" in mime_type else "unknown"

    categories = {
        "text": "Document",
        "image": "Image",
        "audio": "Audio",
        "video": "Video",
        "font": "Font",
        "application": "Application",
        "inode": "Folder",
        "message": "Message",
        "model": "3D Model",
        "chemical": "Chemical",
    }
    return categories.get(top, "Other")
