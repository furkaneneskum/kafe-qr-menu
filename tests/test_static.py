"""Arayüz dosyaları için hızlı kontroller (tarayıcı gerekmez).

Bir sayfada birden fazla .js dosyası yüklenir ve hepsi AYNI global alanı paylaşır.
İki dosya aynı isimle "const x" ya da "function x" tanımlarsa tarayıcı ikinciyi
yüklemez ve sayfa sessizce bozulur. Bu test onu yakalar.
"""

import re
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "static"
DECLARATION = re.compile(r"^(?:async\s+)?(?:const|let|var|function|class)\s+([A-Za-z_$][\w$]*)", re.M)


def scripts_of(page: Path) -> list[Path]:
    srcs = re.findall(r'<script src="(/js/[^"?]+)"', page.read_text(encoding="utf-8"))
    return [STATIC / s.lstrip("/") for s in srcs]


def test_no_duplicate_global_names_on_any_page():
    for page in STATIC.glob("*.html"):
        seen: dict[str, Path] = {}
        for script in scripts_of(page):
            assert script.exists(), f"{page.name}: {script.name} bulunamadı"
            for name in DECLARATION.findall(script.read_text(encoding="utf-8")):
                assert name not in seen, (
                    f"{page.name}: '{name}' hem {seen[name].name} hem {script.name} içinde tanımlı")
                seen[name] = script
