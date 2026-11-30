#!/usr/bin/env python3
"""Create an original, harmless, uncompressed scientific PDF fixture."""
import argparse
from pathlib import Path

def esc(s):
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

def text(x, y, s, size=11):
    return f"BT /F1 {size} Tf {x} {y} Td ({esc(s)}) Tj ET\n"

def build():
    # Deliberately interleaved drawing order: recovery must use coordinates.
    p1 = text(310, 735, "R1 right follows L2") + text(50, 760, "Synthetic Column Study", 16)
    p1 += text(50, 735, "L1 alpha beta") + text(310, 710, "R2 conclusion")
    p1 += text(50, 710, "L2 gamma delta") + text(50, 650, "E = mc^2; alpha + beta <= gamma (1)")
    p1 += text(50, 610, "Table 1. Tiny measurements") + text(50, 590, "sample | value")
    p1 += text(50, 572, "A | 1.0") + text(50, 554, "B | 2.0")
    p1 += text(310, 610, "Table 1. Tiny measurements")
    # Page 2 is intentionally blank. Page 3 has only a drawn rectangle (image-like visual).
    streams = [p1.encode(), b"", b"q 0.8 g 100 300 400 200 re f Q\n"]
    objs = []
    objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(b"<< /Type /Pages /Kids [3 0 R 5 0 R 7 0 R] /Count 3 >>")
    for i, stream in enumerate(streams):
        content_id = 4 + i * 2
        resources = " /Resources << /Font << /F1 9 0 R >> >>" if i == 0 else ""
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792]{resources} /Contents {content_id} 0 R >>".encode())
        objs.append(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"endstream")
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out = bytearray(b"%PDF-1.4\n% Original synthetic fixture\n")
    offsets = [0]
    for n, obj in enumerate(objs, 1):
        offsets.append(len(out)); out += f"{n} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(out); out += f"xref\n0 {len(objs)+1}\n".encode() + b"0000000000 65535 f \n"
    for off in offsets[1:]: out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer << /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--output", required=True)
    args = ap.parse_args(); Path(args.output).write_bytes(build())

