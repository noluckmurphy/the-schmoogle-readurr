# The Schmoogle Readurr

A personalized news aggregator that finds and presents the most relevant content based on your interests. Unlike bloated alternatives, it focuses on what matters to you.

![Python](https://img.shields.io/badge/Python-3.10+-blue)
![Flask](https://img.shields.io/badge/Flask-3.0-green)
![SQLite](https://img.shields.io/badge/SQLite-3-lightgrey)

## Features

- **Smart Relevance Scoring**: Uses Ollama (local LLM) to intelligently score content relevance
- **Multiple Source Types**: RSS feeds, Reddit (via official API), and web scraping
- **Personalization**: Define topics, entities, and sources you care about
- **Feedback Loop**: Thumbs up/down to train the algorithm over time
- **Newspaper-Style UI**: Clean, mobile-first design inspired by traditional newspapers
- **Background Gathering**: Automatic content collection on a configurable schedule

## Quick Start

### Prerequisites

1. **Python 3.10+**
2. **Ollama** (for smart relevance scoring)

### Install Ollama (macOS)

```bash
# Install via Homebrew
brew install ollama

# Start the Ollama service
ollama serve

# Pull the model (in a new terminal)
ollama pull llama3.2:3b
```

Verify Ollama is working:
```bash
curl http://localhost:11434/api/tags
```

### Install The Schmoogle Readurr

```bash
# Clone the repository
cd the-schmoogle-readurr

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Copy environment template
cp .env.example .env
# Edit .env with your settings (see Configuration below)

# Run the app
python run.py
```

Visit **http://localhost:5000** in your browser.

## Configuration

Edit `.env` file:

```bash
# Reddit API (optional, for subreddit sources)
# Get credentials at: https://www.reddit.com/prefs/apps
REDDIT_CLIENT_ID=your_client_id
REDDIT_CLIENT_SECRET=your_client_secret
REDDIT_USER_AGENT=schmoogle-readurr:v1.0 (by /u/your_username)

# Ollama settings
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3.2:3b
OLLAMA_TIMEOUT=30

# App settings
FLASK_SECRET_KEY=change-this-to-random-string
REFRESH_INTERVAL_MINUTES=30
DATABASE_PATH=schmoogle.db
```

### Reddit API Setup

1. Go to https://www.reddit.com/prefs/apps
2. Click "create another app..."
3. Select "script" type
4. Set redirect URI to `http://localhost:8080`
5. Copy the client ID (under app name) and secret

## Usage

### Adding Sources

1. Go to **Sources** tab
2. Add RSS feeds, subreddit URLs, or website URLs
3. Set check frequency per source

**Example sources:**
- RSS: `https://techcrunch.com/feed/`
- Reddit: `https://reddit.com/r/technology`
- Web: `https://blog.example.com`

### Adding Topics

1. Go to **Topics** tab
2. Add topic names with optional keywords
3. Keywords help improve matching accuracy

**Example:**
- Name: "Sales Automation"
- Keywords: "CRM, lead generation, outbound, pipeline"

### Adding Entities

1. Go to **Entities** tab
2. Add companies, people, or organizations
3. Include aliases for better matching

**Example:**
- Name: "Salesforce"
- Type: Company
- Aliases: "SFDC, Salesforce.com, $CRM"

### Feedback

- **Thumbs up**: Show more content like this
- **Thumbs down**: Show less content like this

Feedback affects relevance scoring over time.

## How It Works

### Content Gathering

The app gathers content through:
1. **Startup fetch**: Catches up when you launch the app
2. **Scheduled background**: Every 30 minutes (configurable)
3. **Manual refresh**: Click the Refresh button

### Relevance Scoring

When Ollama is available, each article is scored 0-100 based on:
- Match to your defined topics
- Mentions of your tracked entities
- Source reputation (thumbs score)

When Ollama is unavailable, falls back to keyword matching.

### Final Score Formula

```
final_score = base_relevance × source_multiplier × freshness_factor

where:
- source_multiplier = 1 + (source.thumbs_score × 0.1)
- freshness_factor = max(0.5, 1 - hours_old / 168)
```

## Architecture

```
the-schmoogle-readurr/
├── app/
│   ├── __init__.py         # Flask app factory
│   ├── config.py           # Configuration
│   ├── routes/
│   │   ├── api.py          # REST API endpoints
│   │   └── views.py        # Page routes
│   ├── services/
│   │   ├── fetcher.py      # RSS, Reddit, Web fetchers
│   │   ├── relevance.py    # Ollama scoring engine
│   │   └── scheduler.py    # Background jobs
│   ├── database/
│   │   ├── schema.sql      # Database schema
│   │   └── db.py           # SQLite helpers
│   └── static/             # CSS, JS assets
├── templates/              # Jinja2 templates
├── requirements.txt
└── run.py                  # Entry point
```

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/articles` | Get feed articles |
| POST | `/api/articles/{id}/visit` | Mark as visited |
| POST | `/api/articles/{id}/feedback` | Thumbs up/down |
| GET/POST | `/api/sources` | List/add sources |
| DELETE | `/api/sources/{id}` | Delete source |
| GET/POST | `/api/topics` | List/add topics |
| GET/POST | `/api/entities` | List/add entities |
| POST | `/api/refresh` | Trigger manual refresh |
| GET | `/api/stats` | Dashboard statistics |

## Troubleshooting

### Ollama not connecting

```bash
# Check if Ollama is running
curl http://localhost:11434/api/tags

# If not, start it
ollama serve
```

### No articles appearing

1. Check you have sources, topics, OR entities defined
2. Try lowering `RELEVANCE_THRESHOLD` in config (default: 40)
3. Click Refresh to trigger immediate fetch
4. Check terminal for error messages

### Reddit not working

1. Verify credentials in `.env`
2. Make sure `REDDIT_USER_AGENT` includes your username
3. Reddit rate limits: wait a minute and retry

## License

MIT License - see LICENSE file for details.

