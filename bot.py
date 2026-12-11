import os
import re
import json
import html
import requests
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup

NEWS_SOURCES = [
    ("https://www.pib.gov.in/indexd.aspx?lang=2&reg=3", "PIB Hindi"),
    ("https://www.pib.gov.in/AllRelease.aspx?lang=2&reg=3", "PIB India")
]

HISTORY_FILE = "posted_urls.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept-Language": "hi,en;q=0.8"
}

def load_history():
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, encoding="utf-8") as f:
            return json.load(f)
    return []

def save_history(history):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)

def get_token():
    r = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": os.environ["CLIENT_ID"],
            "client_secret": os.environ["CLIENT_SECRET"],
            "refresh_token": os.environ["REFRESH_TOKEN"],
            "grant_type": "refresh_token"
        },
        timeout=30
    )
    r.raise_for_status()
    return r.json()["access_token"]

def get_soup(url):
    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return BeautifulSoup(r.text, "html.parser")

def get_links(url):
    soup = get_soup(url)
    links = []
    for a in soup.find_all("a", href=True):
        link = urljoin(url, a["href"])
        if urlparse(link).hostname != "www.pib.gov.in":
            continue
        if re.search(r"PRID=\d+", link, re.I):
            if link not in links:
                links.append(link)
    return links[:50]

def get_labels(text):
    labels = ["featured", "भारत"]
    categories = {
        "राजनीति": ["प्रधानमंत्री", "संसद", "मंत्री"],
        "बिजनेस": ["बैंक", "अर्थव्यवस्था", "व्यापार"],
        "टेक्नोलॉजी": ["डिजिटल", "तकनीक", "विज्ञान"],
        "शिक्षा": ["शिक्षा", "छात्र", "विद्यालय"],
        "स्वास्थ्य": ["स्वास्थ्य", "अस्पताल", "चिकित्सा"],
        "खेल": ["खेल", "खिलाड़ी", "क्रिकेट"],
        "मनोरंजन": ["फिल्म", "सिनेमा"],
        "राजस्थान": ["राजस्थान", "जयपुर"],
        "उत्तरप्रदेश": ["उत्तर प्रदेश", "लखनऊ"],
        "मध्य प्रदेश": ["मध्य प्रदेश", "भोपाल"],
        "बिहार": ["बिहार", "पटना"],
        "कृषि": ["किसान", "कृषि", "फसल"]
    }
    for label, words in categories.items():
        if any(word in text for word in words):
            labels.append(label)
    return labels

def extract_article(url):
    soup = get_soup(url)

    heading = soup.select_one(
        ".ReleaseTitle, .releaseTitle, h2, h1"
    )
    body = soup.select_one(
        "#ReleaseHtml, .ReleaseHtml, "
        ".release-content, .releasecontent"
    )

    if not heading or not body:
        return None

    title = heading.get_text(" ", strip=True)
    text = body.get_text(" ", strip=True)

    if not re.search(r"[\u0900-\u097F]", title):
        return None

    if len(text) < 250:
        return None

    restricted = [
        "third-party", "third party",
        "photo courtesy", "all rights reserved",
        "copyright protected", "©"
    ]

    if any(x in text.lower() for x in restricted):
        return None

    paragraphs = [
        p.get_text(" ", strip=True)
        for p in body.find_all("p")
        if p.get_text(" ", strip=True)
    ]

    if not paragraphs:
        return None

    # Only explicitly credited PIB images.
    image = ""
    for img in body.find_all("img", src=True):
        parent = img.find_parent("figure")
        credit = parent.get_text(" ", strip=True) if parent else ""
        if not re.search(
            r"(photo|फोटो|चित्र)\s*[:\-]?\s*PIB\b",
            credit, re.I
        ):
            continue

        src = urljoin(url, img["src"])
        host = urlparse(src).hostname or ""

        if src.startswith("https://") and (
            host == "pib.gov.in" or host.endswith(".pib.gov.in")
        ):
            image = src
            break

    return title, paragraphs, image

def publish(token, title, content, labels, description):
    blog_id = os.environ["BLOG_ID"].strip()

    endpoint = (
        "https://www.googleapis.com/blogger/v3/blogs/"
        + blog_id + "/posts/"
    )

    r = requests.post(
        endpoint,
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json"
        },
        json={
            "kind": "blogger#post",
            "title": title,
            "content": content,
            "labels": labels,
            "customMetaData": description[:150]
        },
        timeout=40
    )

    r.raise_for_status()
    return r.json().get("url")

def main():
    history = load_history()
    token = get_token()

    for section, source in NEWS_SOURCES:
        try:
            links = get_links(section)
        except requests.RequestException as e:
            print("Source error:", e)
            continue

        for link in links:
            match = re.search(r"PRID=(\d+)", link, re.I)
            if not match:
                continue

            article_id = "PIB-" + match.group(1)

            if article_id in history or link in history:
                continue

            try:
                article = extract_article(link)
            except requests.RequestException:
                continue

            if not article:
                continue

            title, paragraphs, image = article

            if title in history:
                continue

            text = " ".join(paragraphs)
            labels = get_labels(title + " " + text)

            content = (
                "<p><strong>भावी भारत न्यूज़ | "
                "स्रोत: प्रेस सूचना ब्यूरो (PIB)"
                "</strong></p>"
            )

            if image:
                content += (
                    f'<img src="{html.escape(image, quote=True)}" '
                    f'alt="{html.escape(title, quote=True)}" '
                    'style="width:100%;height:auto;" />'
                    '<p>फोटो स्रोत: PIB</p>'
                )

            for paragraph in paragraphs:
                content += (
                    '<p style="font-size:17px;line-height:1.8;">'
                    + html.escape(paragraph) + "</p>"
                )

            content += (
                '<hr><p><strong>मूल समाचार स्रोत: '
                'प्रेस सूचना ब्यूरो (PIB), भारत सरकार'
                '</strong></p>'
                '<p>सामग्री स्रोत की पुनर्प्रकाशन नीति के '
                'अंतर्गत प्रकाशित की गई है।</p>'
                f'<p><a href="{html.escape(link, quote=True)}" '
                'target="_blank" rel="noopener">'
                'मूल स्रोत</a></p>'
            )

            post_url = publish(
                token, title, content, labels, text[:150]
            )

            history.extend([article_id, link, title])
            save_history(history)

            print("SUCCESS! Published:", post_url)
            return

    raise RuntimeError("No eligible new Hindi article found.")

if __name__ == "__main__":
    main()
