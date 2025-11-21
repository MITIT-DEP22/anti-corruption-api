import hashlib
from cryptography.fernet import Fernet
from app.core.config import settings
import base64


class CryptoService:
    def __init__(self):
        self.enabled = settings.ENABLE_ENCRYPTION

        key = settings.AES_ENCRYPTION_KEY.encode()
        if len(key) < 32:
            key = key.ljust(32, b'\0')
        elif len(key) > 32:
            key = key[:32]

        encoded_key = base64.urlsafe_b64encode(key)
        self.fernet = Fernet(encoded_key)

    def hash_data(self, data: str) -> str:
        return hashlib.sha256((data + settings.HASH_SECRET_KEY).encode()).hexdigest()

    def encrypt(self, data: str) -> str:
        if not data or not self.enabled:
            return data
        return self.fernet.encrypt(data.encode()).decode()

    def decrypt(self, encrypted_data: str) -> str:
        if not encrypted_data or not self.enabled:
            return encrypted_data
        try:
            return self.fernet.decrypt(encrypted_data.encode()).decode()
        except Exception:
            return encrypted_data


crypto_service = CryptoService()