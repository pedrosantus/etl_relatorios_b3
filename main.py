from extract.browser import browser_session
from extract.scrapper import api_tracker

def main():
    with browser_session as bs:
        metadados = api_tracker(page)