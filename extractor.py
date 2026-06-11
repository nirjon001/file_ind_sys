import os
import pwd
import grp
import stat
import time
import struct
import subprocess
from pathlib import Path

try:
    import magic
except ImportError:
    magic = None

try:
    from PIL import Image, ExifTags
except ImportError:
    Image = None

try:
    import mutagen
    import mutagen.mp3
    import mutagen.mp4
    import mutagen.flac
    import mutagen.oggvorbis
    import mutagen.wave
except ImportError:
    mutagen = None

try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None

try:
    import docx
except ImportError:
    docx = None


def _get_owner_group(uid: int, gid: int) -> tuple[str, str]:
    owner = group = ""
    try:
        owner = pwd.getpwuid(uid).pw_name
    except KeyError:
        owner = str(uid)
    try:
        group = grp.getgrgid(gid).gr_name
    except KeyError:
        group = str(gid)
    return owner, group


def extract_basic_info(path: str) -> dict:
    s = os.lstat(path)
    mode = s.st_mode
    owner, group = _get_owner_group(s.st_uid, s.st_gid)
    name = os.path.basename(path)
    _, ext = os.path.splitext(name)
    ext = ext.lstrip(".").lower() if ext else ""

    info = {
        "path": path,
        "name": name,
        "extension": ext,
        "size": s.st_size if not stat.S_ISDIR(mode) else 4096,
        "mode": mode,
        "uid": s.st_uid,
        "gid": s.st_gid,
        "owner": owner,
        "group_name": group,
        "atime": s.st_atime,
        "mtime": s.st_mtime,
        "ctime": s.st_ctime,
        "btime": getattr(s, "st_birthtime", None) or s.st_ctime,
        "is_dir": 1 if stat.S_ISDIR(mode) else 0,
        "is_symlink": 1 if stat.S_ISLNK(mode) else 0,
        "inode": s.st_ino,
        "hardlinks": s.st_nlink,
        "indexed_at": time.time(),
    }
    return info


def detect_mime(path: str) -> tuple[str, str]:
    mime_type = "application/octet-stream"
    mime_encoding = "binary"

    if magic is not None:
        try:
            mime_type = magic.from_file(path, mime=True)
            mime_encoding = magic.from_file(path, mime_encoding=True)
        except Exception:
            pass
    else:
        try:
            result = subprocess.run(
                ["file", "--mime-type", "--brief", path],
                capture_output=True, text=True, timeout=2
            )
            if result.returncode == 0:
                mime_type = result.stdout.strip()
            result2 = subprocess.run(
                ["file", "--mime-encoding", "--brief", path],
                capture_output=True, text=True, timeout=2
            )
            if result2.returncode == 0:
                mime_encoding = result2.stdout.strip()
        except Exception:
            pass

    return mime_type, mime_encoding


