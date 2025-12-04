"""Relevance scoring engine using Ollama."""
import re
import json
from typing import Dict, List, Optional, Tuple
from flask import current_app

try:
    import ollama
    OLLAMA_AVAILABLE = True
except ImportError:
    OLLAMA_AVAILABLE = False


class RelevanceEngine:
    """Score article relevance using Ollama or keyword matching fallback."""
    
    def __init__(self):
        self._client = None
        self._ollama_available = None
    
    @property
    def ollama_available(self) -> bool:
        """Check if Ollama is available and running."""
        if self._ollama_available is None:
            if not OLLAMA_AVAILABLE:
                self._ollama_available = False
            else:
                try:
                    # Try to connect to Ollama
                    client = ollama.Client(host=current_app.config.get('OLLAMA_BASE_URL'))
                    client.list()
                    self._ollama_available = True
                except Exception as e:
                    current_app.logger.warning(f"Ollama not available: {e}")
                    self._ollama_available = False
        return self._ollama_available
    
    @property
    def client(self):
        """Get Ollama client."""
        if self._client is None and self.ollama_available:
            self._client = ollama.Client(host=current_app.config.get('OLLAMA_BASE_URL'))
        return self._client
    
    def score_article(self, article: Dict, topics: List[Dict], entities: List[Dict]) -> Tuple[float, List[int], List[int]]:
        """
        Score an article's relevance to user interests.
        
        Returns:
            Tuple of (score, matched_topic_ids, matched_entity_ids)
        """
        if self.ollama_available:
            return self._score_with_ollama(article, topics, entities)
        else:
            return self._score_with_keywords(article, topics, entities)
    
    def _score_with_ollama(self, article: Dict, topics: List[Dict], entities: List[Dict]) -> Tuple[float, List[int], List[int]]:
        """Score using Ollama LLM."""
        try:
            # Build the prompt
            topic_names = [t['name'] + (f" ({t['keywords']})" if t.get('keywords') else '') for t in topics]
            entity_names = []
            for e in entities:
                name = e['name']
                if e.get('aliases'):
                    name += f" (aka {e['aliases']})"
                entity_names.append(name)
            
            prompt = f"""You are a relevance scorer. Rate this article 0-100 based on how relevant it is to the user's interests.

USER'S INTERESTS:
Topics: {', '.join(topic_names) if topic_names else 'None specified'}
Entities: {', '.join(entity_names) if entity_names else 'None specified'}

ARTICLE:
Title: {article.get('title', 'Untitled')}
Description: {article.get('description', 'No description')[:500]}

SCORING RULES:
- 90-100: Directly about a named entity OR deeply covers a topic
- 70-89: Strongly related to topics/entities  
- 50-69: Tangentially related
- 0-49: Not relevant

Respond with ONLY a JSON object in this format:
{{"score": <number 0-100>, "matched_topics": [<list of matched topic names>], "matched_entities": [<list of matched entity names>]}}"""

            response = self.client.generate(
                model=current_app.config.get('OLLAMA_MODEL', 'llama3.2:3b'),
                prompt=prompt,
                options={
                    'temperature': 0.1,  # Low temperature for consistent scoring
                    'num_predict': 150
                }
            )
            
            # Parse the response
            response_text = response.get('response', '').strip()
            
            # Try to extract JSON from response
            json_match = re.search(r'\{[^}]+\}', response_text)
            if json_match:
                result = json.loads(json_match.group())
                score = float(result.get('score', 0))
                
                # Map matched names back to IDs
                matched_topic_ids = []
                for t in topics:
                    if t['name'].lower() in [m.lower() for m in result.get('matched_topics', [])]:
                        matched_topic_ids.append(t['id'])
                
                matched_entity_ids = []
                for e in entities:
                    if e['name'].lower() in [m.lower() for m in result.get('matched_entities', [])]:
                        matched_entity_ids.append(e['id'])
                
                return (min(100, max(0, score)), matched_topic_ids, matched_entity_ids)
            else:
                # Try to extract just a number
                num_match = re.search(r'\b(\d{1,3})\b', response_text)
                if num_match:
                    score = float(num_match.group(1))
                    # Fall back to keyword matching for topic/entity IDs
                    _, topic_ids, entity_ids = self._score_with_keywords(article, topics, entities)
                    return (min(100, max(0, score)), topic_ids, entity_ids)
            
            # Fallback to keyword scoring
            return self._score_with_keywords(article, topics, entities)
            
        except Exception as e:
            current_app.logger.error(f"Ollama scoring error: {e}")
            return self._score_with_keywords(article, topics, entities)
    
    def _score_with_keywords(self, article: Dict, topics: List[Dict], entities: List[Dict]) -> Tuple[float, List[int], List[int]]:
        """Fallback keyword-based scoring."""
        text = f"{article.get('title', '')} {article.get('description', '')}".lower()
        
        score = 0
        matched_topic_ids = []
        matched_entity_ids = []
        
        # Check topics
        for topic in topics:
            topic_score = 0
            keywords = [topic['name'].lower()]
            if topic.get('keywords'):
                keywords.extend([k.strip().lower() for k in topic['keywords'].split(',')])
            
            for keyword in keywords:
                if keyword in text:
                    topic_score += 20
                    if keyword in article.get('title', '').lower():
                        topic_score += 15  # Bonus for title match
            
            if topic_score > 0:
                matched_topic_ids.append(topic['id'])
                # Apply topic thumbs score as multiplier
                multiplier = 1 + (topic.get('thumbs_score', 0) * 0.1)
                score += topic_score * multiplier
        
        # Check entities
        for entity in entities:
            entity_score = 0
            names = [entity['name'].lower()]
            if entity.get('aliases'):
                names.extend([a.strip().lower() for a in entity['aliases'].split(',')])
            
            for name in names:
                if name in text:
                    entity_score += 30  # Entities are high value
                    if name in article.get('title', '').lower():
                        entity_score += 20  # Big bonus for title match
            
            if entity_score > 0:
                matched_entity_ids.append(entity['id'])
                # Apply entity thumbs score as multiplier
                multiplier = 1 + (entity.get('thumbs_score', 0) * 0.1)
                score += entity_score * multiplier
        
        # Cap at 100
        return (min(100, score), matched_topic_ids, matched_entity_ids)
    
    def batch_score(self, articles: List[Dict], topics: List[Dict], entities: List[Dict]) -> List[Tuple[float, List[int], List[int]]]:
        """Score multiple articles."""
        results = []
        for article in articles:
            result = self.score_article(article, topics, entities)
            results.append(result)
        return results


# Singleton instance
_engine = None


def get_relevance_engine() -> RelevanceEngine:
    """Get or create relevance engine instance."""
    global _engine
    if _engine is None:
        _engine = RelevanceEngine()
    return _engine


def score_articles(articles: List[Dict]) -> List[Dict]:
    """Score a list of articles and add relevance data."""
    from app.database.db import query_db
    
    engine = get_relevance_engine()
    
    # Get user's topics and entities
    topics = [dict(t) for t in query_db('SELECT * FROM topics')]
    entities = [dict(e) for e in query_db('SELECT * FROM entities')]
    
    scored_articles = []
    for article in articles:
        score, topic_ids, entity_ids = engine.score_article(article, topics, entities)
        article['relevance_score'] = score
        article['matched_topics'] = json.dumps(topic_ids)
        article['matched_entities'] = json.dumps(entity_ids)
        scored_articles.append(article)
    
    return scored_articles

