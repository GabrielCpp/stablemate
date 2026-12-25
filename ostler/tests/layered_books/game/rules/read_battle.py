import struct
from ostler.words import *

@rule(((b"\x04\x00\x01\x00\x07\x00\x07\x00\x02\x01\x00\x09",), (1, 7, ((7, 0, 2, 1, 9),))), ((b"\x04\x00",), None), ((b"\x03\x00\x01\x00\x00",), None))
def read_battle(packet):
    """Back from the bytes. None for another first byte or a unit cut short."""
    if len(packet) < 5 or packet[0] != 4 or (len(packet) - 5) % 7:
        return None
    turn, to_move = struct.unpack(">HH", packet[1:5])
    return turn, to_move, tuple(struct.iter_unpack(">HBBBH", packet[5:]))
