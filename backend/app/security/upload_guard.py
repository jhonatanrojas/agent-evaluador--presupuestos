"""Defensa multicapa de carga de archivos: Magic Bytes, Anti-MIME Spoofing y Anti-Shell/PHP."""

from __future__ import annotations

import io
import re
import struct
import urllib.parse
import zipfile
from pathlib import Path

import openpyxl
import pymupdf as fitz
from PIL import Image, UnidentifiedImageError

from app.security.vault import sanitize_filename

ALLOWED_EXTENSIONS = {".pdf", ".xlsx", ".jpg", ".jpeg", ".png"}

ALLOWED_MIME_BY_EXT: dict[str, set[str]] = {
    ".pdf": {"application/pdf", "application/x-pdf", "application/octet-stream"},
    ".xlsx": {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.ms-excel",
        "application/zip",
        "application/octet-stream",
    },
    ".jpg": {"image/jpeg", "image/pjpeg", "application/octet-stream"},
    ".jpeg": {"image/jpeg", "image/pjpeg", "application/octet-stream"},
    ".png": {"image/png", "image/x-png", "application/octet-stream"},
}

DANGEROUS_MIMES = {
    "application/x-php",
    "text/x-php",
    "application/x-httpd-php",
    "text/php",
    "application/php",
    "application/x-sh",
    "application/x-shellscript",
    "text/x-shellscript",
    "text/x-sh",
    "application/x-executable",
    "application/x-elf",
    "application/x-msdownload",
    "application/x-dosexec",
    "application/x-csh",
    "application/x-python",
    "text/x-python",
    "text/html",
    "application/xhtml+xml",
    "image/svg+xml",
    "application/javascript",
    "text/javascript",
    "text/plain",
}

DANGEROUS_INNER_EXTENSIONS = {
    "php",
    "php3",
    "php4",
    "php5",
    "php7",
    "php8",
    "pht",
    "phtml",
    "phar",
    "sh",
    "bash",
    "zsh",
    "ksh",
    "csh",
    "py",
    "pyc",
    "pl",
    "cgi",
    "rb",
    "jsp",
    "jspx",
    "asp",
    "aspx",
    "asa",
    "cer",
    "exe",
    "dll",
    "so",
    "bin",
    "elf",
    "msi",
    "bat",
    "cmd",
    "ps1",
    "psm1",
    "vbs",
    "vbe",
    "js",
    "jse",
    "mjs",
    "wsf",
    "wsh",
    "scr",
    "com",
    "hta",
    "jar",
    "war",
    "svg",
    "html",
    "htm",
    "xhtml",
}

_EXECUTABLE_PREFIXES: tuple[tuple[bytes, str], ...] = (
    (b"\x7fELF", "Binario ejecutable ELF"),
    (b"MZ", "Ejecutable Windows PE/MZ"),
    (b"\xfe\xed\xfa\xce", "Binario Mach-O"),
    (b"\xfe\xed\xfa\xcf", "Binario Mach-O 64-bit"),
    (b"\xcf\xfa\xed\xfe", "Binario Mach-O LE"),
    (b"\xca\xfe\xba\xbe", "Binario Mach-O Universal / Java Class"),
    (b"#!/", "Script ejecutable Shebang (#!)"),
    (b"#! /", "Script ejecutable Shebang (#!)"),
)

_COMMENT_STRIP_RE = re.compile(r"/\*.*?\*/", re.S)
_HEX_ESC_RE = re.compile(r"\\x([0-9a-fA-F]{2})")
_UNI_ESC_RE = re.compile(r"\\u([0-9a-fA-F]{4})")

