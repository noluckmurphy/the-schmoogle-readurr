"""Content fetchers for RSS, Reddit, and web scraping."""
import feedparser
import praw
import requests
from bs4 import BeautifulSoup
from datetime import datetime
from typing import Optional, Dict, List, Any
from flask import current_app
from urllib.parse import urljoin, urlparse
import re
import time
import random
from threading import Lock


class RateLimiter:
    """
    Rate limiter to prevent triggering bot detection.
    Tracks requests per domain and enforces delays.
    """
    
    def __init__(self):
        self._domain_last_request: Dict[str, float] = {}
        self._global_request_times: List[float] = []
        self._lock = Lock()
    
    def _get_delay_range(self) -> tuple:
        """Get configured delay range from Flask config or use defaults."""
        try:
            min_delay = current_app.config.get('REQUEST_DELAY_MIN', 1.5)
            max_delay = current_app.config.get('REQUEST_DELAY_MAX', 3.5)
            return (min_delay, max_delay)
        except RuntimeError:
            # Outside of app context, use defaults
            return (1.5, 3.5)
    
    def _get_max_requests_per_minute(self) -> int:
        """Get configured max requests per minute."""
        try:
            return current_app.config.get('MAX_REQUESTS_PER_MINUTE', 20)
        except RuntimeError:
            return 20
    
    def wait_for_domain(self, url: str) -> None:
        """
        Wait appropriate time before making a request to a domain.
        Implements randomized delays to appear more human-like.
        
        Note: Sleep is performed outside the lock to allow concurrent
        request processing for different domains.
        """
        domain = urlparse(url).netloc
        min_delay, max_delay = self._get_delay_range()
        
        sleep_time = 0.0
        
        with self._lock:
            now = time.time()
            
            # Check global rate limit (requests per minute)
            max_rpm = self._get_max_requests_per_minute()
            minute_ago = now - 60
            self._global_request_times = [t for t in self._global_request_times if t > minute_ago]
            
            if len(self._global_request_times) >= max_rpm:
                # Calculate wait time until we're under the limit
                wait_until = self._global_request_times[0] + 60
                global_wait = wait_until - now
                if global_wait > 0:
                    self._log(f"Global rate limit reached, need to wait {global_wait:.1f}s")
                    sleep_time = max(sleep_time, global_wait)
            
            # Check per-domain delay (only if we've seen this domain before)
            if domain in self._domain_last_request:
                last_request = self._domain_last_request[domain]
                elapsed = now - last_request
                
                # Calculate randomized delay (jitter makes it look more natural)
                target_delay = random.uniform(min_delay, max_delay)
                
                if elapsed < target_delay:
                    domain_wait = target_delay - elapsed
                    self._log(f"Rate limiting {domain}: need to wait {domain_wait:.1f}s")
                    sleep_time = max(sleep_time, domain_wait)
            
            # Record this request at the time we'll actually make it
            # This "reserves" the slot so other threads see the correct timing
            request_time = now + sleep_time if sleep_time > 0 else now
            self._domain_last_request[domain] = request_time
            self._global_request_times.append(request_time)
        
        # Sleep OUTSIDE the lock to allow concurrent request processing
        if sleep_time > 0:
            time.sleep(sleep_time)
    
    def _log(self, message: str) -> None:
        """Log rate limiting activity."""
        try:
            current_app.logger.debug(f"RateLimiter: {message}")
        except RuntimeError:
            pass  # Outside app context


# Global rate limiter instance
_rate_limiter = RateLimiter()


class BaseFetcher:
    """Base class for content fetchers."""
    
    def fetch(self, source: Dict) -> List[Dict]:
        """Fetch articles from a source. Override in subclasses."""
        raise NotImplementedError


