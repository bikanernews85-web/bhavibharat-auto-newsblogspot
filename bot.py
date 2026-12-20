import os
import re
import json
import time
import subprocess
import requests

from pathlib import Path
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from html import escape as e
from urllib.parse import urljoin, urlsplit
from bs4 import BeautifulSoup
from PIL import Image, ImageDraw, ImageFont

IST = ZoneInfo("Asia/Kolkata")

H = Path("posted_urls.json")

S = requests.Session()

S.headers.update({
    "User-Agent": (
        "BhaviBharatNews/6.0 "
        "(+https://www.bhavibharat.net/)"
    ),
    "Accept-Language": "hi,en;q=0.8"
})

PAGES = [
    "https://www.pib.gov.in/indexd.aspx?lang=2&reg=3",
    "https://www.pib.gov.in/AllRelease.aspx?lang=2&reg=3",
    "https://pib.gov.in/RssMain.aspx?ModId=6&Lang=2&Regid=3"
]


def get(url):

    response = S.get(url, timeout=18)

    response.raise_for_status()

    return response.content


# Multiple official PIB listing pages

def latest():

    seen = set()

    for url in PAGES:

        try:

            print("Checking PIB listing:", url)

            raw = get(url).decode(
                "utf-8-sig", "replace"
            )

        except requests.RequestException as err:

            print("Listing unavailable:", err)

            continue

        ids = set(
            re.findall(
                r"\bPRID=(\d{5,10})\b",
                raw,
                re.I
            )
        )

        print("News IDs found:", len(ids))

        fresh = sorted(
            ids - seen,
            key=int,
            reverse=True
        )

        for pid in fresh[:16]:

            seen.add(pid)

            yield pid

    if not seen:

        raise RuntimeError(
            "All PIB listings unavailable or empty"
        )


# Read Hindi news

def read(pid):

    url = (
        "https://www.pib.gov.in/"
        f"PressReleasePage.aspx?PRID={pid}"
        "&lang=2&reg=3"
    )

    soup = BeautifulSoup(
        get(url),
        "html.parser",
        from_encoding="utf-8"
    )

    title = soup.select_one(
        "#Titleh2, h1"
    )

    stamp = soup.select_one(
        "#PrDateTime, .ReleaseDateSubHeaddateTime"
    )

    body = soup.select_one(
        "#pibReleaseBody, #ReleaseHtml"
    )

    if not (title and stamp and body):

        raise ValueError(
            "PIB article layout missing"
        )

    title = " ".join(
        title.stripped_strings
    )

    m = re.search(
        r"(\d{1,2} [A-Z]{3} \d{4} \d{1,2}:\d\d)"
        r"\s*(AM|PM)",
        " ".join(stamp.text.upper().split())
    )

    if not m or not re.search(
        r"[\u0900-\u097F]", title
    ):

        raise ValueError(
            "Hindi title or date missing"
        )

    dt = datetime.strptime(
        "".join(m.groups()),
        "%d %b %Y %I:%M%p"
    ).replace(tzinfo=IST)

    age = datetime.now(IST) - dt

    if not timedelta(0) <= age <= timedelta(
        hours=12
    ):

        print("Skipped: older than 12 hours")

        return None

    if body.select_one(
        "table, iframe, video, "
        "blockquote, .twitter-tweet"
    ):

        print("Skipped: complex release")

        return None

    if re.search(
        r"©|copyright|third.party|courtesy|"
        r"साभार|सौजन्य|सर्वाधिकार",
        body.text,
        re.I
    ):

        print("Skipped: possible third-party material")

        return None

    photo = ""

    # Explicitly PIB-credited photographs

    for fig in body.select("figure"):

        cap = fig.find("figcaption")

        img = fig.select_one("img[src]")

        if cap and img and re.fullmatch(
            r"(?:Photo|फोटो|चित्र)\s*[:\-]\s*"
            r"(?:PIB|पीआईबी)",
            cap.get_text(" ", strip=True),
            re.I
        ):

            src = urljoin(url, img["src"])

            parsed = urlsplit(src)

            if (
                parsed.scheme == "https"
                and parsed.hostname in (
                    "pib.gov.in",
                    "www.pib.gov.in",
                    "static.pib.gov.in"
                )
            ):

                photo = src

                break

    for tag in body.select(
        "figure,script,style,noscript"
    ):

        tag.decompose()

    parts = []

    for tag in body.select(
        "p,li,h2,h3,h4,h5"
    ):

        if tag.find_parent(["p", "li"]):
            continue

        text = tag.get_text(
            " ", strip=True
        )

        if text and not re.fullmatch(
            r"[\s*–\-]+", text
        ):

            parts.append(text)

    if len(" ".join(parts)) < 300:

        print("Skipped: insufficient text")

        return None

    return title, dt, url, parts, photo


# Automatic category detection

