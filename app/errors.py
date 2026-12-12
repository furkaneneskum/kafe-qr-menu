"""İş kuralı hataları.

Servis katmanı FastAPI'yi tanımaz; HTTP kodu yerine anlamlı hatalar fırlatır.
main.py bu hataları uygun HTTP cevaplarına (404, 400, 409) çevirir.
Böylece iş mantığı web çatısından bağımsız kalır ve kolayca test edilir.
"""


class AppError(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class NotFoundError(AppError):
    """Aranan kayıt yok -> 404"""


class BusinessRuleError(AppError):
    """İstek geçerli biçimde ama kurala aykırı -> 400"""


class ConflictError(AppError):
    """Mevcut durumla çakışıyor (aynı isim, silinemeyen kayıt) -> 409"""
