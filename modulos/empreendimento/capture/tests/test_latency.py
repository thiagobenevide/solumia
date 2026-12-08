from capture.latency import WRAP, age, decode, encode, read_stamp, render


def test_code_round_trip():
    for stamp in (0, 1, 1234, WRAP - 1):
        assert decode(encode(stamp)) == stamp


def test_checksum_rejects_flipped_bit():
    bits = encode(4321)
    bits[3] ^= 1
    assert decode(bits) is None


def test_age_wraps():
    assert age(WRAP - 10, WRAP + 40) == 50
    assert age(100, 50) is None


def padded(frame: bytes, width: int, height: int, margin: int) -> tuple[bytes, int, int]:
    """Code drawn in the middle of a darker, larger picture (as in the studio canvas)."""
    outer_width = width + 2 * margin
    out = bytearray([20]) * (outer_width * margin)
    for y in range(height):
        out += bytes([20]) * margin + frame[y * width:(y + 1) * width] + bytes([20]) * margin
    out += bytearray([20]) * (outer_width * margin)
    return bytes(out), outer_width, height + 2 * margin


def test_rendered_code_is_read_back():
    frame, width, height = padded(render(54321, 120, 68), 120, 68, 20)
    assert read_stamp(frame, width, height) == 54321


def test_code_is_found_beside_a_bright_wall():
    frame, width, height = padded(render(777, 120, 68), 120, 68, 20)
    wall = bytearray(frame)
    for index in range(width * 8):
        wall[index] = 210
    assert read_stamp(bytes(wall), width, height) == 777
