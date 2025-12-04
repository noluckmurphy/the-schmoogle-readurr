#!/usr/bin/env python3
"""Entry point for The Schmoogle Readurr."""
from app import create_app
from app.services.scheduler import init_scheduler

app = create_app()

if __name__ == '__main__':
    # Initialize background scheduler
    with app.app_context():
        init_scheduler(app)
    
    # Run the Flask development server
    app.run(debug=True, port=5000, use_reloader=False)