class RSSFetcher(BaseFetcher):
    """Fetch articles from RSS/Atom feeds."""
    
    def fetch(self, source: Dict) -> List[Dict]:
        """Parse RSS feed and return articles."""
        articles = []
        try:
            feed = feedparser.parse(source['url'])
            
            # Log feed parsing status
            if feed.bozo:
                current_app.logger.warning(f"RSS feed {source['url']} had parsing issues: {feed.bozo_exception}")
            
            current_app.logger.info(f"RSS feed '{source.get('name', source['url'])}' returned {len(feed.entries)} entries")
            
            for entry in feed.entries[:current_app.config.get('MAX_ARTICLES_PER_FETCH', 50)]:
                article = {
                    'url': entry.get('link', ''),
                    'title': entry.get('title', 'Untitled'),
                    'description': self._get_description(entry),
                    'image_url': self._get_image(entry),
                    'published_at': self._parse_date(entry),
                    'source_id': source['id']
                }
                if article['url']:
                    articles.append(article)
                else:
                    current_app.logger.debug(f"Skipped entry with no URL: {entry.get('title', 'Untitled')}")
                    
        except Exception as e:
            current_app.logger.error(f"RSS fetch error for {source['url']}: {e}")
            
        return articles
    
    def _get_description(self, entry) -> str:
        """Extract description from entry."""
        desc = entry.get('summary', entry.get('description', ''))
        # Strip HTML tags for clean text
        return re.sub(r'<[^>]+>', '', desc)[:500]
    
    def _get_image(self, entry) -> Optional[str]:
        """Extract image URL from entry."""
        # Check media content
        if hasattr(entry, 'media_content') and entry.media_content:
            for media in entry.media_content:
                if media.get('type', '').startswith('image'):
                    return media.get('url')
        
        # Check media thumbnail
        if hasattr(entry, 'media_thumbnail') and entry.media_thumbnail:
            return entry.media_thumbnail[0].get('url')
        
        # Check enclosures
        if hasattr(entry, 'enclosures') and entry.enclosures:
            for enc in entry.enclosures:
                if enc.get('type', '').startswith('image'):
                    return enc.get('href')
        
        # Try to find image in content
        content = entry.get('content', [{}])[0].get('value', '') if entry.get('content') else ''
        content = content or entry.get('summary', '')
        img_match = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', content)
        if img_match:
            return img_match.group(1)
        
        return None
    
    def _parse_date(self, entry) -> Optional[datetime]:
        """Parse publication date from entry."""
        if hasattr(entry, 'published_parsed') and entry.published_parsed:
            return datetime(*entry.published_parsed[:6])
        if hasattr(entry, 'updated_parsed') and entry.updated_parsed:
            return datetime(*entry.updated_parsed[:6])
        return None


class RedditFetcher(BaseFetcher):
    """Fetch posts from Reddit using PRAW."""
    
    def __init__(self):
        self._reddit = None
    
    @property
    def reddit(self):
        """Lazy-load Reddit client."""
        if self._reddit is None:
            client_id = current_app.config.get('REDDIT_CLIENT_ID')
            client_secret = current_app.config.get('REDDIT_CLIENT_SECRET')
            user_agent = current_app.config.get('REDDIT_USER_AGENT')
            
            if client_id and client_secret:
                self._reddit = praw.Reddit(
                    client_id=client_id,
                    client_secret=client_secret,
                    user_agent=user_agent
                )
            else:
                current_app.logger.warning("Reddit credentials not configured")
        return self._reddit
    
    def fetch(self, source: Dict) -> List[Dict]:
        """Fetch posts from a subreddit."""
        if not self.reddit:
            return []
        
        articles = []
        try:
            # Extract subreddit name from URL
            subreddit_name = self._extract_subreddit(source['url'])
            if not subreddit_name:
                return []
            
            subreddit = self.reddit.subreddit(subreddit_name)
            
            # Get hot posts (mix of new and popular)
            for post in subreddit.hot(limit=current_app.config.get('MAX_ARTICLES_PER_FETCH', 50)):
                # Skip stickied posts and self posts without content
                if post.stickied:
                    continue
                
                article = {
                    'url': f"https://reddit.com{post.permalink}" if post.is_self else post.url,
                    'title': post.title,
                    'description': self._get_description(post),
                    'image_url': self._get_image(post),
                    'published_at': datetime.fromtimestamp(post.created_utc),
                    'source_id': source['id']
                }
                articles.append(article)
                
        except Exception as e:
            current_app.logger.error(f"Reddit fetch error for {source['url']}: {e}")
            
        return articles
    
    def _extract_subreddit(self, url: str) -> Optional[str]:
        """Extract subreddit name from URL."""
        # Match r/subreddit or reddit.com/r/subreddit
        match = re.search(r'(?:reddit\.com/)?r/([a-zA-Z0-9_]+)', url)
        return match.group(1) if match else None
    
    def _get_description(self, post) -> str:
        """Get post description/selftext."""
        if post.is_self and post.selftext:
            return post.selftext[:500]
        return f"Score: {post.score} | Comments: {post.num_comments}"
    
    def _get_image(self, post) -> Optional[str]:
        """Get post image/thumbnail."""
        # Check for direct image
        if hasattr(post, 'url') and any(post.url.endswith(ext) for ext in ['.jpg', '.jpeg', '.png', '.gif', '.webp']):
            return post.url
        
        # Check preview images
        if hasattr(post, 'preview') and post.preview:
            images = post.preview.get('images', [])
            if images:
                return images[0].get('source', {}).get('url')
        
        # Check thumbnail
        if hasattr(post, 'thumbnail') and post.thumbnail not in ['self', 'default', 'nsfw', 'spoiler', '']:
            return post.thumbnail
        
        return None


