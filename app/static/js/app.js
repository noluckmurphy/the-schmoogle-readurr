/**
 * The Schmoogle Readurr - Frontend JavaScript
 */

// ============================================
// Global State
// ============================================

let isRefreshing = false;
let currentOffset = 0;
const ARTICLES_PER_PAGE = 20;

// ============================================
// Toast Notifications
// ============================================

window.showToast = function(message, type = 'info') {
    const container = document.getElementById('toast-container');
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = message;
    container.appendChild(toast);
    
    setTimeout(() => {
        toast.style.opacity = '0';
        toast.style.transform = 'translateX(100%)';
        setTimeout(() => toast.remove(), 300);
    }, 3000);
};

// ============================================
// Refresh Functionality
// ============================================

window.triggerRefresh = async function() {
    if (isRefreshing) return;
    
    const btn = document.getElementById('refresh-btn');
    isRefreshing = true;
    btn.classList.add('loading');
    
    try {
        const response = await fetch('/api/refresh', { method: 'POST' });
        const result = await response.json();
        
        if (result.success) {
            showToast(`Found ${result.articles_new} new articles`, 'success');
            // Reload articles if on feed page
            if (typeof window.loadArticles === 'function') {
                window.loadArticles();
            }
            updateStats();
        } else {
            showToast(result.error || 'Refresh failed', 'error');
        }
    } catch (err) {
        showToast('Failed to refresh content', 'error');
    } finally {
        isRefreshing = false;
        btn.classList.remove('loading');
    }
};

// Bind refresh button
document.addEventListener('DOMContentLoaded', function() {
    const refreshBtn = document.getElementById('refresh-btn');
    if (refreshBtn) {
        refreshBtn.addEventListener('click', window.triggerRefresh);
    }
    
    // Load initial stats
    updateStats();
});

// ============================================
// Stats Display
// ============================================

async function updateStats() {
    try {
        const response = await fetch('/api/stats');
        const stats = await response.json();
        
        const unreadEl = document.querySelector('.unread-count');
        if (unreadEl && stats.articles) {
            unreadEl.textContent = stats.articles.unread || 0;
        }
    } catch (err) {
        console.error('Failed to load stats:', err);
    }
}

// ============================================
// Articles Feed
// ============================================

window.loadArticles = async function(offset = 0, showVisited = false, append = false) {
    const grid = document.getElementById('articles-grid');
    const loading = document.getElementById('loading-state');
    const empty = document.getElementById('empty-state');
    const loadMore = document.getElementById('load-more-container');
    
    if (!grid) return;
    
    if (!append) {
        grid.innerHTML = '';
        loading.style.display = 'flex';
    }
    
    try {
        const params = new URLSearchParams({
            limit: ARTICLES_PER_PAGE,
            offset: offset,
            show_visited: showVisited
        });
        
        const response = await fetch(`/api/articles?${params}`);
        const articles = await response.json();
        
        loading.style.display = 'none';
        
        if (articles.length === 0 && offset === 0) {
            empty.style.display = 'flex';
            loadMore.style.display = 'none';
            return;
        }
        
        empty.style.display = 'none';
        
        // Render articles
        const html = articles.map((article, index) => {
            // First article is lead, next 2 are secondary, rest are small
            let cardClass = 'article-card';
            if (offset === 0 && index === 0) {
                cardClass += ' lead';
            } else if (offset === 0 && index < 3) {
                cardClass += ' secondary';
            } else {
                cardClass += ' small';
            }
            
            if (article.is_visited) {
                cardClass += ' visited';
            }
            
            return renderArticleCard(article, cardClass);
        }).join('');
        
        if (append) {
            grid.innerHTML += html;
        } else {
            grid.innerHTML = html;
        }
        
        currentOffset = offset + articles.length;
        
        // Show/hide load more button
        if (articles.length >= ARTICLES_PER_PAGE) {
            loadMore.style.display = 'flex';
        } else {
            loadMore.style.display = 'none';
        }
        
        // Update stats
        updateStats();
        
    } catch (err) {
        loading.style.display = 'none';
        showToast('Failed to load articles', 'error');
    }
};

function renderArticleCard(article, cardClass) {
    const relevanceClass = article.relevance_score >= 70 ? 'high' : 
                          article.relevance_score >= 50 ? 'medium' : '';
    
    const imageHtml = article.image_url ? 
        `<img src="${escapeHtml(article.image_url)}" alt="" class="article-image" loading="lazy" onerror="this.parentElement.innerHTML='<div class=\\'article-image-placeholder\\'><svg viewBox=\\'0 0 24 24\\' fill=\\'none\\' stroke=\\'currentColor\\'><path d=\\'M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z\\'/></svg></div>'">` :
        `<div class="article-image-placeholder"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor"><path d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z"/></svg></div>`;
    
    return `
        <article class="${cardClass}" data-id="${article.id}">
            <div class="article-image-container">
                ${imageHtml}
            </div>
            <div class="article-content">
                <div class="article-meta">
                    <span class="article-source">${escapeHtml(article.source_name || 'Unknown')}</span>
                    <span class="relevance-badge ${relevanceClass}">${Math.round(article.relevance_score)}%</span>
                </div>
                <h2 class="article-title">
                    <a href="${escapeHtml(article.url)}" target="_blank" onclick="markVisited(${article.id})">${escapeHtml(article.title)}</a>
                </h2>
                <p class="article-description">${escapeHtml(article.description || '')}</p>
                <div class="article-actions">
                    <button class="btn-icon btn-thumb-up" onclick="feedbackArticle(${article.id}, 'up')" title="More like this">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 9V5a3 3 0 00-3-3l-4 9v11h11.28a2 2 0 002-1.7l1.38-9a2 2 0 00-2-2.3H14zM7 22H4a2 2 0 01-2-2v-7a2 2 0 012-2h3"/></svg>
                    </button>
                    <button class="btn-icon btn-thumb-down" onclick="feedbackArticle(${article.id}, 'down')" title="Less like this">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M10 15v4a3 3 0 003 3l4-9V2H5.72a2 2 0 00-2 1.7l-1.38 9a2 2 0 002 2.3H10zM17 2h3a2 2 0 012 2v7a2 2 0 01-2 2h-3"/></svg>
                    </button>
                </div>
            </div>
        </article>
    `;
}

// ============================================
// Article Interactions
// ============================================

window.markVisited = async function(articleId) {
    try {
        await fetch(`/api/articles/${articleId}/visit`, { method: 'POST' });
        
        // Update UI
        const card = document.querySelector(`.article-card[data-id="${articleId}"]`);
        if (card) {
            card.classList.add('visited');
        }
        
        updateStats();
    } catch (err) {
        console.error('Failed to mark as visited:', err);
    }
};

window.feedbackArticle = async function(articleId, direction) {
    try {
        await fetch(`/api/articles/${articleId}/feedback`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ direction })
        });
        
        showToast(direction === 'up' ? 'Got it! Showing more like this.' : 'Noted! Showing less like this.', 'success');
    } catch (err) {
        showToast('Failed to save feedback', 'error');
    }
};

// ============================================
// Utility Functions
// ============================================

function escapeHtml(text) {
    if (!text) return '';
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// Keyboard shortcuts
document.addEventListener('keydown', function(e) {
    // 'R' to refresh
    if (e.key === 'r' && !e.ctrlKey && !e.metaKey && !e.altKey) {
        const activeElement = document.activeElement;
        if (activeElement.tagName !== 'INPUT' && activeElement.tagName !== 'TEXTAREA') {
            e.preventDefault();
            window.triggerRefresh();
        }
    }
});

