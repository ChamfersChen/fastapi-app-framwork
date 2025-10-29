import jwt
from werkzeug.exceptions import Unauthorized

from src.core.config import config

SECRET_KEY = config.passport.secret_key
ALGORITHM = config.passport.algorithm

class PassportService:
    def __init__(self):
        self.sk = SECRET_KEY

    def issue(self, payload):
        return jwt.encode(payload, self.sk, algorithm=ALGORITHM)

    def verify(self, token):
        try:
            return jwt.decode(token, self.sk, algorithms=[ALGORITHM])
        except jwt.exceptions.ExpiredSignatureError:
            raise Unauthorized("Token has expired.")
        except jwt.exceptions.InvalidSignatureError:
            raise Unauthorized("Invalid token signature.")
        except jwt.exceptions.DecodeError:
            raise Unauthorized("Invalid token.")
        except jwt.exceptions.PyJWTError:  # Catch-all for other JWT errors
            raise Unauthorized("Invalid token.")
