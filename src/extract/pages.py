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
    await page.get_by_text("Dicionário de DadosZIP").click()

async def acessar_relatorio(page: Page):
    itens = page.locator("ul.nav-simple li.nav-item a").filter(has_not_text="Dicionário de Dados")
    elementos = await itens.all()

    for el in elementos:
        href = await el.get_attribute("href")
        if href and href != "#" and href.startswith("/dataset/cia_aberta-doc-dfp/resource/"):
            print(f"Acessando recurso: {href}")
            url_completa = f"https://dados.cvm.gov.br{href}"
            await page.goto(url_completa)
            await baixar_recursos(page)

async def baixar_recursos(page: Page):
    async with page.expect_download() as download_info:
        await page.get_by_role("link", name=" Ir para recurso").click()
    download = await download_info.value
    caminho_arquivo = os.path.join(os.getcwd(),"data/raw" ,download.suggested_filename)
    await download.save_as(caminho_arquivo)