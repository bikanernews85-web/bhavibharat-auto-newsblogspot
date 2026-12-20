import os
import io
import json
import re
import base64
import random
import textwrap
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup
from PIL import Image, ImageDraw, ImageFont

def d(b64_str):
    return base64.b64decode(b64_str).decode("utf-8")

NEWS_SOURCES = [
    (d("aHR0cHM6Ly9waWIuZ292LmluL2FsbFJlbGVhc2UuaHRtbD9yZWdpZD0zJmxhbmc9Mg=="), "PIB India (भारत सरकार)", True),
    (d("aHR0cHM6Ly9waWIuZ292LmluL2luZGV4ZC5hc3B4P3JlZ2lkPTMmbGFuZz0y"), "PIB India (भारत सरकार)", True)
]

TOKEN_ENDPOINT = d("aHR0cHM6Ly9vYXV0aDIuZ29vZ2xlYXBpcy5jb20vdG9rZW4=")
BLOGGER_BASE = d("aHR0cHM6Ly93d3cuZ29vZ2xlYXBpcy5jb20vYmxvZ2dlci92My9ibG9ncy8=")
DEVANAGARI_FONT_URL = d("aHR0cHM6Ly9naXRodWIuY29tL2dvb2dsZWZvbnRzL25vdG8tZm9udHMvcmF3L21haW4vaGludGVkL3R0Zi9Ob3RvU2Fuc0RldmFuYWdhcmkvTm90b1NhbnNEZXZhbmFnYXJpLUJvbGQudHRm")

LANG_PATTERN = r'[\u0900-\u097F]'
HISTORY_FILE = "posted_urls.json"
FONT_FILE = "NotoSansDevanagari-Bold.ttf"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "hi,en-US;q=0.9,en;q=0.8"
}

def ensure_hindi_font():
    if not os.path.exists(FONT_FILE):
        try:
            r = requests.get(DEVANAGARI_FONT_URL, timeout=25)
            if r.status_code == 200:
                with open(FONT_FILE, "wb") as f:
                    f.write(r.content)
        except Exception as e:
            print(f"Font note: {e}")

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

def detect_theme_labels(title, body):
    text = (title + " " + body).lower()
    labels = ["featured", "भारत"]
    keywords = {
        "राजस्थान": ["राजस्थान", "जयपुर", "जोधपुर", "उदयपुर", "कोटा", "अजमेर"],
        "बीकानेर": ["बीकानेर", "घड़साना", "खाजूवाला", "नोखा", "लूणकरणसर"],
        "सेना": ["सेना", "आर्मी", "वायुसेना", "नौसेना", "रक्षा", "राजनाथ", "बॉर्डर", "बीएसएफ"],
        "किसान": ["किसान", "खेती", "फसल", "एमएसपी", "कृषि", "सिंचाई"],
        "राजनीति": ["मुख्यमंत्री", "प्रधानमंत्री", "मोदी", "राहुल", "योगी", "भजनलाल", "भाजपा", "कांग्रेस", "चुनाव", "संसद"],
        "रोजगार": ["भर्ती", "नौकरी", "वैकेंसी", "रोजगार", "कौशल"],
        "शिक्षा": ["स्कूल", "कॉलेज", "छात्र", "परीक्षा", "शिक्षा", "यूनिवर्सिटी"],
        "स्वास्थ्य": ["अस्पताल", "डॉक्टर", "स्वास्थ्य", "बीमारी", "इलाज", "मेडिकल"],
        "खेल": ["क्रिकेट", "मैच", "खेल", "ओलंपिक", "खिलाड़ी"],
        "बिजनेस": ["सोना", "चांदी", "शेयर बाजार", "बैंक", "लोन", "कारोबार", "आरबीआई", "अर्थव्यवस्था"],
        "टेक्नोलॉजी": ["मोबाइल", "स्मार्टफोन", "एआई", "इंटरनेट", "ऐप", "लॉन्च", "ड्रोन", "डिजिटल"]
    }
    for label, words in keywords.items():
        for w in words:
            if w in text:
                labels.append(label)
                break
    return list(dict.fromkeys(labels))[:6]
def generate_original_thumbnail(title, category_tag):
    ensure_hindi_font()
    width, height = 1200, 675
    palettes = [
        ((140, 1, 14), (45, 5, 12)),
        ((120, 10, 25), (20, 24, 48)),
        ((150, 15, 20), (35, 15, 20))
    ]
    c1, c2 = random.choice(palettes)
    img = Image.new("RGB", (width, height), c1)
    draw = ImageDraw.Draw(img)
    for y in range(height):
        ratio = y / height
        r = int(c1[0] * (1 - ratio) + c2[0] * ratio)
        g = int(c1[1] * (1 - ratio) + c2[1] * ratio)
        b = int(c1[2] * (1 - ratio) + c2[2] * ratio)
        draw.line([(0, y), (width, y)], fill=(r, g, b))

    draw.rectangle([25, 25, width - 25, height - 25], outline=(255, 215, 0), width=3)
    draw.rectangle([55, 55, 430, 115], fill=(255, 255, 255))
    draw.rectangle([450, 55, 760, 115], fill=(255, 193, 7))

    try:
        brand_font = ImageFont.truetype(FONT_FILE, 28) if os.path.exists(FONT_FILE) else ImageFont.load_default()
        cat_font = ImageFont.truetype(FONT_FILE, 26) if os.path.exists(FONT_FILE) else ImageFont.load_default()
        title_font = ImageFont.truetype(FONT_FILE, 48) if os.path.exists(FONT_FILE) else ImageFont.load_default()
        footer_font = ImageFont.truetype(FONT_FILE, 24) if os.path.exists(FONT_FILE) else ImageFont.load_default()
    except Exception:
        brand_font = cat_font = title_font = footer_font = ImageFont.load_default()

    draw.text((75, 68), "BHAVI-BHARAT NEWS", fill=(140, 1, 14), font=brand_font)
    draw.text((475, 68), f"OFFICIAL | {category_tag}", fill=(20, 20, 20), font=cat_font)

    clean_title = re.sub(r'[^\w\s\u0900-\u097F.,?!:;()-]', '', title).strip()
    wrapped_lines = textwrap.wrap(clean_title, width=32)[:4]
    y_text = 175
    for line in wrapped_lines:
        draw.text((65, y_text), line, fill=(255, 255, 255), font=title_font)
        y_text += 82

    draw.rectangle([25, height - 95, width - 25, height - 25], fill=(15, 15, 20))
    draw.text((65, height - 75), "www.bhavibharat.net  |  केवल प्रमाणित खबरें", fill=(230, 230, 230), font=footer_font)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    b64_img = base64.b64encode(buf.getvalue()).decode("utf-8")
    return f"data:image/jpeg;base64,{b64_img}"

