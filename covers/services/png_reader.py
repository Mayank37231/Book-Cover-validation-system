import struct
import zlib


PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class PngReadError(ValueError):
    pass


def read_png(path):
    """Return width, height, and grayscale rows for a simple non-interlaced PNG."""
    with open(path, "rb") as handle:
        data = handle.read()

    if not data.startswith(PNG_SIGNATURE):
        raise PngReadError("File is not a PNG.")

    pos = len(PNG_SIGNATURE)
    width = height = bit_depth = color_type = interlace = None
    compressed = bytearray()

    while pos + 8 <= len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        chunk_type = data[pos + 4 : pos + 8]
        chunk_data = data[pos + 8 : pos + 8 + length]
        pos += 12 + length

        if chunk_type == b"IHDR":
            width, height, bit_depth, color_type, _, _, interlace = struct.unpack(">IIBBBBB", chunk_data)
        elif chunk_type == b"IDAT":
            compressed.extend(chunk_data)
        elif chunk_type == b"IEND":
            break

    if not width or not height:
        raise PngReadError("PNG header is missing.")
    if bit_depth != 8:
        raise PngReadError("Only 8-bit PNG covers are supported by the offline demo validator.")
    if interlace != 0:
        raise PngReadError("Interlaced PNG covers need the production OCR renderer.")

    channels_by_type = {0: 1, 2: 3, 4: 2, 6: 4}
    channels = channels_by_type.get(color_type)
    if channels is None:
        raise PngReadError("Indexed PNG covers need conversion before validation.")

    raw = zlib.decompress(bytes(compressed))
    stride = width * channels
    rows = []
    prev = [0] * stride
    offset = 0

    for _ in range(height):
        filter_type = raw[offset]
        offset += 1
        scanline = list(raw[offset : offset + stride])
        offset += stride
        recon = _unfilter(scanline, prev, channels, filter_type)
        rows.append(_to_grayscale(recon, channels))
        prev = recon

    return {"width": width, "height": height, "grayscale": rows}


def _unfilter(scanline, prev, channels, filter_type):
    output = scanline[:]
    for idx, value in enumerate(scanline):
        left = output[idx - channels] if idx >= channels else 0
        up = prev[idx]
        up_left = prev[idx - channels] if idx >= channels else 0
        if filter_type == 0:
            predictor = 0
        elif filter_type == 1:
            predictor = left
        elif filter_type == 2:
            predictor = up
        elif filter_type == 3:
            predictor = (left + up) // 2
        elif filter_type == 4:
            predictor = _paeth(left, up, up_left)
        else:
            raise PngReadError("Unsupported PNG filter.")
        output[idx] = (value + predictor) & 255
    return output


def _paeth(left, up, up_left):
    estimate = left + up - up_left
    pa = abs(estimate - left)
    pb = abs(estimate - up)
    pc = abs(estimate - up_left)
    if pa <= pb and pa <= pc:
        return left
    if pb <= pc:
        return up
    return up_left


def _to_grayscale(row, channels):
    pixels = []
    for idx in range(0, len(row), channels):
        if channels == 1:
            gray = row[idx]
        elif channels == 2:
            gray = _blend_alpha(row[idx], row[idx + 1])
        else:
            red, green, blue = row[idx], row[idx + 1], row[idx + 2]
            gray = int((0.299 * red) + (0.587 * green) + (0.114 * blue))
            if channels == 4:
                gray = _blend_alpha(gray, row[idx + 3])
        pixels.append(gray)
    return pixels


def _blend_alpha(gray, alpha):
    return int((gray * (alpha / 255)) + (255 * (1 - (alpha / 255))))
