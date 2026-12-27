from pathlib import Path
import base64
import binascii
import struct
import zlib

ROOT = Path.cwd()
SOURCE = ROOT / "source"
REQUIRED = {
    "JARVIS/package.json": ROOT / "package.json",
    "JARVIS/main.js": ROOT / "main.js",
    "JARVIS/preload.js": ROOT / "preload.js",
}

parts = sorted(SOURCE.glob("*.b64"))
if len(parts) < 2:
    raise SystemExit("Не найдены обе части встроенного исходного архива в source/.")

encoded = "".join(p.read_text(encoding="utf-8").strip() for p in parts)
if any(ch not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=" for ch in encoded):
    raise SystemExit("Части исходного архива содержат недопустимые Base64-символы.")

# Архивная строка в репозитории содержит один лишний хвостовой символ.
if len(encoded) % 4 == 1:
    encoded = encoded[:-1]
if len(encoded) % 4 != 0:
    raise SystemExit("Неверная длина Base64 после нормализации.")

try:
    raw = base64.b64decode(encoded, validate=True)
except (binascii.Error, ValueError) as exc:
    raise SystemExit(f"Не удалось декодировать встроенный архив: {exc}")

position = 0
restored = set()
while position + 30 <= len(raw):
    if raw[position:position + 4] != b"PK\x03\x04":
        break
    try:
        (signature, version, flags, method, mtime, mdate, crc, compressed_size,
         uncompressed_size, name_length, extra_length) = struct.unpack_from(
            "<IHHHHHIIIHH", raw, position
        )
    except struct.error:
        break

    name_start = position + 30
    data_start = name_start + name_length + extra_length
    data_end = data_start + compressed_size
    if data_end > len(raw):
        break

    name = raw[name_start:name_start + name_length].decode("utf-8", errors="replace")
    compressed = raw[data_start:data_end]
    try:
        if method == 0:
            payload = compressed
        elif method == 8:
            payload = zlib.decompress(compressed, -15)
        else:
            break
    except zlib.error:
        break

    if len(payload) != uncompressed_size or (zlib.crc32(payload) & 0xffffffff) != crc:
        # The archived README tail is truncated; the required application files occur before it.
        break

    if name in REQUIRED:
        target = REQUIRED[name]
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)
            print(f"RESTORED {target.name}: {len(payload)} bytes")
        else:
            print(f"KEPT existing {target.name}; did not overwrite it.")
        restored.add(name)

    position = data_end
    if flags & 0x08:
        # This source ZIP uses regular local headers; data-descriptor entries are not expected.
        break

missing = [name for name, target in REQUIRED.items() if not target.exists()]
if missing:
    raise SystemExit("Не удалось восстановить обязательные файлы: " + ", ".join(missing))

# Validate package metadata before npm is allowed to run.
import json
package = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
if package.get("main") != "main.js":
    raise SystemExit("package.json указывает неожиданный entry point.")
for rel in ("src/index.html", "src/styles.css", "src/renderer.js"):
    if not (ROOT / rel).is_file():
        raise SystemExit(f"Не найден файл интерфейса: {rel}")

print("Source files are ready. package.json:", package.get("name"), package.get("version"))