def category(title):

    rules = {
        "खेल": "खेल|क्रिकेट|खिलाड़ी|ओलंपिक",
        "कृषि": "किसान|कृषि|फसल|खेती",
        "शिक्षा": "शिक्षा|छात्र|विश्वविद्यालय|विद्यालय",
        "स्वास्थ्य": "स्वास्थ्य|अस्पताल|चिकित्सा|फार्मा",
        "बिजनेस": "व्यापार|बजट|बैंक|अर्थव्यवस्था|उद्योग",
        "टेक्नोलॉजी": "डिजिटल|तकनीक|विज्ञान|प्रौद्योगिकी",
        "रेलवे": "रेलवे|ट्रेन|रेलमार्ग",
        "राजनीति": "संसद|चुनाव|राजनीतिक",
        "रक्षा": "रक्षा|सेना|नौसेना|वायुसेना",
        "मनोरंजन": "फिल्म|सिनेमा|महोत्सव",
        "मौसम": "मौसम|वर्षा|बारिश|मानसून",
        "रोजगार": "रोजगार|भर्ती|नौकरी",
        "देश-दुनिया": "अंतरराष्ट्रीय|विदेश|द्विपक्षीय",
        "पर्यावरण": "पर्यावरण|जलवायु|प्रदूषण",
        "सरकारी योजना": "योजना|सब्सिडी|लाभार्थी"
    }

    return next(
        (
            k for k, v in rules.items()
            if re.search(v, title)
        ),
        "राष्ट्रीय"
    )


# Automatic original Hindi thumbnail

def poster(pid, title, cat):

    path = Path(
        f"thumbnails/pib-{pid}.png"
    )

    path.parent.mkdir(exist_ok=True)

    im = Image.new(
        "RGB",
        (1200, 675),
        "#101e36"
    )

    draw = ImageDraw.Draw(im)

    def font(n):

        return ImageFont.truetype(
            "NotoSansDevanagari-Bold.ttf",
            n
        )

    draw.rectangle(
        (0, 0, 1200, 114),
        fill="#b21832"
    )

    draw.text(
        (52, 24),
        "भावी भारत न्यूज़",
        font=font(46),
        fill="white"
    )

    draw.text(
        (54, 145),
        cat,
        font=font(34),
        fill="#ffce62"
    )

    for n in range(62, 23, -2):

        f = font(n)

        lines = [""]

        for word in title.split():

            test = (
                lines[-1] + " " + word
            ).strip()

            if draw.textlength(
                test, font=f
            ) > 1080:

                lines.append(word)

            else:

                lines[-1] = test

        if (
            len(lines) * (n + 22) <= 385
            and all(
                draw.textlength(
                    x, font=f
                ) <= 1080
                for x in lines
            )
        ):

            break

    else:

        raise ValueError(
            "Headline too long for poster"
        )

    for i, line in enumerate(lines):

        draw.text(
            (52, 214 + i * (n + 22)),
            line,
            font=f,
            fill="white"
        )

    draw.text(
        (54, 607),
        "स्रोत • प्रेस सूचना ब्यूरो",
        font=font(28),
        fill="#bbd6ee"
    )

    im.save(path)

    return str(path)


# GitHub image upload

def git(*args):

    return subprocess.check_output(
        ["git", *args],
        text=True
    ).strip()


def upload(path):

    git("add", path)

    if git(
        "diff",
        "--cached",
        "--name-only"
    ):

        git(
            "commit",
            "-m",
            "Create original news thumbnail"
        )

    git("push")

    repo = os.environ["GITHUB_REPOSITORY"]

    commit = git("rev-parse", "HEAD")

    url = (
        "https://raw.githubusercontent.com/"
        f"{repo}/{commit}/{path}"
    )

    for attempt in range(4):

        try:

            if get(url).startswith(b"\x89PNG"):

                print("Thumbnail uploaded")

                return url

        except requests.RequestException:

            pass

        time.sleep(5)

    raise RuntimeError(
        "Thumbnail unavailable. "
        "Check repository visibility and permissions."
    )


# Main publishing system

