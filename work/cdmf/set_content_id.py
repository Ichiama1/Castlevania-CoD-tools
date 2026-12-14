"""Add a stable content ID to a CDMF weapon declaration without changing its game item ID."""
import argparse
from pathlib import Path
import re
import struct


def set_content_id(raw, identity):
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]*:[a-z0-9][a-z0-9._-]*", identity) or len(identity) > 63:
        raise ValueError("Use pacote:conteudo em ASCII minúsculo, com até 63 caracteres.")
    if (len(raw) < 640 or struct.unpack_from("<I4xI4xII", raw) != (0x82734927, len(raw), 1, 32)
            or struct.unpack_from("<3I", raw, 32) != (1, 0x43444D46, 96) or raw[128:132] != b"CDMF"):
        raise ValueError("Selecione um DAR de declaração de arma CDMF.")
    version, = struct.unpack_from("<I", raw, 132)
    size, = struct.unpack_from("<I", raw, 44)
    result = bytearray(raw)
    if (version, size) == (2, 396):
        ground = raw[128+364:128+396]
        motion_count, = struct.unpack_from("<I", raw, 128+68)
        result[128+364:128+432] = bytes(32) + ground + struct.pack("<I", int(motion_count != 0))
    elif (version, size) not in ((3, 432), (4, 496)):
        raise ValueError("Versão ou tamanho de declaração CDMF incompatível.")
    struct.pack_into("<I", result, 132, 4)
    struct.pack_into("<I", result, 44, 496)
    result[128+432:128+496] = identity.encode("ascii").ljust(64, b"\0")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("identity")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        args.output.write_bytes(set_content_id(args.source.read_bytes(), args.identity))
    except ValueError as error:
        parser.error(str(error))
