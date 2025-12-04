"""Configuration settings for The Schmoogle Readurr."""
import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    """Base configuration."""
    
    # Flask
    SECRET_KEY = os.getenv('FLASK_SECRET_KEY', 'dev-secret-key-change-in-production')
    
    # Database
    DATABASE_PATH = os.getenv('DATABASE_PATH', 'schmoogle.db')
    
    # Reddit API
    REDDIT_CLIENT_ID = os.getenv('REDDIT_CLIENT_ID', '')
    REDDIT_CLIENT_SECRET = os.getenv('REDDIT_CLIENT_SECRET', '')
    REDDIT_USER_AGENT = os.getenv('REDDIT_USER_AGENT', 'schmoogle-readurr:v1.0')
    
    # Ollama
    OLLAMA_BASE_URL = os.getenv('OLLAMA_BASE_URL', 'http://localhost:11434')
    OLLAMA_MODEL = os.getenv('OLLAMA_MODEL', 'llama3.2:3b')
    OLLAMA_TIMEOUT = int(os.getenv('OLLAMA_TIMEOUT', '30'))
    
    # Scheduler
    REFRESH_INTERVAL_MINUTES = int(os.getenv('REFRESH_INTERVAL_MINUTES', '30'))
    
    # Content settings
    MAX_ARTICLES_PER_FETCH = 50
    RELEVANCE_THRESHOLD = 0  # Minimum score to show in feed (set to 0 to see all articles)
    FRESHNESS_DECAY_DAYS = 7  # Articles older than this get 50% weight
    
    # Rate limiting (to avoid triggering bot detection)
    REQUEST_DELAY_MIN = float(os.getenv('REQUEST_DELAY_MIN', '1.5'))  # Min seconds between requests to same domain
    REQUEST_DELAY_MAX = float(os.getenv('REQUEST_DELAY_MAX', '3.5'))  # Max seconds (randomized for natural behavior)
    REQUEST_DELAY_BETWEEN_SOURCES = float(os.getenv('REQUEST_DELAY_BETWEEN_SOURCES', '2.0'))  # Delay between different sources
    MAX_REQUESTS_PER_MINUTE = int(os.getenv('MAX_REQUESTS_PER_MINUTE', '20'))  # Global rate limit

