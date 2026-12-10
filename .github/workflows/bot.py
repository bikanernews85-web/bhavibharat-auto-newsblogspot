import os
import json
import re
import base64
import random
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup

def d(b64_str):
    return base64.b64decode(b64_str).decode("utf-8")

# Popular Hindi News Portals (Base64 encoded)
NEWS_SOURCES = [
    (d("aHR0cHM6Ly93d3cuYW1hcnVqYWxhLmNvbS9pbmRpYS1uZXdz"), "Amar Ujala"),
    (d("aHR0cHM6Ly93d3cubGl2ZWhpbmR1c3Rhbi5jb20vbmF0aW9uYWwvbmV3cw=="), "Live Hindustan"),
    (d("aHR0cHM6Ly93d3cucGF0cmlrYS5jb20vbmF0aW9uYWwtbmV3cy8="), "Rajasthan Patrika"),
    (d("aHR0cHM6Ly93d3cuamFncmFuLmNvbS9uYXRpb25hbC1uZXdzLmh0bWw="), "Dainik Jagran")
]

TOKEN_ENDPOINT = d("aHR0cHM6Ly9vYXV0aDIuZ29vZ2xlYXBpcy5jb20vdG9rZW4=")
BLOGGER_BASE = d("aHR0cHM6Ly93d3cuZ29vZ2xlYXBpcy5jb20vYmxvZ2dlci92My9ibG9ncy8=")

# Category-wise representative Pexels images
SAFE_CATEGORY_IMAGES = {
    "राजनीति": d("aHR0cHM6Ly9pbWFnZXMucGV4ZWxzLmNvbS9waG90b3MvMTQ4NTY1Ny9wZXhlbHMtcGhvdG8tMTQ4NTY1Ny5qcGVnP2F1dG89Y29tcHJlc3MmY3M9dGlueXNyZ2Imdz0xMjAw"),
    "खेल": d("aHR0cHM6Ly9pbWFnZXMucGV4ZWxzLmNvbS9waG90b3MvNDY3OTgvcGV4ZWxzLXBob3RvLTQ2Nzk4LmpwZWc/YXV0bz1jb21wcmVzcyZjcz10aW55c3JnYiZ3PTEyMDA="),
    "बिजनेस": d("aHR0cHM6Ly9pbWFnZXMucGV4ZWxzLmNvbS9waG90b3MvMjEwNjAwL3BleGVscy1waG90by0yMTA2MDAuanBlZz9hdXRvPWNvbXByZXNzJmNzPXRpbnlzcmdiJnc9MTIwMA=="),
    "टेक्नोलॉजी": d("aHR0cHM6Ly9pbWFnZXMucGV4ZWxzLmNvbS9waG90b3MvNTQ2ODE5L3BleGVscy1waG90by01NDY4MTkuanBlZz9hdXRvPWNvbXByZXNzJmNzPXRpbnlzcmdiJnc9MTIwMA=="),
    "शिक्षा": d("aHR0cHM6Ly9pbWFnZXMucGV4ZWxzLmNvbS9waG90b3MvMjU2NDU1L3BleGVscy1waG90by0yNTY0NTUuanBlZz9hdXRvPWNvbXByZXNzJmNzPXRpbnlzcmdiJnc9MTIwMA=="),
    "स्वास्थ्य": d("aHR0cHM6Ly9pbWFnZXMucGV4ZWxzLmNvbS9waG90b3MvNDA1NjgvcGV4ZWxzLXBob3RvLTQwNTY4LmpwZWc/YXV0bz1jb21wcmVzcyZjcz10aW55c3JnYiZ3PTEyMDA="),
    "क्राइम": d("aHR0cHM6Ly9pbWFnZXMucGV4ZWxzLmNvbS9waG90b3MvNjA0NDI2Ni9wZXhlbHMtcGhvdG8tNjA0NDI2Ni5qcGVnP2F1dG89Y29tcHJlc3MmY3M9dGlueXNyZ2Imdz0xMjAw"),
    "मनोरंजन": d("aHR0cHM6Ly9pbWFnZXMucGV4ZWxzLmNvbS9waG90b3MvNzk5MTUyMi9wZXhlbHMtcGhvdG8tNzk5MTUyMi5qcGVnP2F1dG89Y29tcHJlc3MmY3M9dGlueXNyZ2Imdz0xMjAw"),
    "default": d("aHR0cHM6Ly9pbWFnZXMucGV4ZWxzLmNvbS9waG90b3MvNTE4NTQzL3BleGVscy1waG90by01MTg1NDMuanBlZz9hdXRvPWNvbXByZXNzJmNzPXRpbnlzcmdiJnc9MTIwMA==")
}