_CODE_INJECTION_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"<\s*\?\s*php\b", re.I), "Etiqueta PHP embebida (<?php)"),
    (re.compile(r"<\s*\?=", re.I), "Etiqueta corta PHP (<?=)"),
    (re.compile(r"#!\s*/(?:usr/)?bin/(?:env\s+)?(?:ba|z|k|c|da)?sh\b", re.I), "Shebang de shell Unix"),
    (re.compile(r"#!\s*/(?:usr/)?bin/(?:env\s+)?python", re.I), "Shebang de script Python"),
    (re.compile(r"<\s*script\b", re.I), "Etiqueta <script> embebida"),
    (re.compile(r"\$_(?:get|post|request|cookie|files|server)\s*\[", re.I), "Superglobal PHP ($_GET/$_POST/$_REQUEST)"),
    (
        re.compile(
            r"\b(?:shell_exec|passthru|proc_open|pcntl_exec|popen|create_function)\s*\(",
            re.I,
        ),
        "Función de ejecución de comandos de sistema (webshell)",
    ),
    (
        re.compile(
            r"\b(?:eval|assert|system|exec)\s*\(\s*(?:base64_decode|gzinflate|gzuncompress|str_rot13|hex2bin|\$_)",
            re.I,
        ),
        "Ejecución dinámica ofuscada (eval/system + decodificador)",
    ),
    (
        re.compile(
            r"\b(?:base64_decode|gzinflate|gzuncompress|str_rot13|hex2bin)\s*\(\s*['\"][A-Za-z0-9+/=]{12,}",
            re.I,
        ),
        "Carga útil ofuscada en PHP (base64_decode/gzinflate)",
    ),
    (
        re.compile(r"preg_replace\s*\([^)]*['\"][^'\"]*\/e['\"]", re.I),
        "Ejecución de código vía preg_replace(/e)",
    ),
    (
        re.compile(r"(?:chr\s*\(\s*\d{2,3}\s*\)\s*\.\s*){3,}", re.I),
        "Ofuscación por concatenación chr()",
    ),
    (
        re.compile(r"(?:pd9waha|iyevymlu|c2hlbgxfzxhlqw|ymfzzty0x2rly29kzq)", re.I),
        "Carga útil PHP/Shell codificada en Base64",
    ),
)

_PDF_DANGEROUS_KEYS = (
    b"/JavaScript",
    b"/JS",
    b"/Launch",
    b"/RichMedia",
    b"/EmbeddedFile",
)

_XXE_RE = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)\b", re.I)
_EXCEL_CMD_RE = re.compile(r"^\s*[=+\-@]\s*(?:cmd|powershell|mshta|wscript|cscript|exec)\s*[|!(]", re.I | re.M)


class UploadSecurityError(ValueError):
    """Se lanza cuando un archivo cargado falla validación MIME, firma mágica o contiene código ejecutable."""


def _decode_obfuscated_variants(text: str) -> list[str]:
    """Genera variantes decodificadas para detectar cargas ofuscadas."""
    if not text:
        return []
    cleaned = text.replace("\x00", "")
    no_comments = _COMMENT_STRIP_RE.sub("", cleaned)
    unquoted = urllib.parse.unquote(no_comments)
    hex_decoded = _HEX_ESC_RE.sub(
        lambda m: chr(int(m.group(1), 16)), unquoted
    )
    uni_decoded = _UNI_ESC_RE.sub(
        lambda m: chr(int(m.group(1), 16)), hex_decoded
    )
    variants = [cleaned, no_comments, unquoted]
    if uni_decoded != unquoted:
        variants.append(uni_decoded)
    return variants


def scan_for_executable_or_shell_payload(text: str, context: str) -> None:
    """Detecta código PHP, shell o scripts ofuscados dentro de texto o metadatos."""
    for variant in _decode_obfuscated_variants(text):
        for pattern, reason in _CODE_INJECTION_PATTERNS:
            if pattern.search(variant):
                raise UploadSecurityError(
                    f"Archivo bloqueado por seguridad ({context}): {reason}."
                )


def _check_raw_prefix_and_printable(raw_bytes: bytes, context: str) -> None:
    stripped = raw_bytes.lstrip()
    for prefix, desc in _EXECUTABLE_PREFIXES:
        if raw_bytes.startswith(prefix) or stripped.startswith(prefix):
            raise UploadSecurityError(
                f"Archivo bloqueado por seguridad ({context}): se detectó {desc}."
            )
    # Cabeceras textuales maliciosas al inicio del archivo (ej. PHP o HTML disfrazado)
    head_text = stripped[:512].decode("latin-1", errors="ignore")
    if re.match(r"^(?:<\?php|<\?=|<!doctype\s+html|<html\b|<svg\b|<script\b)", head_text, re.I):
        raise UploadSecurityError(
            f"Archivo bloqueado por seguridad ({context}): contenido activo o script al inicio del archivo."
        )


