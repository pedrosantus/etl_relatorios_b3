from extract.browser import browser_session

def main():
    with browser_session as bs:
        print('funcionou')