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
    (d("aHR0cHM6Ly9waWIuZ292LmluL2FsbFJlbGVhc2UuaHRtbD9yZWdpZD0zJmxhbmc9Mg=="), "PIB India", True),
    (d("aHR0cHM6Ly93d3cuYW1hcnVqYWxhLmNvbS9pbmRpYS1uZXdz"), "Amar Ujala", False),
    (d("aHR0cHM6Ly93d3cubGl2ZWhpbmR1c3Rhbi5jb20vbmF0aW9uYWwvbmV3cw=="), "Live Hindustan", False),
    (d("aHR0cHM6Ly93d3cucGF0cmlrYS5jb20vcmFqYXN0aGFuLW5ld3Mv"), "Rajasthan Patrika", False),
    (d("aHR0cHM6Ly93d3cuamFncmFuLmNvbS9uYXRpb25hbC1uZXdzLmh0bWw="), "Dainik Jagran", False)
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
        "बीकानेर": ["बीकानेर", "घड़साना", "खाजूवाला", "नोखा", "लूणकरणसर", "bikaner"],
        "सेना": ["सेना", "आर्मी", "वायुसेना", "नौसेना", "रक्षा", "राजनाथ", "बॉर्डर", "बीएसएफ", "bsf"],
        "किसान": ["किसान", "खेती", "फसल", "एमएसपी", "कृषि", "सिंचाई"],
        "राजनीति": ["मुख्यमंत्री", "प्रधानमंत्री", "मोदी", "राहुल", "योगी", "भजनलाल", "भाजपा", "कांग्रेस", "चुनाव", "संसद"],
        "क्राइम": ["पुलिस", "गिरफ्तार", "चोरी", "हत्या", "अपराध", "तस्करी", "हेरोइन", "हादसा"],
        "रोजगार": ["भर्ती", "नौकरी", "वैकेंसी", "रोजगार", "चयन बोर्ड", "परिणाम"],
        "शिक्षा": ["स्कूल", "कॉलेज", "छात्र", "परीक्षा", "शिक्षा", "यूनिवर्सिटी", "बोर्ड"],
        "स्वास्थ्य": ["अस्पताल", "डॉक्टर", "स्वास्थ्य", "बीमारी", "इलाज", "मेडिकल"],
        "खेल": ["क्रिकेट", "मैच", "टीम इंडिया", "कोहली", "रोहित", "शुभमन", "खेल", "आईपीएल"],
        "बिजनेस": ["सोना", "चांदी", "शेयर बाजार", "बैंक", "लोन", "कारोबार", "आरबीआई"],
        "टेक्नोलॉजी": ["मोबाइल", "स्मार्टफोन", "एआई", "इंटरनेट", "ऐप", "लॉन्च", "ड्रोन"],
        "बिहार": ["बिहार", "पटना", "गया", "मुजफ्फरपुर"],
        "उत्तरप्रदेश": ["उत्तर प्रदेश", "लखनऊ", "नोएडा", "वाराणसी", "कानपुर", "अयोध्या"],
        "मध्य प्रदेश": ["मध्य प्रदेश", "भोपाल", "इंदौर", "उज्जैन"]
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
    draw.text((475, 68), f"BREAKING | {category_tag}", fill=(20, 20, 20), font=cat_font)

    clean_title = re.sub(r'[^\w\s\u0900-\u097F.,?!:;()-]', '', title).strip()
    wrapped_lines = textwrap.wrap(clean_title, width=32)[:4]
    y_text = 175
    for line in wrapped_lines:
        draw.text((65, y_text), line, fill=(255, 255, 255), font=title_font)
        y_text += 82

    draw.rectangle([25, height - 95, width - 25, height - 25], fill=(15, 15, 20))
    draw.text((65, height - 75), "www.bhavibharat.net  |  सत्य, विश्वसनीयता और जनहित", fill=(230, 230, 230), font=footer_font)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    b64_img = base64.b64encode(buf.getvalue()).decode("utf-8")
    return f"data:image/jpeg;base64,{b64_img}"

def get_article_links(section_url, is_govt):
    links = []
    res = requests.get(section_url, headers=HEADERS, timeout=20)
    if res.status_code != 200:
        return links
    soup = BeautifulSoup(res.text, "html.parser")
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        txt = a.get_text(" ", strip=True)
        full_url = urljoin(section_url, href)
        if len(txt) > 20 and re.search(LANG_PATTERN, txt):
            if is_govt and "PressReleasePage.aspx" in full_url:
                if full_url not in links:
                    links.append(full_url)
            elif not is_govt and any(char.isdigit() for char in full_url) and full_url.startswith("http"):
                if not any(x in full_url.lower() for x in ["/videos/", "/web-stories/", "/photos/", "/live-tv/"]):
                    if full_url not in links:
                        links.append(full_url)
    return links[:15]

