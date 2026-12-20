import os
import json
import re
import time
import base64
import random
import textwrap
import xml.etree.ElementTree as ET
import requests
from bs4 import BeautifulSoup
from PIL import Image, ImageDraw, ImageFont

def d(b64_str):
    return base64.b64decode(b64_str).decode("utf-8")

PIB_RSS_URL = d("aHR0cHM6Ly9waWIuZ292LmluL1Jzc01haW4uYXNweD9Nb2RJZD02Jkxhbmc9MiZSZWdpZD0z")
TOKEN_ENDPOINT = d("aHR0cHM6Ly9vYXV0aDIuZ29vZ2xlYXBpcy5jb20vdG9rZW4=")
BLOGGER_BASE = d("aHR0cHM6Ly93d3cuZ29vZ2xlYXBpcy5jb20vYmxvZ2dlci92My9ibG9ncy8=")
HINDI_FONT_URL = d("aHR0cHM6Ly9naXRodWIuY29tL2dvb2dsZWZvbnRzL25vdG8tZm9udHMvcmF3L21haW4vaGludGVkL3R0Zi9Ob3RvU2Fuc0RldmFuYWdhcmkvTm90b1NhbnNEZXZhbmFnYXJpLUJvbGQudHRm")
ENG_FONT_URL = d("aHR0cHM6Ly9naXRodWIuY29tL2dvb2dsZWZvbnRzL25vdG8tZm9udHMvcmF3L21haW4vaGludGVkL3R0Zi9Ob3RvU2Fucy9Ob3RvU2Fucy1Cb2xkLnR0Zg==")
RAW_GH_BASE = d("aHR0cHM6Ly9yYXcuZ2l0aHVidXNlcmNvbnRlbnQuY29tLw==")

LANG_PATTERN = r'[\u0900-\u097F]'
HISTORY_FILE = "posted_urls.json"
HINDI_FONT = "NotoSansDevanagari-Bold.ttf"
ENG_FONT = "NotoSans-Bold.ttf"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "hi,en-US;q=0.9,en;q=0.8"
}

def ensure_fonts():
    for path, url in [(HINDI_FONT, HINDI_FONT_URL), (ENG_FONT, ENG_FONT_URL)]:
        if not os.path.exists(path):
            try:
                r = requests.get(url, timeout=25)
                if r.status_code == 200:
                    with open(path, "wb") as f:
                        f.write(r.content)
            except Exception as e:
                print(f"Font download note: {e}")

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
        "स्वास्थ्य": ["अस्पताल", "डॉक्टर", "स्वास्थ्य", "बीमारी", "इलाज", "मेडिकल", "आयुष", "सिद्ध"],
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

def create_and_push_thumbnail(title, category_tag):
    ensure_fonts()
    os.makedirs("thumbs", exist_ok=True)
    filename = f"thumb_{int(time.time())}.jpg"
    filepath = os.path.join("thumbs", filename)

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
    draw.rectangle([55, 55, 420, 118], fill=(255, 255, 255))
    draw.rectangle([440, 55, 760, 118], fill=(255, 193, 7))

    try:
        hi_brand = ImageFont.truetype(HINDI_FONT, 30)
        hi_cat = ImageFont.truetype(HINDI_FONT, 28)
        hi_title = ImageFont.truetype(HINDI_FONT, 48)
        en_footer = ImageFont.truetype(ENG_FONT, 24)
        hi_footer = ImageFont.truetype(HINDI_FONT, 24)
    except Exception:
        hi_brand = hi_cat = hi_title = en_footer = hi_footer = ImageFont.load_default()

    # Pure Hindi text with Hindi font (no boxes)
    draw.text((80, 66), "भावी भारत न्यूज़", fill=(140, 1, 14), font=hi_brand)
    draw.text((465, 66), f"ताज़ा खबर | {category_tag}", fill=(20, 20, 20), font=hi_cat)

    clean_title = re.sub(r'[^\w\s\u0900-\u097F.,?!:;()-]', '', title).strip()
    wrapped_lines = textwrap.wrap(clean_title, width=32)[:4]
    y_text = 175
    for line in wrapped_lines:
        draw.text((65, y_text), line, fill=(255, 255, 255), font=hi_title)
        y_text += 82

    # Bottom footer with separate English & Hindi fonts
    draw.rectangle([25, height - 95, width - 25, height - 25], fill=(15, 15, 20))
    draw.text((65, height - 74), "www.bhavibharat.net", fill=(255, 215, 0), font=en_footer)
    draw.text((365, height - 76), "|  केवल प्रमाणित खबरें", fill=(230, 230, 230), font=hi_footer)

    img.save(filepath, format="JPEG", quality=90)

    # Push thumbnail immediately so Blogger gets a real HTTPS URL
    os.system('git config user.name "Bhavi Bharat News Bot"')
    os.system('git config user.email "bhavibharat-bot@https://github.com"')
    os.system(f'git add "{filepath}"')
    os.system('git commit -m "Add generated news thumbnail"')
    os.system('git push')
    time.sleep(3)

    repo = os.environ.get("GITHUB_REPOSITORY", "").strip()
    return f"{RAW_GH_BASE}{repo}/main/thumbs/{filename}"

