import bs4
import time
import sqlite3
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.options import Options

def read_events_from_json(file_path):
    import json
    with open(file_path, 'r') as file:
        data = json.load(file)
    return data

def scrape_website(base_url, gender, stroke, distance):
    options = Options()
    options.add_argument("--headless")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
    firstPlace = 1
    all_records = []  # Accumulate all records across pages
    while True:
        url = base_url.format(firstPlace=firstPlace)
        driver.get(url)
        soup = bs4.BeautifulSoup(driver.page_source, 'html.parser')
        # Add your scraping logic here
        entries = soup.find_all('tr', class_=lambda x: x and ('rankingList0' in x or 'rankingList1' in x))
        for entry in entries:
            name = entry.find('td', class_='fullname').get_text(strip=True)
            dateOfBirth = entry.find('td', class_='rankingPlace').get_text(strip=True)
            swim_time = entry.find('td', class_='time').get_text(strip=True)[:5]
            date = entry.find('td', class_='date').get_text(strip=True)
            year = int(date[-4:])
            age = year - int(dateOfBirth)
            db_object = {'gender': gender, 'stroke': stroke, 'distance': distance, 'name': name, 'dateOfBirth': dateOfBirth, 'time': swim_time, 'date': date, 'age': age}
            hash_str = custom_hash(gender, stroke, distance, age, name)
            db_object['hash'] = hash_str
            #print([name for obj in all_records if obj['name'] == name])
            if len([name for obj in all_records if obj['name'] == name]) == 0:
                all_records.append(db_object)

        firstPlace += 25
        print(f"Page {firstPlace // 25}: {len(entries)} entries")
        print(len(all_records))
        if len(all_records) < firstPlace - 1: 
            break
        time.sleep(5)

    driver.quit()
    return all_records

def fetch_data():
    base_url = "https://www.swimrankings.net/index.php?page=rankingDetail&rankingClubId={eventCode}&firstPlace={firstPlace}"
    events = read_events_from_json('swimrankings_urls.json')
    website_data = []
    for gender, strokes in events.items():
        if gender != 'heren':
            continue
        for stroke, distances in strokes.items():
            if stroke != 'vrij slag':
                continue
            for distance, eventCodes in distances.items():
                if distance != '800' and distance != '1500':
                    continue
                event_data = []
                for eventCode in eventCodes:
                    print(f'Fetching data for {gender} - {stroke} - {distance} - EventCode: {eventCode}')
                    url = base_url.format(eventCode=eventCode, firstPlace="{firstPlace}")
                    data = scrape_website(url, gender, stroke, distance)
                    event_data.extend(data)

                parsed_data = []
                for record in event_data:
                    # check if name already exists in parsed_data
                    if not any(d['name'] == record['name'] for d in parsed_data):
                        parsed_data.append(record)
                    # if name exists, check if the new time is better
                    else:
                        for d in parsed_data:
                            if d['name'] == record['name']:
                                if record['time'] < d['time']:
                                    d.update(record)
                                break

                website_data.extend(parsed_data)
    return website_data

def store_data_in_db(data, db_name='swimming_records.db'):
    conn = sqlite3.connect(db_name)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS records (
        hash INTEGER PRIMARY KEY,
        gender TEXT,
        stroke TEXT,
        distance TEXT,
        name TEXT,
        dateOfBirth TEXT,
        time TEXT,
        date TEXT,
        age INTEGER
    )''')
    for record in data:
        # Check if record exists
        c.execute("SELECT time FROM records WHERE hash = ?", (record['hash'],))
        existing = c.fetchone()
        if existing:
            # Update only if new time is better (lower)
            if record['time'] < existing[0]:
                c.execute('''UPDATE records SET time = ?, date = ? WHERE hash = ?''',
                          (record['time'], record['date'], record['hash']))
        else:
            # Insert new record
            c.execute('''INSERT INTO records (gender, stroke, distance, name, dateOfBirth, time, date, age, hash)
                         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                      (record['gender'], record['stroke'], record['distance'], record['name'],
                       record['dateOfBirth'], record['time'], record['date'], record['age'], record['hash']))
    conn.commit()
    conn.close()

def custom_hash(gender, stroke, distance, age, name):
    # Custom algorithm: map fields to numbers and concatenate into an integer
    gender_map = {'heren': 1, 'dames': 2}
    stroke_map = {'vrij slag': 1, 'vlinderslag': 2, 'rugslag': 3, 'schoolslag': 4, 'wisselslag': 5}
    distance_map = {'50': 1, '100': 2, '200': 3, '400': 4, '800': 5, '1500': 6}
    # Simple integer hash for name: sum of ASCII values modulo 99923
    name_hash = sum(ord(c)*26**i for i, c in enumerate(name.lower().replace(" ", "_"))) % 99923
    # Concatenate into a single integer string, then convert to int
    hash_str = f'{gender_map[gender]}{stroke_map[stroke]}{distance_map[distance]}{age:02d}{name_hash:05d}'
    return int(hash_str)

if __name__ == "__main__":
    data = fetch_data()
    store_data_in_db(data)