def extract_article_content(article_url, is_govt):
    res = requests.get(article_url, headers=HEADERS, timeout=20)
    if res.status_code != 200:
        return "", []
    soup = BeautifulSoup(res.text, "html.parser")
    title = ""
    for tag_name in ["h1", "h2"]:
        h = soup.find(tag_name)
        if h and re.search(LANG_PATTERN, h.get_text(strip=True)):
            title = h.get_text(" ", strip=True)
            break
    if not title:
        og_title = soup.find("meta", property="og:title")
        if og_title and og_title.get("content"):
            title = og_title["content"].strip()

    paragraphs = []
    junk_phrases = ["ये भी पढ़ें", "read also", "subscribe", "whatsapp", "telegram", "copyright", "विस्तार", "विज्ञापन हटाएं"]
    for p in soup.find_all("p"):
        txt = p.get_text(" ", strip=True)
        if len(txt) > 55 and re.search(LANG_PATTERN, txt):
            if not any(j in txt.lower() for j in junk_phrases):
                if txt not in paragraphs:
                    paragraphs.append(txt)

    if not paragraphs:
        return title, []
    if is_govt:
        return title, paragraphs[:6]
    snippet = paragraphs[0][:230].rsplit(" ", 1)[0] + "..."
    return title, [snippet]

