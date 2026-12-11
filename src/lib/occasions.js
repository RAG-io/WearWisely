// Occasion data and search-link helpers.

// Occasions and their retailer searches
export const OCCASIONS = [
  {
    id: 'casual',
    label: 'Casual / Everyday',
    icon: '☕',
    keywords: ['casual', 'everyday', 'weekend', 'relaxed'],
    searchTerms: {
      amazon: 'casual men clothing',
      flipkart: 'casual men wear',
      hnm: 'men casual',
      myntra: 'men casual wear',
      ajio: 'men casual',
    }
  },
  {
    id: 'formal',
    label: 'Formal / Office',
    icon: '👔',
    keywords: ['formal', 'office', 'business', 'work', 'professional'],
    searchTerms: {
      amazon: 'formal men shirts trousers',
      flipkart: 'formal men wear office',
      hnm: 'men formal',
      myntra: 'men formal wear',
      ajio: 'men formal shirts',
    }
  },
  {
    id: 'party',
    label: 'Party / Night Out',
    icon: '🎉',
    keywords: ['party', 'night out', 'club', 'evening', 'smart casual'],
    searchTerms: {
      amazon: 'party wear men shirts',
      flipkart: 'party wear men',
      hnm: 'men party',
      myntra: 'men party wear',
      ajio: 'men party shirts',
    }
  },
  {
    id: 'wedding',
    label: 'Wedding / Festive',
    icon: '💒',
    keywords: ['wedding', 'festive', 'ethnic', 'traditional', 'ceremony'],
    searchTerms: {
      amazon: 'wedding wear men sherwani kurta',
      flipkart: 'ethnic wear men wedding',
      hnm: 'men occasion',
      myntra: 'men ethnic wear wedding',
      ajio: 'men kurta sherwani',
    }
  },
  {
    id: 'summer',
    label: 'Summer / Beach',
    icon: '🏖️',
    keywords: ['summer', 'beach', 'vacation', 'holiday', 'linen', 'shorts'],
    searchTerms: {
      amazon: 'summer men shorts linen shirts',
      flipkart: 'summer wear men',
      hnm: 'men summer',
      myntra: 'men summer wear',
      ajio: 'men linen shirts shorts',
    }
  },
  {
    id: 'winter',
    label: 'Winter / Cold Weather',
    icon: '🧥',
    keywords: ['winter', 'jacket', 'coat', 'sweater', 'hoodie', 'warm'],
    searchTerms: {
      amazon: 'winter men jackets sweaters',
      flipkart: 'winter wear men jackets',
      hnm: 'men winter jackets',
      myntra: 'men winter wear',
      ajio: 'men jackets sweaters',
    }
  },
  {
    id: 'active',
    label: 'Active / Sports',
    icon: '🏃',
    keywords: ['active', 'sports', 'gym', 'workout', 'running', 'athletic'],
    searchTerms: {
      amazon: 'activewear men gym clothing',
      flipkart: 'sportswear men gym',
      hnm: 'men sport',
      myntra: 'men activewear',
      ajio: 'men sportswear',
    }
  },
  {
    id: 'smart-casual',
    label: 'Smart Casual',
    icon: '✨',
    keywords: ['smart casual', 'chinos', 'blazer', 'polo', 'loafers'],
    searchTerms: {
      amazon: 'smart casual men chinos blazer',
      flipkart: 'smart casual men',
      hnm: 'men smart casual',
      myntra: 'men smart casual',
      ajio: 'men chinos blazer',
    }
  },
];

// Retailer base URLs for search
export const RETAILER_URLS = {
  amazon: 'https://www.amazon.in/s?k=',
  flipkart: 'https://www.flipkart.com/search?q=',
  hnm: 'https://www2.hm.com/en_in/search-results.html?q=',
  myntra: 'https://www.myntra.com/search?q=',
  ajio: 'https://www.ajio.com/search?q=',
};

// Build search URL for a retailer and occasion
export function buildSearchUrl(retailer, searchTerm) {
  const base = RETAILER_URLS[retailer];
  if (!base) return null;
  const encoded = encodeURIComponent(searchTerm);
  return `${base}${encoded}`;
}

// Get all search URLs for an occasion
export function getOccasionUrls(occasionId) {
  const occasion = OCCASIONS.find(o => o.id === occasionId);
  if (!occasion) return {};
  const urls = {};
  for (const [retailer, term] of Object.entries(occasion.searchTerms)) {
    urls[retailer] = buildSearchUrl(retailer, term);
  }
  return urls;
}

// Retailer display info
export const RETAILER_INFO = {
  amazon: { label: 'Amazon', icon: '🛒', color: '#FF9900' },
  flipkart: { label: 'Flipkart', icon: '🛍️', color: '#2874F0' },
  hnm: { label: 'H&M', icon: '🏪', color: '#E62429' },
  myntra: { label: 'Myntra', icon: '🛍️', color: '#E91E63' },
  ajio: { label: 'AJIO', icon: '🛍️', color: '#000000' },
};