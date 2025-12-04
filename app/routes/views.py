"""View routes for HTML pages."""
from flask import Blueprint, render_template

views_bp = Blueprint('views', __name__)


@views_bp.route('/')
def index():
    """Main feed view."""
    return render_template('index.html')


@views_bp.route('/sources')
def sources():
    """Manage sources page."""
    return render_template('sources.html')


@views_bp.route('/topics')
def topics():
    """Manage topics page."""
    return render_template('topics.html')


@views_bp.route('/entities')
def entities():
    """Manage entities page."""
    return render_template('entities.html')

