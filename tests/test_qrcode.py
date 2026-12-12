import pytest

from app.qrcode_svg import qr_matrix, qr_svg

URL = "http://localhost:8000/menu.html?t=Wwco7GG_a_u_51ED"


def test_size_grows_with_text_length():
    assert len(qr_matrix("hi")) == 21          # sürüm 1
    assert len(qr_matrix(URL)) == 33           # sürüm 4
    assert len(qr_matrix("x" * 200)) == 57     # sürüm 10


def test_finder_patterns_in_corners():
    m = qr_matrix(URL)
    n = len(m)
    for x0, y0 in ((0, 0), (n - 7, 0), (0, n - 7)):
        # 7x7 karenin dış çerçevesi koyu, bir içi açık, merkezi 3x3 koyu
        assert all(m[y0][x0 + i] and m[y0 + 6][x0 + i] for i in range(7))
        assert not m[y0 + 1][x0 + 1]
        assert m[y0 + 3][x0 + 3]


def test_too_long_text_is_rejected():
    with pytest.raises(ValueError):
        qr_matrix("x" * 300)


def test_svg_output():
    svg = qr_svg(URL)
    assert svg.startswith("<svg") and svg.endswith("</svg>")
    assert 'viewBox="0 0 41 41"' in svg       # 33 modül + 2 x 4 boşluk


def test_qr_is_readable():
    """OpenCV kuruluysa üretilen QR'ı gerçekten okutup içeriği karşılaştırır."""
    cv2 = pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    for text in ("hi", URL, "http://192.168.1.20:8000/menu.html?t=_d8Bn5gxMJihiB2F", "x" * 150):
        m = np.array(qr_matrix(text), dtype=np.uint8)
        img = np.pad(np.where(m, 0, 255).astype(np.uint8), 4, constant_values=255)
        img = cv2.resize(img, None, fx=8, fy=8, interpolation=cv2.INTER_NEAREST)
        decoded, _, _ = cv2.QRCodeDetectorAruco().detectAndDecode(img)
        assert decoded == text
