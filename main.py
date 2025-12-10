import requests
import json
import dateparser
from bs4 import BeautifulSoup
from datetime import timezone, timedelta, datetime
import os
import re
import hashlib
from playwright.sync_api import sync_playwright
import time

headers = {"user-agent": "Mozilla/5.0"}
LOCAL_OFFSET = timezone(timedelta(hours=2))
CUTOFF = datetime.now(LOCAL_OFFSET) - timedelta(hours=24) 

def load_all_links_with_playwright():
    base_url = "https://www.tiscali.cz"

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        page = browser.new_page()
        page.goto(base_url)
        page.wait_for_load_state("networkidle")

        print("Načtena úvodní stránka…")

        # Cookie souhlas
        try:
            page.click("button.fc-button.fc-cta-consent.fc-primary-button", timeout=3000)
            time.sleep(1)
        except:
            pass

        load_more_selector = "button.btn.btn-load-more"

        # Najít tlačítko "Načíst další"
        print("Hledám tlačítko 'Načíst další'…")
        for i in range(4):
            if page.locator(load_more_selector).count() > 0:
                print("→ Tlačítko nalezeno!")
                break
            page.mouse.wheel(0, 2000)
            time.sleep(1.2)

        # Kliknout
        if page.locator(load_more_selector).count() > 0:
            print("Klikám na 'Načíst další'…")
            page.click(load_more_selector)
            time.sleep(2)
        else:
            print("Tlačítko nenalezeno, pokračuji…")

        print("Scrolluji až na konec stránky…")

        last_height = 0
        same_counter = 0
        last_article_count = 0

        for i in range(1000):
            # Scroll dolů
            page.mouse.wheel(0, 500)
            time.sleep(0.25)  # ❗ delší pauza → necháme články načíst

            # Aktuální výška stránky
            new_height = page.evaluate("document.body.scrollHeight")

            # Aktuální počet článků
            current_article_count = page.locator("h3.media-title a").count()

            print(f"Scroll {i}: vyska={new_height}, článků={current_article_count}")

            # Kontrola, zda nepřibylo nic nového
            if new_height == last_height and current_article_count == last_article_count:
                same_counter += 1
                if same_counter >= 3:
                    print("→ Konec stránky – nic nového se nenačítá.")
                    break
            else:
                same_counter = 0

            last_height = new_height
            last_article_count = current_article_count

        # Načíst odkazy
        links = page.eval_on_selector_all(
            "h3.media-title a",
            "els => els.map(e => e.href)"
        )

        print(f"Nalezeno celkem {len(links)} odkazů.")
        browser.close()
        return links





