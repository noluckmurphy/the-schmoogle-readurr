"""REST API routes."""
from flask import Blueprint, jsonify, request
from app.database.db import query_db, insert_db, update_db, get_db
import json

api_bp = Blueprint('api', __name__)


# ============ ARTICLES ============

@api_bp.route('/articles')
def get_articles():
    """Get articles sorted by relevance and freshness."""
    limit = request.args.get('limit', 50, type=int)
    offset = request.args.get('offset', 0, type=int)
    show_visited = request.args.get('show_visited', 'false') == 'true'
    min_relevance = request.args.get('min_relevance', 0, type=int)
    
    query = '''
        SELECT a.*, s.name as source_name, s.source_type
        FROM articles a
        LEFT JOIN sources s ON a.source_id = s.id
        WHERE a.relevance_score >= ?
    '''
    args = [min_relevance]
    
    if not show_visited:
        query += ' AND a.is_visited = 0'
    
    query += '''
        ORDER BY 
            a.relevance_score * (1.0 + a.thumbs_score * 0.1) * 
            MAX(0.5, 1.0 - (julianday('now') - julianday(a.gathered_at)) / 7.0) DESC
        LIMIT ? OFFSET ?
    '''
    args.extend([limit, offset])
    
    articles = query_db(query, args)
    
    # Mark as presented
    if articles:
        ids = [a['id'] for a in articles]
        placeholders = ','.join('?' * len(ids))
        update_db(f'UPDATE articles SET is_presented = 1 WHERE id IN ({placeholders})', ids)
    
    return jsonify([dict(a) for a in articles])


@api_bp.route('/articles/<int:article_id>/visit', methods=['POST'])
def mark_visited(article_id):
    """Mark an article as visited."""
    update_db('UPDATE articles SET is_visited = 1 WHERE id = ?', [article_id])
    return jsonify({'success': True})


@api_bp.route('/articles/<int:article_id>/feedback', methods=['POST'])
def article_feedback(article_id):
    """Submit thumbs up/down for an article."""
    data = request.get_json()
    direction = data.get('direction')  # 'up' or 'down'
    
    if direction not in ('up', 'down'):
        return jsonify({'error': 'Invalid direction'}), 400
    
    delta = 1 if direction == 'up' else -1
    update_db('UPDATE articles SET thumbs_score = thumbs_score + ? WHERE id = ?', 
              [delta, article_id])
    
    return jsonify({'success': True})


# ============ SOURCES ============

@api_bp.route('/sources')
def get_sources():
    """List all sources."""
    sources = query_db('''
        SELECT s.*, 
               COUNT(a.id) as article_count,
               SUM(CASE WHEN a.is_visited = 0 THEN 1 ELSE 0 END) as unread_count
        FROM sources s
        LEFT JOIN articles a ON s.id = a.source_id
        GROUP BY s.id
        ORDER BY s.created_at DESC
    ''')
    return jsonify([dict(s) for s in sources])


@api_bp.route('/sources', methods=['POST'])
def add_source():
    """Add a new source."""
    data = request.get_json()
    
    name = data.get('name', '').strip()
    url = data.get('url', '').strip()
    source_type = data.get('source_type', 'rss')
    check_interval = data.get('check_interval_minutes', 60)
    
    if not name or not url:
        return jsonify({'error': 'Name and URL are required'}), 400
    
    if source_type not in ('rss', 'reddit', 'web'):
        return jsonify({'error': 'Invalid source type'}), 400
    
    try:
        source_id = insert_db(
            '''INSERT INTO sources (name, url, source_type, check_interval_minutes) 
               VALUES (?, ?, ?, ?)''',
            [name, url, source_type, check_interval]
        )
        return jsonify({'id': source_id, 'success': True})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@api_bp.route('/sources/<int:source_id>', methods=['DELETE'])
def delete_source(source_id):
    """Delete a source and its articles."""
    update_db('DELETE FROM articles WHERE source_id = ?', [source_id])
    rows = update_db('DELETE FROM sources WHERE id = ?', [source_id])
    return jsonify({'success': rows > 0})


@api_bp.route('/sources/<int:source_id>/feedback', methods=['PUT'])
def source_feedback(source_id):
    """Submit thumbs up/down for a source."""
    data = request.get_json()
    direction = data.get('direction')
    
    if direction not in ('up', 'down'):
        return jsonify({'error': 'Invalid direction'}), 400
    
    delta = 1 if direction == 'up' else -1
    update_db('UPDATE sources SET thumbs_score = thumbs_score + ? WHERE id = ?',
              [delta, source_id])
    
    return jsonify({'success': True})


@api_bp.route('/sources/<int:source_id>/toggle', methods=['PUT'])
def toggle_source(source_id):
    """Toggle source active status."""
    update_db('UPDATE sources SET is_active = NOT is_active WHERE id = ?', [source_id])
    return jsonify({'success': True})


# ============ TOPICS ============

@api_bp.route('/topics')
def get_topics():
    """List all topics."""
    topics = query_db('SELECT * FROM topics ORDER BY created_at DESC')
    return jsonify([dict(t) for t in topics])


@api_bp.route('/topics', methods=['POST'])
def add_topic():
    """Add a new topic."""
    data = request.get_json()
    
    name = data.get('name', '').strip()
    keywords = data.get('keywords', '').strip()
    
    if not name:
        return jsonify({'error': 'Name is required'}), 400
    
    topic_id = insert_db(
        'INSERT INTO topics (name, keywords) VALUES (?, ?)',
        [name, keywords]
    )
    return jsonify({'id': topic_id, 'success': True})


