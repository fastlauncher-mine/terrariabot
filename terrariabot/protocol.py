"""Low-level Terraria packet framing and primitive serializers."""
from __future__ import annotations

import asyncio
import struct
from dataclasses import dataclass


class ProtocolError(Exception):
    pass


def write_7bit_int(value: int) -> bytes:
    if value < 0:
        raise ValueError("7-bit encoded integers must be non-negative")
    out = bytearray()
    while value >= 0x80:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def write_string(value: str) -> bytes:
    raw = value.encode("utf-8")
    return write_7bit_int(len(raw)) + raw


def read_7bit_int(data: bytes, offset: int = 0) -> tuple[int, int]:
    result = shift = 0
    while True:
        if offset >= len(data) or shift >= 35:
            raise ProtocolError("Invalid 7-bit encoded integer")
        b = data[offset]
        offset += 1
        result |= (b & 0x7F) << shift
        if not b & 0x80:
            return result, offset
        shift += 7


def read_string(data: bytes, offset: int = 0) -> tuple[str, int]:
    size, offset = read_7bit_int(data, offset)
    end = offset + size
    if end > len(data):
        raise ProtocolError("String extends beyond packet")
    return data[offset:end].decode("utf-8", errors="replace"), end


def packet(packet_id: int, payload: bytes = b"") -> bytes:
    body = bytes((packet_id,)) + payload
    total = len(body) + 2
    if total > 65535:
        raise ProtocolError("Packet too large")
    return struct.pack("<H", total) + body


@dataclass(slots=True)
class Packet:
    packet_id: int
    payload: bytes


async def read_packet(reader: asyncio.StreamReader) -> Packet:
    header = await reader.readexactly(2)
    (length,) = struct.unpack("<H", header)
    if length < 3:
        raise ProtocolError(f"Invalid packet length: {length}")
    body = await reader.readexactly(length - 2)
    return Packet(body[0], body[1:])