LANG_PATTERN = r'[\u0900-\u097F]'
HISTORY_FILE = "posted_urls.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "hi,en-US;q=0.9,en;q=0.8"
}

def load_history():
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            try:
                return json.load(f)
            except Exception:
                return []
    return []

def save_history(history):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history[-500:], f, ensure_ascii=False, indent=2)

def get_access_token():
    data = {
        "client_id": os.environ["CLIENT_ID"].strip(),
        "client_secret": os.environ["CLIENT_SECRET"].strip(),
        "refresh_token": os.environ["REFRESH_TOKEN"].strip(),
        "grant_type": "refresh_token"
    }
    res = requests.post(TOKEN_ENDPOINT, data=data, timeout=20)
    res.raise_for_status()
    return res.json()["access_token"]

def detect_labels_and_image(title, body):
    text = (title + " " + body).lower()
    labels = ["featured", "भारत"]
    selected_img = SAFE_CATEGORY_IMAGES["default"]
    
    keywords = {
        "राजनीति": ["मुख्यमंत्री", "प्रधानमंत्री", "मोदी", "राहुल", "योगी", "भाजपा", "कांग्रेस", "चुनाव", "संसद"],
        "क्राइम": ["पुलिस", "गिरफ्तार", "चोरी", "हत्या", "अपराध", "हादसा"],
        "शिक्षा": ["स्कूल", "कॉलेज", "छात्र", "परीक्षा", "शिक्षा", "भर्ती"],
        "स्वास्थ्य": ["अस्पताल", "डॉक्टर", "स्वास्थ्य", "बीमारी", "इलाज"],
        "मनोरंजन": ["फिल्म", "अभिनेता", "अभिनेत्री", "सिनेमा", "बॉलीवुड"],
        "खेल": ["क्रिकेट", "मैच", "टीम इंडिया", "कोहली", "रोहित", "खेल", "आईपीएल"],
        "बिजनेस": ["सोना", "चांदी", "शेयर बाजार", "बैंक", "रुपया", "कारोबार"],
        "टेक्नोलॉजी": ["मोबाइल", "स्मार्टफोन", "एआई", "इंटरनेट", "ऐप", "लॉन्च"]
    }
    
    for label, words in keywords.items():
        for w in words:
            if w in text:
                labels.append(label)
                if label in SAFE_CATEGORY_IMAGES and selected_img == SAFE_CATEGORY_IMAGES["default"]:
                    selected_img = SAFE_CATEGORY_IMAGES[label]
                break
    return list(dict.fromkeys(labels))[:5], selected_img

def get_article_links(section_url):
    links = []
    res = requests.get(section_url, headers=HEADERS, timeout=20)
    if res.status_code != 200:
        return links
    soup = BeautifulSoup(res.text, "html.parser")
    
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        txt = a.get_text(" ", strip=True)
        full_url = urljoin(section_url, href)
        
        if len(txt) > 22 and re.search(LANG_PATTERN, txt):
            if any(char.isdigit() for char in full_url) and full_url.startswith("http"):
                if not any(x in full_url.lower() for x in ["/videos/", "/web-stories/", "/photos/", "/live-tv/"]):
                    if full_url not in links:
                        links.append(full_url)
    return links[:15]