class WebFetcher(BaseFetcher):
    """Fetch articles from arbitrary web pages using BeautifulSoup."""
    
    # Rotate user agents to appear more natural
    USER_AGENTS = [
        'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Safari/605.1.15',
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0',
        'Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:121.0) Gecko/20100101 Firefox/121.0',
    ]
    
    def _get_headers(self) -> Dict[str, str]:
        """Get request headers with randomized user agent."""
        return {
            'User-Agent': random.choice(self.USER_AGENTS),
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'DNT': '1',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
        }
    
    def _rate_limited_get(self, url: str, timeout: int = 15) -> requests.Response:
        """Make a rate-limited GET request."""
        _rate_limiter.wait_for_domain(url)
        return requests.get(url, headers=self._get_headers(), timeout=timeout)
    
    def fetch(self, source: Dict) -> List[Dict]:
        """Fetch and parse a web page."""
        articles = []
        try:
            # Download the page (rate-limited)
            response = self._rate_limited_get(source['url'], timeout=15)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html5lib')
            
            # Extract main page metadata
            main_article = self._extract_article_data(soup, source['url'], source['id'])
            if main_article and main_article.get('title'):
                articles.append(main_article)
            
            # Try to find article links on the page for blogs/news sites
            additional = self._find_article_links(source, soup)
            articles.extend(additional)
                
        except Exception as e:
            current_app.logger.error(f"Web fetch error for {source['url']}: {e}")
            
        return articles
    
    def _extract_article_data(self, soup: BeautifulSoup, url: str, source_id: int) -> Dict:
        """Extract article data from a page."""
        article = {
            'url': url,
            'source_id': source_id,
            'title': None,
            'description': None,
            'image_url': None,
            'published_at': None
        }
        
        # Get title - try Open Graph first, then Twitter, then page title
        og_title = soup.find('meta', property='og:title')
        twitter_title = soup.find('meta', attrs={'name': 'twitter:title'})
        page_title = soup.find('title')
        
        if og_title and og_title.get('content'):
            article['title'] = og_title['content']
        elif twitter_title and twitter_title.get('content'):
            article['title'] = twitter_title['content']
        elif page_title:
            article['title'] = page_title.get_text().strip()
        
        # Get description
        og_desc = soup.find('meta', property='og:description')
        twitter_desc = soup.find('meta', attrs={'name': 'twitter:description'})
        meta_desc = soup.find('meta', attrs={'name': 'description'})
        
        if og_desc and og_desc.get('content'):
            article['description'] = og_desc['content'][:500]
        elif twitter_desc and twitter_desc.get('content'):
            article['description'] = twitter_desc['content'][:500]
        elif meta_desc and meta_desc.get('content'):
            article['description'] = meta_desc['content'][:500]
        else:
            # Try to get first paragraph
            first_p = soup.find('article')
            if first_p:
                first_p = first_p.find('p')
            if not first_p:
                first_p = soup.find('p')
            if first_p:
                article['description'] = first_p.get_text().strip()[:500]
        
        # Get image
        og_image = soup.find('meta', property='og:image')
        twitter_image = soup.find('meta', attrs={'name': 'twitter:image'})
        
        if og_image and og_image.get('content'):
            article['image_url'] = og_image['content']
        elif twitter_image and twitter_image.get('content'):
            article['image_url'] = twitter_image['content']
        
        # Get published date
        article['published_at'] = self._extract_date(soup)
        
        return article
    
    def _extract_date(self, soup: BeautifulSoup) -> Optional[datetime]:
        """Try to extract publication date from various sources."""
        from dateutil.parser import parse
        
        # Try common meta tags
        date_tags = [
            ('meta', {'property': 'article:published_time'}),
            ('meta', {'name': 'date'}),
            ('meta', {'name': 'pubdate'}),
            ('meta', {'name': 'publish-date'}),
            ('time', {'datetime': True}),
        ]
        
        for tag, attrs in date_tags:
            element = soup.find(tag, attrs)
            if element:
                date_str = element.get('content') or element.get('datetime')
                if date_str:
                    try:
                        return parse(date_str)
                    except:
                        pass
        
        return None
    
    def _find_article_links(self, source: Dict, soup: BeautifulSoup) -> List[Dict]:
        """Find additional article links on a page (for blogs/news sites)."""
        articles = []
        base_domain = urlparse(source['url']).netloc
        
        try:
            # Find links that look like articles
            seen_urls = set()
            
            for link in soup.find_all('a', href=True)[:50]:  # Limit to first 50 links
                href = link['href']
                full_url = urljoin(source['url'], href)
                
                # Only follow links on same domain
                if urlparse(full_url).netloc != base_domain:
                    continue
                
                # Skip if we've seen this URL
                if full_url in seen_urls:
                    continue
                seen_urls.add(full_url)
                
                # Skip common non-article patterns
                skip_patterns = ['#', 'javascript:', 'mailto:', '/tag/', '/category/', 
                               '/author/', '/page/', '/search', '/login', '/signup',
                               '/about', '/contact', '/privacy', '/terms']
                if any(skip in full_url.lower() for skip in skip_patterns):
                    continue
                
                # Check if it looks like an article URL
                article_patterns = [r'/\d{4}/', r'/blog/', r'/article/', r'/post/', 
                                   r'/news/', r'/story/', r'-\d+$', r'/p/']
                if any(re.search(pattern, full_url) for pattern in article_patterns):
                    try:
                        # Fetch the linked article (rate-limited)
                        response = self._rate_limited_get(full_url, timeout=10)
                        if response.status_code == 200:
                            article_soup = BeautifulSoup(response.text, 'html5lib')
                            article = self._extract_article_data(article_soup, full_url, source['id'])
                            if article and article.get('title'):
                                articles.append(article)
                                
                            # Limit additional articles
                            if len(articles) >= 10:
                                break
                    except Exception as e:
                        current_app.logger.debug(f"Failed to fetch article link {full_url}: {e}")
                        
        except Exception as e:
            current_app.logger.error(f"Error finding article links: {e}")
            
        return articles


