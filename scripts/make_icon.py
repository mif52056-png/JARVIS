from pathlib import Path
import math
import struct
import zlib

W = H = 256
pixels = bytearray()

for y in range(H):
    pixels.append(0)
    for x in range(W):
        dx, dy = x - 127.5, y - 127.5
        radius_from_center = math.hypot(dx, dy)
        aura = max(0.0, 1.0 - radius_from_center / 190.0) ** 2
        red = 9 + int(28 * aura)
        green = 10 + int(22 * aura)
        blue = 11 + int(12 * aura)
        alpha = 255

        rings = [
            (120, 2.3, (190, 151, 91)),
            (108, 1.5, (226, 199, 148)),
            (98, 1.2, (132, 99, 58)),
            (82, 1.8, (194, 158, 102)),
            (68, 1.2, (220, 190, 136)),
            (54, 2.5, (225, 194, 137)),
        ]
        for ring_radius, width, color in rings:
            if abs(radius_from_center - ring_radius) <= width:
                red, green, blue = color

        if radius_from_center < 50:
            blend = max(0.0, 1.0 - radius_from_center / 50.0)
            core = (135, 99, 57)
            red = int(red * (1 - blend) + core[0] * blend)
            green = int(green * (1 - blend) + core[1] * blend)
            blue = int(blue * (1 - blend) + core[2] * blend)

        # Original AUREL monogram: two diagonal legs and a crossbar.
        left_leg = abs(x - (128 - (190 - y) / 1.55)) <= 5 and 76 <= y <= 180
        right_leg = abs(x - (128 + (190 - y) / 1.55)) <= 5 and 76 <= y <= 180
        crossbar = 104 <= x <= 152 and 125 <= y <= 134
        if left_leg or right_leg or crossbar:
            red, green, blue = 248, 235, 211

        for angle in range(0, 360, 45):
            radians = math.radians(angle)
            tick_x = 127.5 + 108 * math.cos(radians)
            tick_y = 127.5 + 108 * math.sin(radians)
            if math.hypot(x - tick_x, y - tick_y) < 2.3:
                red, green, blue = 241, 215, 166

        pixels.extend((red, green, blue, alpha))


def png_chunk(kind: bytes, data: bytes) -> bytes:
    body = kind + data
    return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xffffffff)


png = b"\x89PNG\r\n\x1a\n"
png += png_chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 6, 0, 0, 0))
png += png_chunk(b"IDAT", zlib.compress(bytes(pixels), 9))
png += png_chunk(b"IEND", b"")

ico_header = struct.pack("<HHH", 0, 1, 1)
ico_entry = struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(png), 22)
Path("assets/jarvis.ico").write_bytes(ico_header + ico_entry + png)
print("Generated graphite/champagne AUREL icon:", len(ico_header + ico_entry + png), "bytes")
