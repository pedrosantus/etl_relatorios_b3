from playwright.async_api import async_playwright

def browser_session():
    print('ligando o playwright')
    with async_playwright as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(headless =True)
        try:
            yield page
        finally:
            browser.close()