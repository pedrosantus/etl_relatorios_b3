from playwright.async_api import Page

from extract.scrapper import api_tracker
def run_scrapper(page: Page):
    
    page.goto("https://dados.cvm.gov.br/dataset/cia_aberta-doc-dfp")
    page.get_by_role("link", name=" Explorar").nth(1).click()
    with page.expect_download() as download_info:
        with page.expect_popup() as page1_info:
            page.get_by_role("link", name=" Ir para recurso").click()
        page1 = page1_info.value
    download = download_info.value
    page1.close()
    page.get_by_role("link", name=" Explorar").nth(2).click()
    with page.expect_download() as download1_info:
        with page.expect_popup() as page2_info:
            page.get_by_role("link", name=" Ir para recurso").click()
        page2 = page2_info.value
    download1 = download1_info.value
    page2.close()