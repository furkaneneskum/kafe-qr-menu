"""Bağımlılıksız küçük bir QR kod üretici (SVG çıktısı).

Not: Bu dosya projenin ana konusu (backend) dışında kalıyor; QR standardının
(ISO/IEC 18004) bir uygulaması. İstersen "kara kutu" olarak kullanabilirsin:
qr_svg("https://...") bir SVG metni döner. Merak edersen adımlar:
  1. Metni baytlara çevir, başına mod ve uzunluk bilgisini ekle.
  2. Reed-Solomon ile hata düzeltme baytları hesapla (QR'ın bir kısmı
     kirlense/yırtılsa bile okunabilmesini sağlar).
  3. Sabit desenleri (köşedeki 3 kare, zamanlama çizgileri...) çiz.
  4. Veriyi zikzak şeklinde yerleştir, okunabilirliği artırmak için bir
     maske uygula ve en iyi maskeyi seç.

Hata düzeltme seviyesi M (~%15) ve sürüm 1-10 (en fazla 213 bayt) desteklenir.
"""

# Seviye M için, sürüme göre blok başına hata düzeltme baytı ve blok sayısı.
_ECC_PER_BLOCK = [None, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26]
_NUM_BLOCKS = [None, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5]
_FORMAT_ECL_M = 0


def _raw_data_modules(ver: int) -> int:
    result = (16 * ver + 128) * ver + 64
    if ver >= 2:
        num_align = ver // 7 + 2
        result -= (25 * num_align - 10) * num_align - 55
        if ver >= 7:
            result -= 36
    return result


def _data_capacity(ver: int) -> int:
    return _raw_data_modules(ver) // 8 - _ECC_PER_BLOCK[ver] * _NUM_BLOCKS[ver]


# --- Reed-Solomon (GF(256), polinom 0x11D) ---------------------------------------

def _gf_mul(x: int, y: int) -> int:
    z = 0
    for i in reversed(range(8)):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def _rs_divisor(degree: int) -> list[int]:
    result = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for j in range(degree):
            result[j] = _gf_mul(result[j], root)
            if j + 1 < degree:
                result[j] ^= result[j + 1]
        root = _gf_mul(root, 0x02)
    return result


def _rs_remainder(data: list[int], divisor: list[int]) -> list[int]:
    result = [0] * len(divisor)
    for b in data:
        factor = b ^ result.pop(0)
        result.append(0)
        for i, coef in enumerate(divisor):
            result[i] ^= _gf_mul(coef, factor)
    return result


# --- Matris -----------------------------------------------------------------------