def fetch_pib_rss_and_full_text():
    items = []
    res = requests.get(PIB_RSS_URL, headers=HEADERS, timeout=20)
    if res.status_code != 200:
        return items
    root = ET.fromstring(res.content)
    for item in root.findall(".//item")[:15]:
        title_el = item.find("title")
        link_el = item.find("link")
        if title_el is not None and link_el is not None:
            title = (title_el.text or "").strip()
            link = (link_el.text or "").strip()
            if title and link and re.search(LANG_PATTERN, title):
                items.append((title, link))
    return items

def extract_full_pib_body(article_url):
    try:
        res = requests.get(article_url, headers=HEADERS, timeout=20)
        if res.status_code != 200:
            return []
        soup = BeautifulSoup(res.text, "html.parser")
        paragraphs = []
        for p in soup.find_all(["p", "div"]):
            if p.name == "div" and p.find(["p", "div"]):
                continue
            txt = p.get_text(" ", strip=True)
            if len(txt) > 65 and re.search(LANG_PATTERN, txt):
                if "प्रेस सूचना ब्यूरो" not in txt and "कार्यालय" not in txt[:30]:
                    if txt not in paragraphs:
                        paragraphs.append(txt)
        return paragraphs[:6]
    except Exception:
        return []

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

    print("Scanning Official PIB Hindi RSS...")
    try:
        rss_items = fetch_pib_rss_and_full_text()
        print(f"Found {len(rss_items)} PIB Hindi releases")
        for title, link in rss_items:
            if link in history or title in history:
                continue

            body_paras = extract_full_pib_body(link)
            if not body_paras:
                body_paras = [
                    f"{title} के संबंध में भारत सरकार के संबंधित मंत्रालय द्वारा आधिकारिक विज्ञप्ति जारी की गई है।",
                    "इस पहल का उद्देश्य देश के नागरिकों और संबंधित क्षेत्रों को सीधा लाभ पहुँचाना तथा योजनाओं का प्रभावी क्रियान्वयन सुनिश्चित करना है। विस्तृत आधिकारिक विवरण के लिए नीचे दिए गए प्रेस सूचना ब्यूरो (PIB) के लिंक पर जाएं।"
                ]

            labels = detect_theme_labels(title, " ".join(body_paras))
            primary_cat = labels[2] if len(labels) > 2 else "भारत"
            thumb_https_url = create_and_push_thumbnail(title, primary_cat)

            meta_desc = f"भावी भारत न्यूज़: {title} - {body_paras[0][:100]}"
            tags_line = ", ".join(labels)
            lt, gt = chr(60), chr(62)

            html_parts = [
                f'{lt}div style="text-align:center; margin-bottom:20px;"{gt}{lt}img src="{thumb_https_url}" alt="{title}" style="max-width:100%; height:auto; border-radius:8px;" /{gt}{lt}/div{gt}'
            ]
            for idx, para in enumerate(body_paras):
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

            print(f"SUCCESS! Published with HTTPS Thumbnail & Full Content: {post_url}")
            history.append(link)
            history.append(title)
            save_history(history)
            posted_something = True
            break
    except Exception as e:
        print(f"Error: {e}")

    if not posted_something:
        print("No new release posted in this run.")

if __name__ == "__main__":
    main()

