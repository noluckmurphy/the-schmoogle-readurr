"""Background scheduler for content gathering."""
from datetime import datetime
from typing import Dict, Optional
from flask import current_app
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger

# Global scheduler instance
_scheduler: Optional[BackgroundScheduler] = None
_app = None


def init_scheduler(app):
    """Initialize the background scheduler."""
    global _scheduler, _app
    _app = app
    
    if _scheduler is not None:
        return
    
    _scheduler = BackgroundScheduler()
    
    # Add the refresh job
    interval_minutes = app.config.get('REFRESH_INTERVAL_MINUTES', 30)
    _scheduler.add_job(
        func=_scheduled_refresh,
        trigger=IntervalTrigger(minutes=interval_minutes),
        id='content_refresh',
        name='Refresh content from sources',
        replace_existing=True
    )
    
    _scheduler.start()
    app.logger.info(f"Scheduler started with {interval_minutes} minute refresh interval")
    
    # Run initial refresh on startup
    with app.app_context():
        run_refresh(trigger_type='startup')


def _scheduled_refresh():
    """Wrapper for scheduled refresh with app context."""
    global _app
    if _app:
        with _app.app_context():
            run_refresh(trigger_type='scheduled')


def run_refresh(trigger_type: str = 'manual') -> Dict:
    """
    Execute a content refresh.
    
    Args:
        trigger_type: 'manual', 'scheduled', or 'startup'
    
    Returns:
        Dict with refresh results
    """
    from app.database.db import query_db, insert_db, get_db
    from app.services.fetcher import fetch_all_sources
    from app.services.relevance import score_articles
    
    started_at = datetime.now()
    current_app.logger.info(f"Starting {trigger_type} refresh")
    
    # Log current topics and entities for debugging
    topics = query_db('SELECT * FROM topics')
    entities = query_db('SELECT * FROM entities')
    current_app.logger.info(f"Active topics: {len(topics)}, Active entities: {len(entities)}")
    
    try:
        # Fetch articles from all sources
        articles = fetch_all_sources()
        articles_found = len(articles)
        current_app.logger.info(f"Fetched {articles_found} total articles from all sources")
        
        # Score articles for relevance
        scored_articles = score_articles(articles)
        
        # Log score distribution for debugging
        if scored_articles:
            scores = [a['relevance_score'] for a in scored_articles]
            current_app.logger.info(f"Score distribution - min: {min(scores)}, max: {max(scores)}, avg: {sum(scores)/len(scores):.1f}")
        
        # Filter by minimum relevance threshold
        threshold = current_app.config.get('RELEVANCE_THRESHOLD', 40)
        relevant_articles = [a for a in scored_articles if a['relevance_score'] >= threshold]
        current_app.logger.info(f"After filtering (threshold={threshold}): {len(relevant_articles)} articles pass")
        
        # Insert new articles (skip duplicates)
        db = get_db()
        articles_new = 0
        
        for article in relevant_articles:
            try:
                db.execute('''
                    INSERT OR IGNORE INTO articles 
                    (source_id, url, title, description, image_url, published_at, 
                     relevance_score, matched_topics, matched_entities)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', [
                    article.get('source_id'),
                    article.get('url'),
                    article.get('title'),
                    article.get('description'),
                    article.get('image_url'),
                    article.get('published_at'),
                    article.get('relevance_score', 0),
                    article.get('matched_topics', '[]'),
                    article.get('matched_entities', '[]')
                ])
                if db.total_changes > 0:
                    articles_new += 1
            except Exception as e:
                current_app.logger.warning(f"Failed to insert article: {e}")
        
        db.commit()
        
        completed_at = datetime.now()
        
        # Log the refresh
        insert_db('''
            INSERT INTO refresh_log (started_at, completed_at, articles_found, articles_new, trigger_type)
            VALUES (?, ?, ?, ?, ?)
        ''', [started_at, completed_at, articles_found, articles_new, trigger_type])
        
        result = {
            'success': True,
            'trigger_type': trigger_type,
            'started_at': started_at.isoformat(),
            'completed_at': completed_at.isoformat(),
            'duration_seconds': (completed_at - started_at).total_seconds(),
            'articles_found': articles_found,
            'articles_new': articles_new,
            'articles_filtered': len(relevant_articles)
        }
        
        current_app.logger.info(f"Refresh complete: {articles_new} new articles from {articles_found} found")
        return result
        
    except Exception as e:
        current_app.logger.error(f"Refresh failed: {e}")
        return {
            'success': False,
            'error': str(e),
            'trigger_type': trigger_type
        }


def get_scheduler_status() -> Dict:
    """Get current scheduler status."""
    global _scheduler
    
    if _scheduler is None:
        return {'running': False}
    
    job = _scheduler.get_job('content_refresh')
    return {
        'running': _scheduler.running,
        'next_run': job.next_run_time.isoformat() if job and job.next_run_time else None
    }