@api_bp.route('/topics/<int:topic_id>', methods=['PUT'])
def update_topic(topic_id):
    """Update a topic."""
    data = request.get_json()
    
    name = data.get('name', '').strip()
    keywords = data.get('keywords', '').strip()
    
    if not name:
        return jsonify({'error': 'Name is required'}), 400
    
    update_db('UPDATE topics SET name = ?, keywords = ? WHERE id = ?',
              [name, keywords, topic_id])
    return jsonify({'success': True})


@api_bp.route('/topics/<int:topic_id>', methods=['DELETE'])
def delete_topic(topic_id):
    """Delete a topic."""
    rows = update_db('DELETE FROM topics WHERE id = ?', [topic_id])
    return jsonify({'success': rows > 0})


@api_bp.route('/topics/<int:topic_id>/feedback', methods=['PUT'])
def topic_feedback(topic_id):
    """Submit thumbs up/down for a topic."""
    data = request.get_json()
    direction = data.get('direction')
    
    if direction not in ('up', 'down'):
        return jsonify({'error': 'Invalid direction'}), 400
    
    delta = 1 if direction == 'up' else -1
    update_db('UPDATE topics SET thumbs_score = thumbs_score + ? WHERE id = ?',
              [delta, topic_id])
    
    return jsonify({'success': True})


# ============ ENTITIES ============

@api_bp.route('/entities')
def get_entities():
    """List all entities."""
    entities = query_db('SELECT * FROM entities ORDER BY created_at DESC')
    return jsonify([dict(e) for e in entities])


@api_bp.route('/entities', methods=['POST'])
def add_entity():
    """Add a new entity."""
    data = request.get_json()
    
    name = data.get('name', '').strip()
    entity_type = data.get('entity_type', 'company')
    aliases = data.get('aliases', '').strip()
    
    if not name:
        return jsonify({'error': 'Name is required'}), 400
    
    entity_id = insert_db(
        'INSERT INTO entities (name, entity_type, aliases) VALUES (?, ?, ?)',
        [name, entity_type, aliases]
    )
    return jsonify({'id': entity_id, 'success': True})


@api_bp.route('/entities/<int:entity_id>', methods=['PUT'])
def update_entity(entity_id):
    """Update an entity."""
    data = request.get_json()
    
    name = data.get('name', '').strip()
    entity_type = data.get('entity_type', 'company')
    aliases = data.get('aliases', '').strip()
    
    if not name:
        return jsonify({'error': 'Name is required'}), 400
    
    update_db('UPDATE entities SET name = ?, entity_type = ?, aliases = ? WHERE id = ?',
              [name, entity_type, aliases, entity_id])
    return jsonify({'success': True})


@api_bp.route('/entities/<int:entity_id>', methods=['DELETE'])
def delete_entity(entity_id):
    """Delete an entity."""
    rows = update_db('DELETE FROM entities WHERE id = ?', [entity_id])
    return jsonify({'success': rows > 0})


@api_bp.route('/entities/<int:entity_id>/feedback', methods=['PUT'])
def entity_feedback(entity_id):
    """Submit thumbs up/down for an entity."""
    data = request.get_json()
    direction = data.get('direction')
    
    if direction not in ('up', 'down'):
        return jsonify({'error': 'Invalid direction'}), 400
    
    delta = 1 if direction == 'up' else -1
    update_db('UPDATE entities SET thumbs_score = thumbs_score + ? WHERE id = ?',
              [delta, entity_id])
    
    return jsonify({'success': True})


# ============ REFRESH ============

@api_bp.route('/refresh', methods=['POST'])
def trigger_refresh():
    """Trigger a manual content refresh."""
    from app.services.scheduler import run_refresh
    
    try:
        result = run_refresh(trigger_type='manual')
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============ STATS ============

@api_bp.route('/stats')
def get_stats():
    """Get dashboard statistics."""
    stats = {}
    
    # Article counts
    article_stats = query_db('''
        SELECT 
            COUNT(*) as total,
            SUM(CASE WHEN is_visited = 0 THEN 1 ELSE 0 END) as unread,
            SUM(CASE WHEN is_visited = 1 THEN 1 ELSE 0 END) as read,
            AVG(relevance_score) as avg_relevance
        FROM articles
    ''', one=True)
    stats['articles'] = dict(article_stats) if article_stats else {}
    
    # Source count
    source_count = query_db('SELECT COUNT(*) as count FROM sources WHERE is_active = 1', one=True)
    stats['active_sources'] = source_count['count'] if source_count else 0
    
    # Topic count
    topic_count = query_db('SELECT COUNT(*) as count FROM topics', one=True)
    stats['topics'] = topic_count['count'] if topic_count else 0
    
    # Entity count
    entity_count = query_db('SELECT COUNT(*) as count FROM entities', one=True)
    stats['entities'] = entity_count['count'] if entity_count else 0
    
    # Last refresh
    last_refresh = query_db('''
        SELECT * FROM refresh_log 
        ORDER BY completed_at DESC LIMIT 1
    ''', one=True)
    stats['last_refresh'] = dict(last_refresh) if last_refresh else None
    
    return jsonify(stats)