def build_post_html(title, data_uri_img, content_list, link, source_name, is_govt, labels):
    tags_line = ", ".join(labels)
    img_block = d("PGRpdiBzdHlsZT0idGV4dC1hbGlnbjpjZW50ZXI7IG1hcmdpbi1ib3R0b206MjBweDsiPjxpbWcgc3JjPSJ7SU1HfSIgYWx0PSJ7VElUfSIgc3R5bGU9Im1heC13aWR0aDoxMDAlOyBoZWlnaHQ6YXV0bzsgYm9yZGVyLXJhZGl1czo4cHg7IiAvPjwvZGl2Pg==")
    first_p = d("PHAgc3R5bGU9ImZvbnQtc2l6ZToxN3B4OyBsaW5lLWhlaWdodDoxLjg7IGNvbG9yOiMyMjI7IG1hcmdpbi1ib3R0b206MThweDsiPjxzdHJvbmcgc3R5bGU9ImNvbG9yOiM4QzAxMEU7Ij7gpK3gpL7gpLXgpYAg4KSt4KS+4KSw4KSkIOCkqOCljeCkr+ClguCknDo8L3N0cm9uZz4ge1BBUkF9PC9wPg==")
    other_p = d("PHAgc3R5bGU9ImZvbnQtc2l6ZToxN3B4OyBsaW5lLWhlaWdodDoxLjg7IGNvbG9yOiMyMjI7IG1hcmdpbi1ib3R0b206MThweDsiPntQQVJBfTwvcD4=")

    govt_footer = d("PGRpdiBzdHlsZT0iYmFja2dyb3VuZDojZjhmOWZhOyBib3JkZXItbGVmdDo0cHggc29saWQgIzhDMDEwRTsgcGFkZGluZzoxNHB4OyBtYXJnaW4tdG9wOjIwcHg7IGZvbnQtc2l6ZToxNHB4OyI+PHAgc3R5bGU9Im1hcmdpbjowIDAgNnB4IDA7Ij48c3Ryb25nPuCkhuCkp+Ckv+CkleClgeCkvuCksOCkv+CklSDgpLjgpY3gpLDgpYvgpKQgKE9mZmljaWFsIFNvdXJjZSk6PC9zdHJvbmc+IDxhIGhyZWY9IntVUkx9IiB0YXJnZXQ9Il9ibGFuayIgcmVsPSJub2ZvbGxvdyBub29wZW5lciI+4KSq4KWN4KSw4KWH4KS4IOCkuOClguCkmuCkqOCkviDgpKzgpY3gpK/gpYLgpLDgpYsgKFBJQiksIOCkreCkvuCksOCkpCDgpLjgpLDgpJXgpL7gpLA8L2E+PC9wPjxwIHN0eWxlPSJtYXJnaW46MDsgZm9udC1zaXplOjEycHg7IGNvbG9yOiM2NjY7Ij5UYWdzOiB7VEFHU308L3A+PC9kaXY+")
    priv_footer = d("PGRpdiBzdHlsZT0iYmFja2dyb3VuZDojZjhmOWZhOyBib3JkZXItbGVmdDo0cHggc29saWQgIzhDMDEwRTsgcGFkZGluZzoxNXB4OyBtYXJnaW4tdG9wOjIwcHg7Ij48cCBzdHlsZT0ibWFyZ2luOjAgMCAxMHB4IDA7IGZvbnQtc2l6ZToxNXB4OyI+PHN0cm9uZz7gpKrgpYLgpLDgpYAg4KSW4KSs4KSwIOCkquCkouCkvuCkqOClhyDgpJXgpYcg4KSy4KS/4KSPIOCkruClguCksiDgpLXgpYflrK3gpLjgpL7gpIfgpJ/gpYflrK3gpLAg4KSf4KS+4KSP4KSCOjwvc3Ryb25nPjwvcD48YSBocmVmPSJ7VVJMfSIgdGFyZ2V0PSJfYmxhbmsiIHJlbD0ibm9mb2xsb3cgbm9vcGVuZXIiIHN0eWxlPSJkaXNwbGF5OmlubGluZS1ibG9jazsgYmFja2dyb3VuZDojOEMwMTBFOyBjb2xvcjojZmZmOyBwYWRkaW5nOjEwcHggMThweDsgdGV4dC1kZWNvcmF0aW9uOm5vbmU7IGJvcmRlci1yYWRpdXM6NXB4OyBmb250LXdlaWdodDpib2xkOyI+e1NSQ30g4KSq4KSwg4KSq4KWC4KSw4KS+IOCksuClh+CkluClieCkrOClieCksCDgpKrgpKLgpLzgKSo94KWH4KSCPC9hPjxwIHN0eWxlPSJtYXJnaW46MTJweCAwIDAgMDsgZm9udC1zaXplOjEycHg7IGNvbG9yOiM2NjY7Ij48ZW0+4KSo4KWL4KSfOiDgpK/gpLkg4KSP4KSV4KWMgOCkuOCkruCkvuCkmuCkvuCksCDgpLjgpL7gpLDgpL7gpILgpLYg4KS54KWI4KWkIOCkruClguCksuClieCksCDgpLDgpL/gpKrgpYvgpLDgpY3gpJ/gpYfgpJ8g4KSV4KWHIOCkuOCkreClgCDgpIXgpKfgpL/gpJXgpL7gpLAg4KS7U1JDfSDgpJXgpYcg4KSq4KS+4KS4IOCkuOClgeCksOCkleCljeCkt+Ckv+CkpCDgpLngpYjgpIIuIFRhZ3M6IHtUQUdTfTwvZW0+PC9wPjwvZGl2Pg==")

    parts = [img_block.replace("{IMG}", data_uri_img).replace("{TIT}", title)]
    for idx, para in enumerate(content_list):
        if idx == 0:
            parts.append(first_p.replace("{PARA}", para))
        else:
            parts.append(other_p.replace("{PARA}", para))

    if is_govt:
        parts.append(govt_footer.replace("{URL}", link).replace("{TAGS}", tags_line))
    else:
        parts.append(priv_footer.replace("{URL}", link).replace("{SRC}", source_name).replace("{TAGS}", tags_line))
    return "\n".join(parts)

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
    if res.status_code not in (200, 201):
        print(f"BLOGGER ERROR ({res.status_code}): {res.text}")
        res.raise_for_status()
    return res.json().get("url")

def main():
    history = load_history()
    posted_something = False
    sources = list(NEWS_SOURCES)
    random.shuffle(sources)

    for section_url, source_name, is_govt in sources:
        if posted_something:
            break
        print(f"Scanning: {source_name}")
        try:
            article_links = get_article_links(section_url, is_govt)
            for link in article_links:
                if link in history:
                    continue
                title, content_list = extract_article_content(link, is_govt)
                if not title or not content_list or not re.search(LANG_PATTERN, title) or title in history:
                    continue

                labels = detect_theme_labels(title, " ".join(content_list))
                primary_cat = labels[2] if len(labels) > 2 else "भारत"
                custom_thumb = generate_original_thumbnail(title, primary_cat)
                meta_desc = f"भावी भारत न्यूज़: {title} - {content_list[0][:100]}"
                full_html = build_post_html(title, custom_thumb, content_list, link, source_name, is_govt, labels)

                token = get_access_token()
                post_url = publish_to_blogger(token, title, full_html, labels, meta_desc)

                print(f"SUCCESS! Published post from {source_name}: {post_url}")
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
