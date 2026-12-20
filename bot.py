import os
import re
import json
import time
import subprocess
import requests
import xml.etree.ElementTree as ET

from pathlib import Path
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from html import escape as e
from urllib.parse import urljoin, urlsplit
from bs4 import BeautifulSoup
from PIL import Image, ImageDraw, ImageFont

IST = ZoneInfo("Asia/Kolkata")

RSS = (
    "https://pib.gov.in/RssMain.aspx?"
    "ModId=6&Lang=2&Regid=3"
)

H = Path("posted_urls.json")

S = requests.Session()

S.headers["User-Agent"] = (
    "BhaviBharatNews/6.0 "
    "(+https://www.bhavibharat.net/)"
)


def get(url):
    r = S.get(url, timeout=18)
    r.raise_for_status()
    return r.content


def latest():

    root = ET.fromstring(get(RSS))

    for item in root.findall(".//item"):

        m = re.search(
            r"PRID=(\d+)",
            item.findtext("link", ""),
            re.I
        )

        if m:
            yield m[1]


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
        raise ValueError("PIB page layout missing")

    title = " ".join(title.stripped_strings)

    m = re.search(
        r"(\d{1,2} [A-Z]{3} \d{4} \d{1,2}:\d\d)"
        r"\s*(AM|PM)",
        " ".join(stamp.text.upper().split())
    )

    if not m or not re.search("[क-ह]", title):
        raise ValueError("Hindi title or date missing")

    dt = datetime.strptime(
        "".join(m.groups()),
        "%d %b %Y %I:%M%p"
    ).replace(tzinfo=IST)

    # Only last 12 hours

    if not timedelta(0) <= (
        datetime.now(IST) - dt
    ) <= timedelta(hours=12):
        return None

    # Skip complex or unsupported releases

    if body.select_one(
        "table, iframe, video, blockquote, .twitter-tweet"
    ):
        return None

    # Skip identifiable third-party material

    if re.search(
        r"©|copyright|third.party|courtesy|"
        r"साभार|सौजन्य|सर्वाधिकार",
        body.text,
        re.I
    ):
        return None

    photo = ""

    # Only explicitly PIB-credited photographs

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
            u = urlsplit(src)

            if u.scheme == "https" and u.hostname in (
                "pib.gov.in",
                "www.pib.gov.in",
                "static.pib.gov.in"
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

        text = tag.get_text(" ", strip=True)

        if text and not re.fullmatch(
            r"[\s*–\-]+", text
        ):
            parts.append(text)

    if len(" ".join(parts)) < 300:
        return None

    return title, dt, url, parts, photo


def category(title):

    rules = {
        "खेल": "खेल|क्रिकेट|खिलाड़ी",
        "कृषि": "किसान|कृषि|फसल",
        "शिक्षा": "शिक्षा|छात्र|विश्वविद्यालय",
        "स्वास्थ्य": "स्वास्थ्य|अस्पताल|चिकित्सा",
        "बिजनेस": "व्यापार|बजट|बैंक|अर्थव्यवस्था",
        "टेक्नोलॉजी": "डिजिटल|तकनीक|विज्ञान",
        "रेलवे": "रेलवे|ट्रेन",
        "राजनीति": "संसद|चुनाव|राजनीतिक",
        "रक्षा": "रक्षा|सेना",
        "मनोरंजन": "फिल्म|सिनेमा",
        "मौसम": "मौसम|वर्षा"
    }

    return next(
        (
            k for k, v in rules.items()
            if re.search(v, title)
        ),
        "राष्ट्रीय"
    )


# Original Hindi News Thumbnail Generator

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
            "Add PIB headline graphic"
        )

    git("push")

    repo = os.environ["GITHUB_REPOSITORY"]

    commit = git("rev-parse", "HEAD")

    url = (
        "https://raw.githubusercontent.com/"
        f"{repo}/{commit}/{path}"
    )

    for _ in range(4):

        try:

            if get(url).startswith(b"\x89PNG"):
                return url

        except requests.RequestException:
            pass

        time.sleep(5)

    raise RuntimeError(
        "Poster unavailable. Check public "
        "repository and git push."
    )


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
            f"OAuth {r.status_code}: "
            "check REFRESH_TOKEN"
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

    # Check recent Blogger posts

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

    # Maximum one post per Indian clock hour

    if slot in history:

        print(
            "SKIP: already published this hour"
        )

        return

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
                    "SKIP: already on Blogger",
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
            continue

        print("Checking PIB release:", pid)

        try:

            item = read(pid)

        except (
            requests.RequestException,
            ValueError
        ) as ex:

            print(pid, ex)

            continue

        if not item:

            print(
                "Skip old, restricted or "
                "unsupported release",
                pid
            )

            continue

        title, dt, url, parts, photo = item

        if title in history or any(
            p["title"] == title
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

        if not photo:

            print(
                "Creating original Hindi thumbnail"
            )

        image = photo or upload(
            poster(pid, title, cat)
        )

        content = (
            f'<div class="separator">'
            f'<img src="{e(image)}" '
            f'alt="{e(title)}" '
            f'style="width:100%;height:auto"/>'
            f'</div>'

            f'<small>{credit}</small>'

            f'<p><strong>'
            f'भावी भारत न्यूज़ | '
            f'स्रोत: प्रेस सूचना ब्यूरो (PIB)'
            f'</strong></p>'

            f'<p>मूल विज्ञप्ति • '
            f'{dt:%d-%m-%Y %H:%M} IST</p>'

            + "".join(
                f"<p>{e(x)}</p>"
                for x in parts
            )

            + f'<hr/><p>स्रोत: '
            f'<a href="{e(url)}" '
            f'rel="nofollow noopener">'
            f'PIB, भारत सरकार | '
            f'मूल विज्ञप्ति {pid}'
            f'</a></p>'
        )

        payload = {
            "title": title,
            "content": content,
            "labels": [
                "featured",
                "भारत",
                cat
            ],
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
                "Publication not confirmed. "
                "Check Blogger posts."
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
        "NO POST: no eligible new Hindi "
        "release in last 12 hours"
    )


if __name__ == "__main__":
    main()
