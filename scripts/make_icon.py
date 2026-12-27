from pathlib import Path
import math, struct, zlib

W = H = 256
pixels = bytearray()
for y in range(H):
    pixels.append(0)
    for x in range(W):
        dx, dy = x - 127.5, y - 127.5
        r = math.hypot(dx, dy)
        aura = max(0.0, 1.0 - r / 190.0) ** 2
        R, G, B, A = 5 + int(5*aura), 13 + int(25*aura), 24 + int(36*aura), 255
        for radius, width, color in [
            (120, 2.3, (45,190,225)), (104, 1.5, (65,210,240)),
            (91, 1.2, (34,135,185)), (70, 1.8, (75,205,235)),
            (53, 2.5, (85,225,250))
        ]:
            if abs(r-radius) <= width:
                R,G,B = color
        if r < 50:
            t = max(0.0, 1.0-r/50.0)
            R,G,B = int(R*(1-t)+27*t), int(G*(1-t)+153*t), int(B*(1-t)+205*t)
        stem = 122 <= x <= 139 and 87 <= y <= 160
        cap = 104 <= x <= 139 and 87 <= y <= 103
        hook = (104 <= x <= 128 and 151 <= y <= 168) or ((x-111)**2+(y-151)**2 <= 17**2 and x <= 124 and y >= 145)
        if stem or cap or hook:
            R,G,B = 218,250,255
        for angle in range(0, 360, 45):
            a = math.radians(angle)
            tx,ty = 127.5+108*math.cos(a),127.5+108*math.sin(a)
            if math.hypot(x-tx,y-ty) < 2.3:
                R,G,B = 115,237,255
        pixels.extend((R,G,B,A))

def chunk(kind, data):
    return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data)&0xffffffff)

png = b"\x89PNG\r\n\x1a\n"
png += chunk(b"IHDR",struct.pack(">IIBBBBB",W,H,8,6,0,0,0))
png += chunk(b"IDAT",zlib.compress(bytes(pixels),9))
png += chunk(b"IEND",b"")
ico = struct.pack("<HHH",0,1,1) + struct.pack("<BBBBHHII",0,0,0,0,1,32,len(png),22) + png
Path("assets/jarvis.ico").write_bytes(ico)
print("Generated assets/jarvis.ico",len(ico),"bytes")