class _Matrix:
    def __init__(self, ver: int):
        self.ver = ver
        self.size = ver * 4 + 17
        self.dark = [[False] * self.size for _ in range(self.size)]
        self.fixed = [[False] * self.size for _ in range(self.size)]

    def set_fixed(self, x: int, y: int, dark: bool) -> None:
        self.dark[y][x] = dark
        self.fixed[y][x] = True

    def draw_function_patterns(self) -> None:
        size = self.size
        for i in range(size):  # zamanlama çizgileri
            self.set_fixed(6, i, i % 2 == 0)
            self.set_fixed(i, 6, i % 2 == 0)
        for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):  # köşe kareleri
            for dy in range(-4, 5):
                for dx in range(-4, 5):
                    x, y = cx + dx, cy + dy
                    if 0 <= x < size and 0 <= y < size:
                        self.set_fixed(x, y, max(abs(dx), abs(dy)) not in (2, 4))
        positions = self._alignment_positions()
        n = len(positions)
        for i in range(n):
            for j in range(n):
                if (i, j) in ((0, 0), (0, n - 1), (n - 1, 0)):
                    continue
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        self.set_fixed(positions[i] + dx, positions[j] + dy, max(abs(dx), abs(dy)) != 1)
        self.draw_format_bits(0)  # yer ayırmak için; gerçek değer sonra yazılır
        self._draw_version()

    def _alignment_positions(self) -> list[int]:
        if self.ver == 1:
            return []
        num_align = self.ver // 7 + 2
        step = (self.ver * 4 + num_align * 2 + 1) // (num_align * 2 - 2) * 2
        result = [self.size - 7 - i * step for i in range(num_align - 1)] + [6]
        return list(reversed(result))

    def draw_format_bits(self, mask: int) -> None:
        data = _FORMAT_ECL_M << 3 | mask
        rem = data
        for _ in range(10):
            rem = (rem << 1) ^ ((rem >> 9) * 0x537)
        bits = (data << 10 | rem) ^ 0x5412
        bit = lambda i: ((bits >> i) & 1) != 0  # noqa: E731
        size = self.size
        for i in range(0, 6):
            self.set_fixed(8, i, bit(i))
        self.set_fixed(8, 7, bit(6))
        self.set_fixed(8, 8, bit(7))
        self.set_fixed(7, 8, bit(8))
        for i in range(9, 15):
            self.set_fixed(14 - i, 8, bit(i))
        for i in range(0, 8):
            self.set_fixed(size - 1 - i, 8, bit(i))
        for i in range(8, 15):
            self.set_fixed(8, size - 15 + i, bit(i))
        self.set_fixed(8, size - 8, True)  # her zaman koyu olan modül

    def _draw_version(self) -> None:
        if self.ver < 7:
            return
        rem = self.ver
        for _ in range(12):
            rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
        bits = self.ver << 12 | rem
        for i in range(18):
            dark = ((bits >> i) & 1) != 0
            a, b = self.size - 11 + i % 3, i // 3
            self.set_fixed(a, b, dark)
            self.set_fixed(b, a, dark)

    def draw_codewords(self, data: list[int]) -> None:
        size = self.size
        i = 0
        right = size - 1
        while right >= 1:
            if right == 6:
                right = 5
            for vert in range(size):
                for j in range(2):
                    x = right - j
                    upward = ((right + 1) & 2) == 0
                    y = size - 1 - vert if upward else vert
                    if not self.fixed[y][x] and i < len(data) * 8:
                        self.dark[y][x] = ((data[i >> 3] >> (7 - (i & 7))) & 1) != 0
                        i += 1
            right -= 2

    def apply_mask(self, mask: int) -> None:
        rules = [
            lambda x, y: (x + y) % 2 == 0,
            lambda x, y: y % 2 == 0,
            lambda x, y: x % 3 == 0,
            lambda x, y: (x + y) % 3 == 0,
            lambda x, y: (x // 3 + y // 2) % 2 == 0,
            lambda x, y: x * y % 2 + x * y % 3 == 0,
            lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
            lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0,
        ]
        rule = rules[mask]
        for y in range(self.size):
            for x in range(self.size):
                if not self.fixed[y][x] and rule(x, y):
                    self.dark[y][x] = not self.dark[y][x]

    def penalty(self) -> int:
        """Basitleştirilmiş ceza puanı: uzun aynı renk dizileri, 2x2 bloklar, renk dengesi."""
        size, m, score = self.size, self.dark, 0
        for lines in (m, list(zip(*m))):
            for line in lines:
                run, prev = 0, None
                for v in line:
                    run = run + 1 if v == prev else 1
                    prev = v
                    if run == 5:
                        score += 3
                    elif run > 5:
                        score += 1
        for y in range(size - 1):
            for x in range(size - 1):
                if m[y][x] == m[y][x + 1] == m[y + 1][x] == m[y + 1][x + 1]:
                    score += 3
        dark = sum(v for row in m for v in row)
        total = size * size
        score += (abs(dark * 20 - total * 10) + total - 1) // total * 10 - 10
        return score


def _encode_codewords(text: str) -> tuple[int, list[int]]:
    data = text.encode("utf-8")
    for ver in range(1, 11):
        count_bits = 8 if ver <= 9 else 16
        if 4 + count_bits + len(data) * 8 <= _data_capacity(ver) * 8:
            break
    else:
        raise ValueError("Metin QR kod için çok uzun (en fazla ~200 karakter).")

    bits: list[int] = []
    def put(value: int, length: int) -> None:
        bits.extend((value >> i) & 1 for i in reversed(range(length)))

    put(0b0100, 4)              # bayt modu
    put(len(data), count_bits)  # uzunluk
    for b in data:
        put(b, 8)
    capacity = _data_capacity(ver) * 8
    put(0, min(4, capacity - len(bits)))  # bitiş işareti
    put(0, (8 - len(bits) % 8) % 8)
    pad = 0xEC
    while len(bits) < capacity:
        put(pad, 8)
        pad ^= 0xEC ^ 0x11
    codewords = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]

    # Bloklara böl, her bloğa hata düzeltme ekle, sonra iç içe geçir.
    num_blocks = _NUM_BLOCKS[ver]
    ecc_len = _ECC_PER_BLOCK[ver]
    raw = _raw_data_modules(ver) // 8
    num_short = num_blocks - raw % num_blocks
    short_len = raw // num_blocks
    divisor = _rs_divisor(ecc_len)
    blocks, k = [], 0
    for i in range(num_blocks):
        length = short_len - ecc_len + (0 if i < num_short else 1)
        dat = codewords[k:k + length]
        k += length
        ecc = _rs_remainder(dat, divisor)
        if i < num_short:
            dat = dat + [0]  # kısa bloklarda hizalama için boşluk
        blocks.append(dat + ecc)
    result = []
    for i in range(len(blocks[0])):
        for j, block in enumerate(blocks):
            if i != short_len - ecc_len or j >= num_short:
                result.append(block[i])
    return ver, result


def qr_matrix(text: str) -> list[list[bool]]:
    ver, data = _encode_codewords(text)
    best = None
    for mask in range(8):
        m = _Matrix(ver)
        m.draw_function_patterns()
        m.draw_codewords(data)
        m.apply_mask(mask)
        m.draw_format_bits(mask)
        score = m.penalty()
        if best is None or score < best[0]:
            best = (score, m)
    return best[1].dark


def qr_svg(text: str, border: int = 4) -> str:
    matrix = qr_matrix(text)
    size = len(matrix) + border * 2
    path = "".join(
        f"M{x + border},{y + border}h1v1h-1z"
        for y, row in enumerate(matrix) for x, dark in enumerate(row) if dark
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" '
        f'shape-rendering="crispEdges" role="img" aria-label="QR kod">'
        f'<rect width="100%" height="100%" fill="#fff"/>'
        f'<path d="{path}" fill="#000"/></svg>'
    )