def extract_magic_description(path: str) -> str:
    try:
        result = subprocess.run(
            ["file", "--brief", path],
            capture_output=True, text=True, timeout=2
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        pass
    return ""


def extract_image_metadata(path: str) -> dict:
    if Image is None:
        return {}

    result = {
        "width": None, "height": None,
        "dpi_x": None, "dpi_y": None,
        "color_mode": None,
        "camera_make": None, "camera_model": None,
        "date_taken": None,
        "gps_lat": None, "gps_lon": None,
        "has_exif": 0,
    }

    try:
        img = Image.open(path)
        result["width"], result["height"] = img.size
        result["color_mode"] = img.mode
        if img.info.get("dpi"):
            result["dpi_x"], result["dpi_y"] = img.info["dpi"]

        exif_data = img._getexif()
        if exif_data:
            result["has_exif"] = 1
            exif = {ExifTags.TAGS.get(k, k): v for k, v in exif_data.items()}

            result["camera_make"] = exif.get("Make")
            result["camera_model"] = exif.get("Model")
            result["date_taken"] = exif.get("DateTimeOriginal") or exif.get("DateTime")

            if hasattr(img, "_getexif"):
                gps_info = exif_data.get(0x8825) or exif_data.get(0x927C)
                if gps_info and isinstance(gps_info, dict):
                    def _to_decimal(dms, ref):
                        if not dms:
                            return None
                        degrees, minutes, seconds = [float(x) for x in dms]
                        decimal = degrees + minutes / 60.0 + seconds / 3600.0
                        if ref in ("S", "W"):
                            decimal = -decimal
                        return decimal

                    lat = _to_decimal(gps_info.get(2), gps_info.get(1, "N"))
                    lon = _to_decimal(gps_info.get(4), gps_info.get(3, "E"))
                    result["gps_lat"] = lat
                    result["gps_lon"] = lon
        img.close()
    except Exception:
        pass

    return result


def extract_media_metadata(path: str) -> dict:
    if mutagen is None:
        return {}

    result = {
        "duration": None, "bitrate": None,
        "sample_rate": None, "channels": None,
        "width": None, "height": None,
        "codec": None, "has_thumbnail": 0,
    }

    try:
        audio = mutagen.File(path, easy=False)
        if audio is not None:
            result["duration"] = audio.info.length if hasattr(audio.info, "length") else None
            result["bitrate"] = getattr(audio.info, "bitrate", None)
            if result["bitrate"]:
                result["bitrate"] = result["bitrate"] // 1000
            result["sample_rate"] = getattr(audio.info, "sample_rate", None)
            result["channels"] = getattr(audio.info, "channels", None)

            if hasattr(audio.info, "codec"):
                result["codec"] = audio.info.codec

            if hasattr(audio, "pictures") and audio.pictures:
                result["has_thumbnail"] = 1
    except Exception:
        pass

    if not result["width"]:
        try:
            result2 = subprocess.run(
                ["ffprobe", "-v", "quiet", "-print_format", "json",
                 "-show_format", "-show_streams", path],
                capture_output=True, text=True, timeout=10
            )
            if result2.returncode == 0:
                import json
                data = json.loads(result2.stdout)
                for stream in data.get("streams", []):
                    if stream.get("codec_type") == "video":
                        result["width"] = stream.get("width")
                        result["height"] = stream.get("height")
                        result["codec"] = stream.get("codec_name")
                        result["duration"] = float(stream.get("duration", 0))
                        if not result["bitrate"]:
                            result["bitrate"] = int(stream.get("bit_rate", 0)) // 1000
                    elif stream.get("codec_type") == "audio":
                        result["sample_rate"] = stream.get("sample_rate")
                        result["channels"] = stream.get("channels")
                        if not result["bitrate"]:
                            result["bitrate"] = int(stream.get("bit_rate", 0)) // 1000
                fmt = data.get("format", {})
                if fmt.get("duration"):
                    result["duration"] = float(fmt["duration"])
        except Exception:
            pass

    return result


def extract_document_metadata(path: str) -> dict:
    result = {
        "title": None, "author": None,
        "page_count": None, "word_count": None,
        "created_date": None, "modified_date": None,
    }

    ext = Path(path).suffix.lower()

    if ext == ".pdf" and PdfReader is not None:
        try:
            reader = PdfReader(path)
            result["page_count"] = len(reader.pages)
            meta = reader.metadata
            if meta:
                result["title"] = getattr(meta, "title", None)
                result["author"] = getattr(meta, "author", None)
                result["created_date"] = str(getattr(meta, "creation_date", "")) or None
                result["modified_date"] = str(getattr(meta, "modification_date", "")) or None

            word_count = 0
            for page in reader.pages:
                text = page.extract_text() or ""
                word_count += len(text.split())
            result["word_count"] = word_count
        except Exception:
            pass

    elif ext in (".docx", ".doc") and docx is not None:
        try:
            d = docx.Document(path)
            props = d.core_properties
            result["title"] = props.title
            result["author"] = props.author
            result["created_date"] = str(props.created) if props.created else None
            result["modified_date"] = str(props.modified) if props.modified else None

            word_count = 0
            for para in d.paragraphs:
                word_count += len(para.text.split())
            result["word_count"] = word_count
            result["page_count"] = len(d.sections)
        except Exception:
            pass

    elif ext == ".odt":
        try:
            import zipfile
            import xml.etree.ElementTree as ET
            with zipfile.ZipFile(path) as z:
                if "meta.xml" in z.namelist():
                    xml_content = z.read("meta.xml")
                    root = ET.fromstring(xml_content)
                    ns = {
                        "meta": "urn:oasis:names:tc:opendocument:xmlns:meta:1.0",
                        "dc": "http://purl.org/dc/elements/1.1/",
                    }
                    for elem in root.iter():
                        tag = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
                        if tag == "creator":
                            result["author"] = elem.text
                        elif tag == "date":
                            result["created_date"] = elem.text
                        elif tag == "initial-creator":
                            if not result["author"]:
                                result["author"] = elem.text
                        elif tag == "editing-cycles":
                            pass
            word_count = 0
            with zipfile.ZipFile(path) as z:
                if "content.xml" in z.namelist():
                    xml_content = z.read("content.xml")
                    root = ET.fromstring(xml_content)
                    ns_svg = {"text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0"}
                    for elem in root.iter():
                        if elem.text and elem.text.strip():
                            word_count += len(elem.text.split())
            result["word_count"] = word_count
        except Exception:
            pass

    return result


def extract_all(path: str) -> dict:
    info = extract_basic_info(path)
    if info["is_symlink"]:
        target = os.readlink(path)
        info["magic"] = f"symlink to {target}"
        info["mime_type"] = "inode/symlink"
        info["mime_encoding"] = "binary"
        info["icon_name"] = "emblem-symbolic-link"
        return info

    if info["is_dir"]:
        info["mime_type"] = "inode/directory"
        info["mime_encoding"] = "binary"
        info["magic"] = "directory"
        info["icon_name"] = "folder"
        return info

    mime_type, mime_encoding = detect_mime(path)
    info["mime_type"] = mime_type
    info["mime_encoding"] = mime_encoding
    info["magic"] = extract_magic_description(path)

    if mime_type.startswith("image/"):
        img_data = extract_image_metadata(path)
        info["_image_metadata"] = img_data

    elif mime_type.startswith(("audio/", "video/")):
        media_data = extract_media_metadata(path)
        info["_media_metadata"] = media_data

    elif mime_type in ("application/pdf", "application/msword",
                       "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                       "application/vnd.oasis.opendocument.text"):
        doc_data = extract_document_metadata(path)
        info["_doc_metadata"] = doc_data

    return info