def _validate_filename_and_extensions(filename: str, require_pdf: bool) -> tuple[str, str]:
    raw = (filename or "").strip()
    if "\x00" in raw:
        raise UploadSecurityError("Nombre de archivo inválido (byte nulo).")
    base_raw = Path(raw).name
    if any(ord(c) < 32 for c in base_raw):
        raise UploadSecurityError("Nombre de archivo contiene caracteres de control no permitidos.")

    # Detectar doble extensión peligrosa en el nombre original (ej. shell.php.jpg, cmd.sh.pdf)
    parts = [p.lower() for p in base_raw.split(".") if p]
    if len(parts) > 2:
        inner_exts = set(parts[1:-1])
        bad_inner = sorted(inner_exts & DANGEROUS_INNER_EXTENSIONS)
        if bad_inner:
            raise UploadSecurityError(
                f"Nombre de archivo rechazado por doble extensión peligrosa (.{bad_inner[0]}): '{base_raw}'."
            )

    safe_name = sanitize_filename(raw)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise UploadSecurityError(
            f"Extensión no permitida en '{safe_name}'. Permitidas: {sorted(ALLOWED_EXTENSIONS)}"
        )
    if require_pdf and ext != ".pdf":
        raise UploadSecurityError("El documento base del proyecto debe ser PDF.")
    return safe_name, ext


def _validate_content_type(ext: str, content_type: str | None) -> None:
    if not content_type:
        return
    mime = content_type.split(";", 1)[0].strip().lower()
    if not mime:
        return
    if mime in DANGEROUS_MIMES:
        raise UploadSecurityError(
            f"Tipo MIME peligroso rechazado ('{mime}'). No se permiten scripts ni ejecutables."
        )
    allowed = ALLOWED_MIME_BY_EXT.get(ext, set())
    if mime not in allowed:
        raise UploadSecurityError(
            f"Discrepancia de tipo MIME: la extensión '{ext}' no corresponde con '{mime}'."
        )


def _validate_pdf_structure(raw_bytes: bytes, safe_name: str) -> None:
    head = raw_bytes[:16].lstrip(b"\xef\xbb\xbf \t\r\n")
    if not head.startswith(b"%PDF-"):
        raise UploadSecurityError(
            f"'{safe_name}' declara extensión .pdf pero su firma mágica no es PDF válida."
        )
    scan_for_executable_or_shell_payload(
        raw_bytes.decode("latin-1", errors="ignore"), f"PDF raw {safe_name}"
    )
    try:
        doc = fitz.open(stream=raw_bytes, filetype="pdf")
    except Exception as exc:
        raise UploadSecurityError(
            f"'{safe_name}' no pudo validarse como documento PDF íntegro."
        ) from exc

    try:
        if len(doc) == 0:
            raise UploadSecurityError(f"El PDF '{safe_name}' no contiene páginas válidas.")
        for key in _PDF_DANGEROUS_KEYS:
            if key in raw_bytes:
                raise UploadSecurityError(
                    f"PDF bloqueado ({safe_name}): contiene acción/objeto potencialmente activo ({key.decode('ascii')})."
                )
        if doc.metadata:
            meta_blob = "\n".join(str(v) for v in doc.metadata.values() if v)
            scan_for_executable_or_shell_payload(meta_blob, f"metadatos PDF {safe_name}")
        for xref in range(1, min(doc.xref_length(), 500)):
            try:
                obj_str = doc.xref_object(xref, compressed=False) or ""
            except Exception:
                obj_str = ""
            if any(k.decode("ascii") in obj_str for k in _PDF_DANGEROUS_KEYS):
                raise UploadSecurityError(
                    f"PDF bloqueado ({safe_name}): objeto activo detectado en estructura."
                )
            try:
                stream_bytes = doc.xref_stream(xref)
            except Exception:
                stream_bytes = None
            if stream_bytes:
                scan_for_executable_or_shell_payload(
                    stream_bytes.decode("latin-1", errors="ignore"),
                    f"stream PDF {safe_name}",
                )
    finally:
        doc.close()


