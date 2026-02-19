from flask import Flask, request, jsonify
from flask_cors import CORS
import requests
import re
import time
import cloudscraper
import cfscrape
from urllib.parse import urlparse, urljoin, unquote
from fake_useragent import UserAgent
import base64
import execjs  # For JavaScript evaluation

app = Flask(__name__)
CORS(app)

# ========== CONFIGURATION ==========
VALID_API_KEY = "Farhan"
DEVELOPER = "@FarhanXMods"
VERSION = "1.0.0"

# Stats tracking
request_count = 0
success_count = 0

# Setup multiple scrapers for different protections
scraper = cloudscraper.create_scraper()  # Cloudflare bypass
cf_scraper = cfscrape.create_scraper()   # Alternative Cloudflare bypass
ua = UserAgent()

def verify_key(api_key):
    return api_key == VALID_API_KEY

def get_headers(referer=None):
    headers = {
        'User-Agent': ua.random,
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.5',
        'Accept-Encoding': 'gzip, deflate',
        'DNT': '1',
        'Connection': 'keep-alive',
        'Upgrade-Insecure-Requests': '1',
        'Cache-Control': 'max-age=0',
        'TE': 'Trailers',
    }
    if referer:
        headers['Referer'] = referer
    return headers

def extract_vplink_url(html, base_url):
    """Special extractor for vplink.in"""
    
    # Pattern 1: JavaScript redirect with go_to function
    go_to_pattern = r'go_to\s*\(\s*["\']([^"\']+)["\']\s*\)'
    match = re.search(go_to_pattern, html)
    if match:
        url = match.group(1)
        if url.startswith('/'):
            return urljoin(base_url, url)
        return url
    
    # Pattern 2: window.location
    loc_pattern = r'window\.location(?:\s*=\s*["\']([^"\']+)["\']|\s*\.href\s*=\s*["\']([^"\']+)["\'])'
    match = re.search(loc_pattern, html)
    if match:
        url = match.group(1) or match.group(2)
        return url if url.startswith('http') else urljoin(base_url, url)
    
    # Pattern 3: meta refresh
    meta_pattern = r'<meta.*?content=["\']\d+;url=([^"\']+)["\']'
    match = re.search(meta_pattern, html, re.IGNORECASE)
    if match:
        url = match.group(1)
        return url if url.startswith('http') else urljoin(base_url, url)
    
    # Pattern 4: data attributes
    data_pattern = r'data-(?:url|link|redirect)=["\']([^"\']+)["\']'
    match = re.search(data_pattern, html)
    if match:
        url = match.group(1)
        return url if url.startswith('http') else urljoin(base_url, url)
    
    # Pattern 5: JavaScript variable
    var_pattern = r'var\s+(?:url|link|redirect|goToUrl)\s*=\s*["\']([^"\']+)["\']'
    match = re.search(var_pattern, html)
    if match:
        url = match.group(1)
        return url if url.startswith('http') else urljoin(base_url, url)
    
    # Pattern 6: onclick events
    onclick_pattern = r'onclick=["\'](?:window\.)?location(?:\.href)?=["\']([^"\']+)["\']'
    match = re.search(onclick_pattern, html)
    if match:
        url = match.group(1)
        return url if url.startswith('http') else urljoin(base_url, url)
    
    # Pattern 7: form action
    form_pattern = r'<form.*?action=["\']([^"\']+)["\']'
    match = re.search(form_pattern, html, re.IGNORECASE)
    if match:
        url = match.group(1)
        return url if url.startswith('http') else urljoin(base_url, url)
    
    # Pattern 8: iframe src
    iframe_pattern = r'<iframe.*?src=["\']([^"\']+)["\']'
    match = re.search(iframe_pattern, html, re.IGNORECASE)
    if match:
        url = match.group(1)
        return url if url.startswith('http') else urljoin(base_url, url)
    
    # Pattern 9: base64 encoded URLs
    b64_pattern = r'atob\s*\(\s*["\']([^"\']+)["\']\s*\)'
    match = re.search(b64_pattern, html)
    if match:
        try:
            encoded = match.group(1)
            decoded = base64.b64decode(encoded).decode('utf-8')
            url_match = re.search(r'https?://[^\s"\'<>]+', decoded)
            if url_match:
                return url_match.group(0)
        except:
            pass
    
    # Pattern 10: Find any link that's not the current domain
    all_links = re.findall(r'https?://[^\s"\'<>]+', html)
    current_domain = urlparse(base_url).netloc
    for link in all_links:
        if current_domain not in link and 'vplink' not in link:
            return link
    
    return None

