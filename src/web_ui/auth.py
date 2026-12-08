"""Local operator tokens for protected history management (not cloud identity)."""
from functools import wraps
import hmac
import os
import secrets

from flask import jsonify, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer


def configure_auth(app):
    username = os.environ.get("MLT_API_USERNAME", "operator")
    password = os.environ.get("MLT_API_PASSWORD")
    signer = URLSafeTimedSerializer(secrets.token_hex(32), salt="mlt-history-operator-v1")

    def identity():
        scheme, _, token = request.headers.get("Authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token:
            return None
        try:
            value = signer.loads(token, max_age=3600)
        except (BadSignature, SignatureExpired):
            return None
        return username if value == {"sub": username} else None

    def unauthorized():
        return jsonify(error="Потрібен чинний Bearer-токен."), 401, {"WWW-Authenticate": "Bearer"}

    def protected(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if identity() is None:
                return unauthorized()
            return view(*args, **kwargs)
        return wrapped

    @app.post("/api/auth/login")
    def login():
        if not password:
            return jsonify(error="Оператор має встановити MLT_API_PASSWORD перед запуском сервера."), 503
        data = request.get_json()
        if (not isinstance(data, dict) or set(data) != {"username", "password"}
                or not all(isinstance(data.get(k), str) for k in ("username", "password"))):
            return jsonify(error="Очікуються текстові username і password."), 400
        if not (hmac.compare_digest(data["username"].encode(), username.encode())
                and hmac.compare_digest(data["password"].encode(), password.encode())):
            return unauthorized()
        return jsonify(access_token=signer.dumps({"sub": username}), token_type="Bearer", expires_in=3600)

    @app.get("/api/auth/me")
    @protected
    def me():
        return jsonify(username=username, role="operator")

    return identity, protected
