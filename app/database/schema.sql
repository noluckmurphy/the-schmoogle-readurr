-- Sources the user wants to follow
CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    source_type TEXT NOT NULL, -- 'rss', 'reddit', 'web'
    check_interval_minutes INTEGER DEFAULT 60,
    last_checked_at TIMESTAMP,
    is_active BOOLEAN DEFAULT 1,
    thumbs_score INTEGER DEFAULT 0, -- cumulative +1/-1
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Topical areas of interest
CREATE TABLE IF NOT EXISTS topics (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    keywords TEXT, -- comma-separated keywords/phrases
    thumbs_score INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Named entities to track
CREATE TABLE IF NOT EXISTS entities (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    entity_type TEXT, -- 'company', 'person', 'org'
    aliases TEXT, -- comma-separated alternate names
    thumbs_score INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Gathered articles
CREATE TABLE IF NOT EXISTS articles (
    id INTEGER PRIMARY KEY,
    source_id INTEGER REFERENCES sources(id),
    url TEXT UNIQUE NOT NULL,
    title TEXT,
    description TEXT,
    image_url TEXT,
    published_at TIMESTAMP,
    gathered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    relevance_score REAL DEFAULT 0, -- 0-100 from Ollama
    is_presented BOOLEAN DEFAULT 0, -- shown to user
    is_visited BOOLEAN DEFAULT 0,   -- clicked through
    thumbs_score INTEGER DEFAULT 0,
    matched_topics TEXT,   -- JSON array of matched topic IDs
    matched_entities TEXT  -- JSON array of matched entity IDs
);

-- Refresh history for debugging
CREATE TABLE IF NOT EXISTS refresh_log (
    id INTEGER PRIMARY KEY,
    started_at TIMESTAMP,
    completed_at TIMESTAMP,
    articles_found INTEGER,
    articles_new INTEGER,
    trigger_type TEXT -- 'manual', 'scheduled', 'startup'
);

-- Create indexes for common queries
CREATE INDEX IF NOT EXISTS idx_articles_relevance ON articles(relevance_score DESC);
CREATE INDEX IF NOT EXISTS idx_articles_gathered ON articles(gathered_at DESC);
CREATE INDEX IF NOT EXISTS idx_articles_visited ON articles(is_visited);
CREATE INDEX IF NOT EXISTS idx_articles_source ON articles(source_id);
CREATE INDEX IF NOT EXISTS idx_sources_active ON sources(is_active);