def _validate_png_structure(raw_bytes: bytes, safe_name: str) -> None:
    if not raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        raise UploadSecurityError(
            f"'{safe_name}' declara extensión .png pero su firma mágica no es PNG válida."
        )

    pos = 8
    iend_end: int | None = None
    while pos + 8 <= len(raw_bytes):
        length = struct.unpack(">I", raw_bytes[pos : pos + 4])[0]
        ctype = raw_bytes[pos + 4 : pos + 8]
        chunk_end = pos + 8 + length + 4
        if chunk_end > len(raw_bytes):
            raise UploadSecurityError(
                f"Imagen PNG '{safe_name}' truncada o estructuralmente corrupta."
            )
        if ctype in {b"tEXt", b"iTXt", b"zTXt"}:
            chunk_text = raw_bytes[pos + 8 : pos + 8 + length].decode("latin-1", errors="ignore")
            scan_for_executable_or_shell_payload(chunk_text, f"chunk textual PNG {safe_name}")
        pos = chunk_end
        if ctype == b"IEND":
            iend_end = pos
            break

    if iend_end is None:
        raise UploadSecurityError(f"Imagen PNG '{safe_name}' sin marcador de cierre IEND.")

    trailing = raw_bytes[iend_end:]
    if trailing.strip(b"\x00 \t\r\n"):
        raise UploadSecurityError(
            f"Imagen PNG '{safe_name}' rechazada: contiene datos ocultos/polyglot tras el fin de imagen (IEND)."
        )

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            if img.format != "PNG":
                raise UploadSecurityError(f"'{safe_name}' no es una imagen PNG auténtica.")
            img.verify()
        with Image.open(io.BytesIO(raw_bytes)) as img_load:
            img_load.load()
            if img_load.info:
                meta_text = "\n".join(str(v) for v in img_load.info.values() if isinstance(v, (str, bytes)))
                scan_for_executable_or_shell_payload(meta_text, f"metadatos PNG {safe_name}")
    except UploadSecurityError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise UploadSecurityError(
            f"'{safe_name}' no pudo decodificarse como imagen PNG válida."
        ) from exc


def _extract_jpeg_header_text(raw_bytes: bytes) -> str:
    """Extrae texto de segmentos de marcador JPEG (APPn/COM) antes del flujo comprimido SOS."""
    chunks: list[bytes] = []
    pos = 2  # Salta SOI (FF D8)
    n = len(raw_bytes)
    while pos + 2 <= n:
        if raw_bytes[pos] != 0xFF:
            break
        while pos < n and raw_bytes[pos] == 0xFF:
            pos += 1
        if pos >= n:
            break
        marker = raw_bytes[pos]
        pos += 1
        # SOI / EOI / RSTn / TEM no tienen longitud; SOS (0xDA) inicia datos comprimidos
        if marker in {0xD8, 0xD9, 0x00, 0x01} or (0xD0 <= marker <= 0xD7):
            continue
        if marker == 0xDA:
            break
        if pos + 2 > n:
            break
        seg_len = struct.unpack(">H", raw_bytes[pos : pos + 2])[0]
        if seg_len < 2 or pos + seg_len > n:
            break
        payload = raw_bytes[pos + 2 : pos + seg_len]
        # Comentarios (0xFE) y metadatos APP0..APP15 (0xE0..0xEF)
        if marker == 0xFE or (0xE0 <= marker <= 0xEF):
            chunks.append(payload)
        pos += seg_len
    return b"\n".join(chunks).decode("latin-1", errors="ignore")


def _validate_jpeg_structure(raw_bytes: bytes, safe_name: str) -> None:
    if not raw_bytes.startswith(b"\xff\xd8\xff"):
        raise UploadSecurityError(
            f"'{safe_name}' declara extensión JPEG pero su firma mágica no es válida."
        )

    last_eoi = raw_bytes.rfind(b"\xff\xd9")
    if last_eoi < 0:
        raise UploadSecurityError(f"Imagen JPEG '{safe_name}' sin marcador de fin EOI.")

    trailing = raw_bytes[last_eoi + 2 :]
    if trailing.strip(b"\x00 \t\r\n"):
        raise UploadSecurityError(
            f"Imagen JPEG '{safe_name}' rechazada: contiene datos ocultos/polyglot tras el cierre EOI."
        )

    # Escanear únicamente segmentos de metadatos/comentarios antes de SOS (no datos comprimidos Huffman)
    header_meta_text = _extract_jpeg_header_text(raw_bytes)
    if header_meta_text:
        scan_for_executable_or_shell_payload(
            header_meta_text, f"segmentos JPEG {safe_name}"
        )

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            if img.format != "JPEG":
                raise UploadSecurityError(f"'{safe_name}' no es una imagen JPEG auténtica.")
            img.verify()
        with Image.open(io.BytesIO(raw_bytes)) as img_load:
            img_load.load()
            if img_load.info:
                meta_text = "\n".join(str(v) for v in img_load.info.values() if isinstance(v, (str, bytes)))
                scan_for_executable_or_shell_payload(meta_text, f"metadatos JPEG {safe_name}")
    except UploadSecurityError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise UploadSecurityError(
            f"'{safe_name}' no pudo decodificarse como imagen JPEG válida."
        ) from exc