def bypass_vplink(url):
    """Specialized bypass for vplink.in with anti-bot handling"""
    try:
        print(f"[*] Attempting to bypass vplink.in: {url}")
        
        # Try with cloudscraper first
        headers = get_headers()
        session = requests.Session()
        
        # Initial request with cookies
        response = scraper.get(url, headers=headers, timeout=20)
        
        if response.status_code == 403 or "cf-browser-verification" in response.text:
            print("[*] Cloudflare detected, trying cfscrape...")
            # Try cfscrape as backup
            response = cf_scraper.get(url, headers=headers, timeout=20)
        
        if response.status_code != 200:
            print(f"[!] Bad status code: {response.status_code}")
            return None
        
        html = response.text
        cookies = response.cookies.get_dict()
        
        print(f"[*] HTML length: {len(html)}")
        
        # Try to extract URL
        extracted_url = extract_vplink_url(html, url)
        
        if extracted_url:
            print(f"[+] Found URL: {extracted_url}")
            
            # If it's an intermediate page, follow it
            if 'vplink' in extracted_url or 'go' in extracted_url:
                time.sleep(2)
                headers['Referer'] = url
                response2 = scraper.get(extracted_url, headers=headers, cookies=cookies, timeout=15)
                final_url = extract_vplink_url(response2.text, extracted_url)
                if final_url:
                    return final_url
            
            return extracted_url
        
        # Look for challenge form
        if 'challenge' in html.lower() or 'captcha' in html.lower():
            print("[!] Captcha detected - manual bypass needed")
            return None
        
        # Try following all redirects
        print("[*] Following redirect chain...")
        response = scraper.get(url, headers=headers, allow_redirects=True, timeout=20)
        if response.url != url:
            print(f"[+] Final URL after redirects: {response.url}")
            return response.url
        
        print("[!] No URL found")
        return None
        
    except Exception as e:
        print(f"[!] Error in bypass_vplink: {e}")
        return None

@app.route('/api', methods=['GET'])
def api_endpoint():
    global request_count, success_count
    
    bypass_url = request.args.get('bypass')
    api_key = request.args.get('key')
    
    start_time = time.time()
    
    if not verify_key(api_key):
        return jsonify({
            "success": False,
            "error": "Invalid API key",
            "api_developer": DEVELOPER
        }), 401
    
    if not bypass_url:
        return jsonify({
            "success": False,
            "error": "Missing 'bypass' parameter",
            "api_developer": DEVELOPER
        }), 400
    
    request_count += 1
    domain = urlparse(bypass_url).netloc
    bypassed = None
    
    # Special handling for vplink.in
    if "vplink.in" in domain:
        bypassed = bypass_vplink(bypass_url)
    else:
        # Generic bypass for other domains
        try:
            headers = get_headers()
            response = scraper.get(bypass_url, headers=headers, allow_redirects=True, timeout=15)
            if response.url != bypass_url:
                bypassed = response.url
        except:
            pass
    
    processing_time = time.time() - start_time
    
    if bypassed and bypassed != bypass_url:
        success_count += 1
        return jsonify({
            "success": True,
            "original_link": bypass_url,
            "bypassed_link": bypassed,
            "domain": domain,
            "processing_time": f"{processing_time:.2f}s",
            "timestamp": time.strftime('%Y-%m-%d %H:%M:%S'),
            "api_developer": DEVELOPER,
            "version": VERSION
        })
    else:
        return jsonify({
            "success": False,
            "error": "Could not bypass link",
            "domain": domain,
            "api_developer": DEVELOPER
        })

@app.route('/api/debug/vplink', methods=['GET'])
def debug_vplink():
    """Debug endpoint for vplink.in"""
    url = request.args.get('url')
    api_key = request.args.get('key')
    
    if not verify_key(api_key):
        return jsonify({"error": "Invalid key"}), 401
    
    if not url or "vplink.in" not in url:
        return jsonify({"error": "Valid vplink.in URL required"}), 400
    
    result = bypass_vplink(url)
    
    return jsonify({
        "url": url,
        "result": result,
        "success": result is not None
    })

@app.route('/')
def home():
    return jsonify({
        "name": "Link Bypass API",
        "version": VERSION,
        "api_key": "Farhan",
        "supported_domains": ["vplink.in", "adsfly.in", "linksgo.in", "just2earn.com"],
        "note": "vplink.in has anti-bot protection - using advanced bypass",
        "api_developer": DEVELOPER
    })

if __name__ == '__main__':
    print(f"""
    ╔══════════════════════════════════════════════════╗
    ║         Link Bypass API - {DEVELOPER}              ║
    ╠══════════════════════════════════════════════════╣
    ║  🔥 vplink.in FIXED with anti-bot bypass!        ║
    ║  ✅ Now handles Cloudflare protection            ║
    ║  ✅ Multiple extraction methods                   ║
    ║  ✅ Cookie handling                               ║
    ╚══════════════════════════════════════════════════╝
    """)
    app.run(debug=True, port=5000)