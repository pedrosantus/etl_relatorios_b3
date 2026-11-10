from playwright.async_api import Page
import os

url_cvm = "https://dados.cvm.gov.br/dataset/cia_aberta-doc-dfp"

def run_scrapper(page: Page):
    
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
    
async def abrir_pagina(page: Page):
    await page.goto(url_cvm)
    
async def visualizar_recursos(page: Page):
    page.get_by_text("Dicionário de DadosZIP").click()
    

async def acessar_relatorio(page: Page):
    itens = page.locator("ul.nav-simple li.nav-item").filter(has_not_text="Dicionário de Dados")
    total = await itens.count()
    hrefs = [
        el.get_attribute("href") 
        for el in  await itens.all() 
        if el.get_attribute("href") != "#"
    ]

    for href in hrefs:
        url_completa = f"https://dados.cvm.gov.br{href}" 
        await page.goto(url_completa)
        await baixar_recursos(page)


async def baixar_recursos(page: Page):
    with page.expect_download() as download_info:
        page.get_by_role("link", name=" Ir para recurso").click()
    download = download_info.value
    caminho_arquivo = os.path.join(os.getcwd(), download.suggested_filename)
    await download.save_as(caminho_arquivo)