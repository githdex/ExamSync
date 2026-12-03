"""Flask application factory, sessions and permission helpers."""
import functools, os, secrets
from flask import Flask, g, jsonify, request, session, send_from_directory
from . import db


def secret_key():
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = db.DB_PATH.parent / ".secret"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(secrets.token_hex(32))
    return path.read_text()


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def require(*roles):
    """Identity and institution always come from the signed session, never from the request."""
    def wrap(view):
        @functools.wraps(view)
        def inner(*args, **kwargs):
            user = g.con.execute("SELECT * FROM users WHERE id=?", (session.get("uid"),)).fetchone()
            if not user:
                raise ApiError("Please sign in.", 401)
            if roles and user["role"] not in roles:
                raise ApiError("You do not have access to this.", 403)
            g.user, g.inst = dict(user), user["inst"]
            return view(*args, **kwargs)
        return inner
    return wrap


def create_app():
    from .seed import first_run
    from .routes import api
    first_run()
    app = Flask(__name__, static_folder=str(db.ROOT / "static"), static_url_path="/static")
    app.secret_key = secret_key()
    app.config.update(SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_HTTPONLY=True, MAX_CONTENT_LENGTH=8_000_000)
    from .insights import insights
    app.register_blueprint(api, url_prefix="/api")
    app.register_blueprint(insights, url_prefix="/api")

    @app.before_request
    def open_db():
        if request.method != "GET" and request.headers.get("X-ExamSync") != "1":
            return jsonify(error="Missing request header."), 403
        g.con = db.connect()

    @app.teardown_request
    def close_db(error):
        con = g.pop("con", None)
        if con:
            con.rollback() if error else con.commit()
            con.close()

    @app.errorhandler(ApiError)
    def api_error(e):
        g.con.rollback()
        return jsonify(error=str(e)), e.status

    @app.errorhandler(ValueError)
    def bad_value(e):
        g.con.rollback()
        return jsonify(error=str(e)), 400

    @app.errorhandler(db.integrity_errors())
    def duplicate(e):
        g.con.rollback()
        return jsonify(error="A row with the same ID already exists."), 409

    @app.get("/")
    def home():
        return send_from_directory(app.static_folder, "index.html")

    return app
