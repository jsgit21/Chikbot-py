import os
import requests
from dotenv import load_dotenv

load_dotenv()

endpoint = f"{os.getenv('SITE_API_BASE')}/api/v1/announcements"
site_headers = {'Authorization': f"Bearer {os.getenv('SITE_API_KEY')}"}
TIMEOUT = 10


def fetch_announcements():
    response = requests.get(endpoint, headers=site_headers, timeout=TIMEOUT)
    response.raise_for_status()
    return response.json()['announcements']


def mark_delivered(key):
    url = f'{endpoint}/{key}/delivery'
    response = requests.put(url, headers=site_headers, timeout=TIMEOUT)
    response.raise_for_status()
