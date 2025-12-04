"""
The Schmoogle Readurr - A personalized news finder app
"""
from flask import Flask
from app.config import Config
from app.database.db import init_db, get_db


def create_app(config_class=Config):
    """Application factory for Flask app."""
    app = Flask(__name__, 
                template_folder='../templates',
                static_folder='static')
    app.config.from_object(config_class)
    
    # Initialize database
    with app.app_context():
        init_db()
    
    # Register blueprints
    from app.routes.views import views_bp
    from app.routes.api import api_bp
    
    app.register_blueprint(views_bp)
    app.register_blueprint(api_bp, url_prefix='/api')
    
    # Teardown database connection
    @app.teardown_appcontext
    def close_connection(exception):
        db = get_db()
        if db is not None:
            db.close()
    
    return app