def save_article_to_json(url, dt):
    r = requests.get(url, headers=headers)
    soup = BeautifulSoup(r.text, "html.parser")
    full_text = soup.get_text(separator=" ", strip=True)

    # Regexy
    temperature_match = re.search(r'[+-]?\s*\d+\s*°\s*C', full_text)
    temperature = temperature_match.group(0).strip() if temperature_match else None
    link_match = re.search(r'https?:\/\/(www\.)?[-a-zA-Z0-9@:%._\+~#=]{1,256}\.[a-zA-Z0-9()]{1,6}\b([-a-zA-Z0-9()@:%_\+.~#?&//=]*)', full_text)
    link = link_match.group(0).strip() if link_match else None
    cost_match = re.search(r'[+-]?\s*\d{1,3}(?:[\s ]\d{3})*(?:[.,]\d+)?\s*Kč', full_text)
    cost = cost_match.group(0).strip() if cost_match else None

    title = soup.select_one('.object-title.h1').text.strip() if soup.select_one('.object-title.h1') else "unknown"
    author = soup.select_one('a[data-ga-category="content"][data-ga-action="autor"]').text.strip() if soup.select_one('a[data-ga-category="content"][data-ga-action="autor"]') else "unknown"

    year = dt.year
    month = f"{dt.month:02d}"
    day = f"{dt.day:02d}"
    date_iso = dt.isoformat()

    category = [tag.text.strip() for tag in soup.select('a[data-ga-action="kategorie-clanku"]')]
    perex = soup.select_one(".perex").text.strip() if soup.select_one(".perex") else ""
    inner_text = soup.select_one("#article-content").text.strip() if soup.select_one("#article-content") else ""
    main_image_url = soup.select_one('img')['src'].strip() if soup.select_one('img') else ""
    
    tags = [tag.text.strip() for tag in soup.select('div.col.pl-0 span.small, a.btn.btn-extra-sm.btn-default')]
    tags.append(temperature)
    tags.append(link)
    tags.append(cost)

    sources = [source.text.strip() for source in soup.select('div.col.pl-0 span.small, a.small')]

    #regular_expression_temperature = r'\d+\s*°\s*C'

    article_data = {
        "title": title,
        "url": url,
        "date": date_iso,
        "author": author,
        "sources": sources,
        "category": category,
        "perex": perex,
        "inner_text": inner_text,
        "main_image_url": main_image_url,
        "tags": tags
    }

    folder_path = f"Tiscali_scraper/Tiscali/{year}/{month}"
    os.makedirs(folder_path, exist_ok=True)

    title_hash = hashlib.md5(url.encode('utf-8')).hexdigest()[:8]
    file_name = re.sub(r'[\\/*?:"<>|]', "_", f"tiscali_{year}{month}{day}_{title_hash}")

    with open(f"{folder_path}/{file_name}.json", mode="w", encoding="utf-8") as write_file:
        json.dump(article_data, write_file, ensure_ascii=False, indent=4)


def scrape_main_page():
    base_url = "https://www.tiscali.cz"
    r = requests.get(base_url, headers=headers)
    soup = BeautifulSoup(r.text, "html.parser")

    links = load_all_links_with_playwright()  #[a.get("href") for a in soup.select("h3.media-title a") if a.get("href")]
    full_links = []
    for link in links:
        if not link.startswith("http"):
            link = base_url + link
        if link not in full_links:
            full_links.append(link)

    print(f"Nalezeno {len(full_links)} článků na hlavní stránce.")

    downloaded_count = 0

    for i, url in enumerate(full_links, start=1):
        try:
            r_article = requests.get(url, headers=headers)
            soup_article = BeautifulSoup(r_article.text, "html.parser")
            date_text = soup_article.select_one('p.content-color.small.mb-2').text.split('|')[0].strip()
            dt = dateparser.parse(date_text, languages=['cs'])
            if not dt:
                print(f"[{i}/{len(full_links)}] Neznámý formát datumu, přeskakuji... {url}")
                continue
            dt = dt.replace(tzinfo=LOCAL_OFFSET)
            #if dt < CUTOFF:
                #print(f"[{i}/{len(full_links)}] Přeskakuji starý článek: {url}")
                #continue

            title_hash = hashlib.md5(url.encode('utf-8')).hexdigest()[:8]
            base_folder = "Tiscali_scraper/Tiscali"
            already_exists = any(title_hash in fname for root, _, files in os.walk(base_folder) for fname in files)
            if already_exists:
                print(f"[{i}/{len(full_links)}] Článek už existuje, přeskakuji... {url}")
                continue

            print(f"[{i}/{len(full_links)}] Stahuji a ukládám: {url}")
            save_article_to_json(url, dt)
            downloaded_count += 1

        except Exception as e:
            print(f"[{i}/{len(full_links)}] Není tiscali.cz článek, přeskakuji... {url}")

    print(f"\nStaženo a uloženo nových článků: {downloaded_count}")


if __name__ == "__main__":
    scrape_main_page()


# K automatickému spouštění tohoto skriptu bych použil např. cron (Linux) nebo Task Scheduler (Windows),
# dá se samozřejmě nastavit timer přímo ve skriptu, ale není to ideální z důvodu spolehlivosti, správy úloh,
# logování, možné chybě v kódu apod.
