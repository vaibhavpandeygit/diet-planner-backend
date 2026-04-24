from flask import Flask
from flask_cors import CORS
from flask_jwt_extended import JWTManager

from app.config import Config
from app.db import close_db, ensure_indexes, get_db

jwt = JWTManager()


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    app.url_map.strict_slashes = False

    CORS(
        app,
        resources={r"/*": {"origins": app.config["CORS_ORIGINS"]}},
        supports_credentials=True,
        allow_headers=["Content-Type", "Authorization"],
    )

    jwt.init_app(app)

    from app.blueprints.auth import bp as auth_bp
    from app.blueprints.checkins import bp as checkins_bp
    from app.blueprints.dashboard import bp as dashboard_bp
    from app.blueprints.leaderboard import bp as leaderboard_bp
    from app.blueprints.onboarding import bp as onboarding_bp
    from app.blueprints.plans import bp as plans_bp
    from app.blueprints.users import bp as users_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(onboarding_bp)
    app.register_blueprint(plans_bp)
    app.register_blueprint(checkins_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(leaderboard_bp)

    @app.teardown_appcontext
    def teardown_db(exception):
        close_db(exception)

    with app.app_context():
        try:
            ensure_indexes(get_db())
        except Exception:
            app.logger.warning("Could not ensure Mongo indexes (is MongoDB running?)")

    @app.get("/health")
    def health():
        return {"status": "ok"}

    return app