def extract_safe_snippet(article_url):
    res = requests.get(article_url, headers=HEADERS, timeout=20)
    if res.status_code != 200:
        return "", ""
    
    soup = BeautifulSoup(res.text, "html.parser")
    
    title = ""
    h1 = soup.find("h1")
    if h1:
        title = h1.get_text(" ", strip=True)
    if not title:
        og_title = soup.find("meta", property="og:title")
        if og_title and og_title.get("content"):
            title = og_title["content"].strip()

    snippet = ""
    junk_phrases = ["ये भी पढ़ें", "read also", "subscribe", "whatsapp", "telegram", "copyright", "विस्तार"]
    for p in soup.find_all("p"):
        txt = p.get_text(" ", strip=True)
        if len(txt) > 65 and re.search(LANG_PATTERN, txt):
            if not any(j in txt.lower() for j in junk_phrases):
                snippet = txt[:220].rsplit(" ", 1)[0] + "..."
                break

    return title, snippet

def publish_to_blogger(token, title, html_content, labels, meta_desc):
    blog_id = os.environ["BLOG_ID"].strip()
    api_url = f"{BLOGGER_BASE}{blog_id}/posts/"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    payload = {
        "kind": "blogger#post",
        "blog": {"id": blog_id},
        "title": title,
        "content": html_content,
        "labels": labels,
        "customMetaData": meta_desc[:150]
    }
    res = requests.post(api_url, headers=headers, json=payload, timeout=25)
    res.raise_for_status()
    return res.json().get("url")

def main():
    history = load_history()
    posted_something = False

    sources = list(NEWS_SOURCES)
    random.shuffle(sources)

    for section_url, source_name in sources:
        if posted_something:
            break
        print(f"Scanning: {source_name}")
        try:
            article_links = get_article_links(section_url)
            for link in article_links:
                if link in history:
                    continue

                title, snippet = extract_safe_snippet(link)
                if not title or not snippet or not re.search(LANG_PATTERN, title) or title in history:
                    continue

                labels, safe_image = detect_labels_and_image(title, snippet)
                
                full_html = f"""
                <div style="text-align:center; margin-bottom:20px;">
                    <img src="{safe_image}" alt="{title}" style="max-width:100%; height:auto; border-radius:8px;" />
                    <p style="font-size:11px; color:#777; margin-top:4px;">Representative Image (Royalty-Free)</p>
                </div>
                <p style="font-size:17px; line-height:1.8; color:#222; margin-bottom:20px;">
                    <strong>भावी भारत न्यूज़ | </strong>{snippet}
                </p>
                <div style="background:#f8f9fa; border-left:4px solid #ff0000; padding:15px; margin-top:20px;">
                    <p style="margin:0 0 10px 0; font-size:15px;">
                        <strong>पूरी खबर पढ़ने के लिए मूल वेबसाइट पर जाएं:</strong>
                    </p>
                    <a href="{link}" target="_blank" rel="nofollow noopener" style="display:inline-block; background:#ff0000; color:#fff; padding:10px 18px; text-decoration:none; border-radius:5px; font-weight:bold;">
                        {source_name} पर पूरा लेख पढ़ें →
                    </a>
                    <p style="margin:12px 0 0 0; font-size:12px; color:#666;">
                        <em>नोट: यह एक समाचार सारांश (News Aggregator Snippet) है। मूल रिपोर्ट के सभी अधिकार {source_name} के पास सुरक्षित हैं।</em>
                    </p>
                </div>
                """

                token = get_access_token()
                post_url = publish_to_blogger(token, title, full_html, labels, snippet)

                print(f"SUCCESS! Published with clean royalty-free image from {source_name}: {post_url}")
                history.append(link)
                history.append(title)
                save_history(history)
                posted_something = True
                break

        except Exception as e:
            print(f"Error ({source_name}): {e}")

    if not posted_something:
        print("No new valid article posted in this run.")

if __name__ == "__main__":
    main()