def get_fetcher(source_type: str) -> BaseFetcher:
    """Factory function to get appropriate fetcher."""
    fetchers = {
        'rss': RSSFetcher(),
        'reddit': RedditFetcher(),
        'web': WebFetcher()
    }
    return fetchers.get(source_type, RSSFetcher())


def fetch_all_sources() -> List[Dict]:
    """Fetch articles from all active sources with rate limiting."""
    from app.database.db import query_db, update_db
    
    sources = query_db('SELECT * FROM sources WHERE is_active = 1')
    all_articles = []
    
    # Get delay between sources from config
    try:
        delay_between_sources = current_app.config.get('REQUEST_DELAY_BETWEEN_SOURCES', 2.0)
    except RuntimeError:
        delay_between_sources = 2.0
    
    for i, source in enumerate(sources):
        source_dict = dict(source)
        
        # Add delay between sources (not before the first one)
        if i > 0 and source_dict['source_type'] == 'web':
            # Add jittered delay for web sources to appear more natural
            jittered_delay = delay_between_sources + random.uniform(0, 1.0)
            current_app.logger.debug(f"Waiting {jittered_delay:.1f}s before fetching next source")
            time.sleep(jittered_delay)
        
        fetcher = get_fetcher(source_dict['source_type'])
        articles = fetcher.fetch(source_dict)
        all_articles.extend(articles)
        
        # Update last checked timestamp
        update_db(
            'UPDATE sources SET last_checked_at = CURRENT_TIMESTAMP WHERE id = ?',
            [source_dict['id']]
        )
        
        current_app.logger.info(f"Fetched {len(articles)} articles from {source_dict.get('name', source_dict['url'])}")
    
    return all_articles