def _validate_xlsx_structure(raw_bytes: bytes, safe_name: str) -> None:
    if not raw_bytes.startswith(b"PK\x03\x04"):
        raise UploadSecurityError(
            f"'{safe_name}' declara extensión .xlsx pero su firma mágica no es ZIP/OOXML válida."
        )

    max_uncompressed = 50 * 1024 * 1024
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            names = zf.namelist()
            if "[Content_Types].xml" not in names or "xl/workbook.xml" not in names:
                raise UploadSecurityError(
                    f"'{safe_name}' no posee estructura OOXML de Excel (.xlsx) válida."
                )

            total_uncompressed = 0
            for info in zf.infolist():
                entry_low = info.filename.lower()
                if ".." in entry_low or entry_low.startswith("/"):
                    raise UploadSecurityError(
                        f"Archivo XLSX '{safe_name}' bloqueado: ruta interna peligrosa '{info.filename}'."
                    )
                if "vbaproject.bin" in entry_low or entry_low.endswith(
                    (".bin", ".exe", ".dll", ".php", ".sh", ".js", ".vbs", ".ps1", ".bat")
                ):
                    raise UploadSecurityError(
                        f"Archivo XLSX '{safe_name}' bloqueado: contiene macros o binarios embebidos ('{info.filename}')."
                    )
                total_uncompressed += info.file_size
                if total_uncompressed > max_uncompressed:
                    raise UploadSecurityError(
                        f"Archivo XLSX '{safe_name}' excede límite seguro de descompresión."
                    )
                if entry_low.endswith((".xml", ".rels", ".txt")):
                    xml_text = zf.read(info.filename).decode("utf-8", errors="ignore")
                    if _XXE_RE.search(xml_text):
                        raise UploadSecurityError(
                            f"Archivo XLSX '{safe_name}' bloqueado: declaración DOCTYPE/ENTITY (XXE)."
                        )
                    scan_for_executable_or_shell_payload(
                        xml_text, f"XML interno XLSX {safe_name}:{info.filename}"
                    )
                    if _EXCEL_CMD_RE.search(xml_text):
                        raise UploadSecurityError(
                            f"Archivo XLSX '{safe_name}' bloqueado: fórmula de ejecución de comandos (DDE/CMD)."
                        )
    except UploadSecurityError:
        raise
    except zipfile.BadZipFile as exc:
        raise UploadSecurityError(f"'{safe_name}' no es un archivo XLSX válido.") from exc

    try:
        wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=False, read_only=True)
        try:
            if not wb.sheetnames:
                raise UploadSecurityError(f"'{safe_name}' no contiene hojas de cálculo.")
        finally:
            wb.close()
    except UploadSecurityError:
        raise
    except Exception as exc:
        raise UploadSecurityError(
            f"'{safe_name}' no pudo abrirse como libro Excel íntegro."
        ) from exc


def validate_uploaded_file(
    raw_bytes: bytes,
    filename: str,
    *,
    content_type: str | None = None,
    max_bytes: int = 25 * 1024 * 1024,
    require_pdf: bool = False,
) -> tuple[str, str]:
    """Valida extensión, nombre, tipo MIME, firma mágica, estructura y ausencia de código ejecutable."""
    safe_name, ext = _validate_filename_and_extensions(filename, require_pdf=require_pdf)
    _validate_content_type(ext, content_type)

    if len(raw_bytes) == 0:
        raise UploadSecurityError(f"El archivo '{safe_name}' está vacío.")
    if len(raw_bytes) > max_bytes:
        limit_mb = max(1, max_bytes // (1024 * 1024))
        raise UploadSecurityError(
            f"El archivo '{safe_name}' supera el límite de {limit_mb} MB."
        )

    _check_raw_prefix_and_printable(raw_bytes, safe_name)

    if ext == ".pdf":
        _validate_pdf_structure(raw_bytes, safe_name)
    elif ext == ".xlsx":
        _validate_xlsx_structure(raw_bytes, safe_name)
    elif ext == ".png":
        _validate_png_structure(raw_bytes, safe_name)
    elif ext in {".jpg", ".jpeg"}:
        _validate_jpeg_structure(raw_bytes, safe_name)

    return safe_name, ext