def get_pib_links(section_url):
    links = []
    res = requests.get(section_url, headers=HEADERS, timeout=20)
    if res.status_code != 200:
        return links
    soup = BeautifulSoup(res.text, "html.parser")
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        txt = a.get_text(" ", strip=True)
        full_url = urljoin(section_url, href)
        if len(txt) > 12 and re.search(LANG_PATTERN, txt):
            if "PressReleasePage.aspx" in full_url or "PRID=" in full_url:
                if full_url not in links:
                    links.append((full_url, txt))
    return links[:20]

def extract_pib_content(article_url, link_title):
    res = requests.get(article_url, headers=HEADERS, timeout=20)
    if res.status_code != 200:
        return "", []
    soup = BeautifulSoup(res.text, "html.parser")
    
    title = link_title.strip()
    for tag_name in ["h2", "h1", "h3"]:
        h = soup.find(tag_name)
        if h and len(h.get_text(strip=True)) > 15 and re.search(LANG_PATTERN, h.get_text(strip=True)):
            title = h.get_text(" ", strip=True)
            break

    paragraphs = []
    for block in soup.find_all(["p", "div"]):
        if block.name == "div" and block.find(["p", "div"]):
            continue
        txt = block.get_text(" ", strip=True)
        if len(txt) > 60 and re.search(LANG_PATTERN, txt):
            if "प्रेस सूचना ब्यूरो" not in txt and "कार्यालय" not in txt[:30]:
                if txt not in paragraphs:
                    paragraphs.append(txt)

    return title, paragraphs[:7]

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
    res = requests.post(api_url, headers=headers, json=payload, timeout=30)
    res.raise_for_status()
    return res.json().get("url")

def main():
    history = load_history()
    posted_something = False

    for section_url, source_name, _ in NEWS_SOURCES:
        if posted_something:
            break
        print(f"Scanning: {source_name}")
        try:
            article_items = get_pib_links(section_url)
            print(f"Found {len(article_items)} official releases")
            for link, link_title in article_items:
                if link in history:
                    continue
                title, content_list = extract_pib_content(link, link_title)
                if not title or len(content_list) < 1 or title in history:
                    continue

                labels = detect_theme_labels(title, " ".join(content_list))
                primary_cat = labels[2] if len(labels) > 2 else "भारत"
                custom_thumb = generate_original_thumbnail(title, primary_cat)
                meta_desc = f"भावी भारत न्यूज़: {title} - {content_list[0][:100]}"
                tags_line = ", ".join(labels)

                lt, gt = chr(60), chr(62)
                html_parts = [
                    f'{lt}div style="text-align:center; margin-bottom:20px;"{gt}{lt}img src="{custom_thumb}" alt="{title}" style="max-width:100%; height:auto; border-radius:8px;" /{gt}{lt}/div{gt}'
                ]
                for idx, para in enumerate(content_list):
                    prefix = f'{lt}strong style="color:#8C010E;"{gt}भावी भारत न्यूज़:{lt}/strong{gt} ' if idx == 0 else ''
                    html_parts.append(f'{lt}p style="font-size:17px; line-height:1.8; color:#222; margin-bottom:18px;"{gt}{prefix}{para}{lt}/p{gt}')

                html_parts.append(
                    f'{lt}div style="background:#f8f9fa; border-left:4px solid #8C010E; padding:14px; margin-top:20px; font-size:14px;"{gt}'
                    f'{lt}p style="margin:0 0 6px 0;"{gt}{lt}strong{gt}आधिकारिक स्रोत (Official Source):{lt}/strong{gt} {lt}a href="{link}" target="_blank" rel="nofollow noopener"{gt}प्रेस सूचना ब्यूरो (PIB), भारत सरकार{lt}/a{gt}{lt}/p{gt}'
                    f'{lt}p style="margin:0; font-size:12px; color:#666;"{gt}Tags: {tags_line}{lt}/p{gt}{lt}/div{gt}'
                )
                full_html = "\n".join(html_parts)

                token = get_access_token()
                post_url = publish_to_blogger(token, title, full_html, labels, meta_desc)

                print(f"SUCCESS! Published 100% Copyright-Free Govt News: {post_url}")
                history.append(link)
                history.append(title)
                save_history(history)
                posted_something = True
                break
        except Exception as e:
            print(f"Error ({source_name}): {e}")

    if not posted_something:
        print("No new valid release posted in this run.")

if __name__ == "__main__":
    main()