def main():

    env = lambda key: os.environ[key].strip()

    print("Checking Blogger authorization...")

    r = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": env("CLIENT_ID"),
            "client_secret": env("CLIENT_SECRET"),
            "refresh_token": env("REFRESH_TOKEN"),
            "grant_type": "refresh_token"
        },
        timeout=25
    )

    if not r.ok:

        raise RuntimeError(
            f"OAuth error: {r.status_code}"
        )

    auth = {
        "Authorization":
        "Bearer " + r.json()["access_token"]
    }

    print("Blogger authorization successful")

    api = (
        "https://www.googleapis.com/"
        "blogger/v3/blogs/"
        + env("BLOG_ID")
        + "/posts"
    )

    r = requests.get(
        api,
        headers=auth,
        params={
            "maxResults": 50,
            "fetchBodies": "true"
        },
        timeout=25
    )

    r.raise_for_status()

    recent = r.json().get("items", [])

    history = (
        json.loads(
            H.read_text("utf-8")
        )
        if H.exists()
        else []
    )

    slot = (
        "IST-"
        + datetime.now(IST).strftime(
            "%Y%m%d%H"
        )
    )

    if slot in history:

        print("SKIP: News already published this hour")

        return

    # Check Blogger directly for duplicates

    for post in recent:

        if (
            "PRID=" in post.get("content", "")
            and "भावी भारत न्यूज़"
            in post["content"]
        ):

            dt = datetime.fromisoformat(
                post["published"].replace(
                    "Z", "+00:00"
                )
            )

            old_slot = (
                "IST-"
                + dt.astimezone(IST).strftime(
                    "%Y%m%d%H"
                )
            )

            if old_slot == slot:

                print(
                    "SKIP: Already published",
                    post.get("url")
                )

                return

    print("Reading latest PIB Hindi News...")

    for pid in latest():

        key = "PIB-" + pid

        if key in history or any(
            "PRID=" + pid
            in p.get("content", "")
            for p in recent
        ):

            print("Duplicate release:", pid)

            continue

        print("Checking release:", pid)

        try:

            item = read(pid)

        except (
            requests.RequestException,
            ValueError
        ) as ex:

            print("Article error:", pid, ex)

            time.sleep(2)

            continue

        if not item:

            time.sleep(1)

            continue

        title, dt, url, parts, photo = item

        if title in history or any(
            p.get("title") == title
            for p in recent
        ):

            continue

        print("Selected News:", title)

        cat = category(title)

        print("Category:", cat)

        if photo:

            try:

                with S.get(
                    photo,
                    stream=True,
                    timeout=10
                ) as res:

                    if (
                        not res.ok
                        or not res.headers.get(
                            "Content-Type", ""
                        ).startswith("image/")
                    ):

                        photo = ""

            except requests.RequestException:

                photo = ""

        credit = (
            "फोटो स्रोत: PIB"
            if photo
            else "ग्राफिक: भावी भारत न्यूज़"
        )

        if photo:

            image = photo

        else:

            print("Creating Hindi Thumbnail...")

            try:

                image_path = poster(
                    pid, title, cat
                )

            except ValueError as error:

                print("Poster skipped:", error)

                continue

            image = upload(image_path)

        content = (
            f'<div class="separator" '
            f'style="text-align:center;">'
            f'<img src="{e(image)}" '
            f'alt="{e(title)}" '
            f'title="{e(title)}" '
            f'style="width:100%;height:auto;'
            f'border-radius:8px;"/>'
            f'</div>'

            f'<p style="font-size:12px;color:#777;">'
            f'{credit}</p>'

            f'<p><strong>'
            f'भावी भारत न्यूज़ | '
            f'स्रोत: प्रेस सूचना ब्यूरो (PIB)'
            f'</strong></p>'

            f'<p style="font-size:13px;color:#666;">'
            f'मूल विज्ञप्ति • '
            f'{dt:%d-%m-%Y %H:%M} IST</p>'

            + "".join(
                f'<p style="font-size:17px;'
                f'line-height:1.8;'
                f'margin-bottom:16px;">'
                f'{e(x)}</p>'
                for x in parts
            )

            + f'<hr/>'
            f'<div style="background:#f5f5f5;'
            f'padding:14px;'
            f'border-left:4px solid #b21832;">'

            f'<strong>मूल समाचार स्रोत</strong>'

            f'<p>प्रेस सूचना ब्यूरो (PIB), '
            f'भारत सरकार।</p>'

            f'<a href="{e(url)}" '
            f'target="_blank" '
            f'rel="nofollow noopener">'
            f'मूल प्रेस विज्ञप्ति देखें'
            f'</a>'

            f'<p style="font-size:12px;color:#666;">'
            f'प्रेस विज्ञप्ति संख्या: {pid}'
            f'</p></div>'
        )

        labels = list(dict.fromkeys([
            "featured",
            "भारत",
            cat
        ]))

        payload = {
            "kind": "blogger#post",
            "title": title,
            "content": content,
            "labels": labels,
            "customMetaData": parts[0][:150]
        }

        print("Publishing to Blogger...")

        r = requests.post(
            api,
            headers=auth,
            params={"isDraft": "false"},
            json=payload,
            timeout=40
        )

        if not r.ok:

            raise RuntimeError(
                f"Blogger publish HTTP "
                f"{r.status_code}: {r.text[:350]}"
            )

        result = r.json()

        if (
            not result.get("id")
            or not result.get("url")
            or result.get(
                "status", "LIVE"
            ) != "LIVE"
        ):

            raise RuntimeError(
                "Publication not confirmed"
            )

        history.extend([
            key,
            title,
            url,
            slot
        ])

        H.write_text(
            json.dumps(
                history,
                ensure_ascii=False,
                indent=2
            ),
            encoding="utf-8"
        )

        print(
            "SUCCESS! Published:",
            result["url"]
        )

        return

    raise RuntimeError(
        "NO POST: No eligible new Hindi "
        "release in last 12 hours"
    )


if __name__ == "__main__":
    main()
