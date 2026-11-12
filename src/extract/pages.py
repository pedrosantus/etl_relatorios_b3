from pathlib import Path

from playwright.async_api import Page

from extract.reporter import ExtractionReporter

url_cvm = "https://dados.cvm.gov.br/dataset/cia_aberta-doc-dfp"

DATA_DIR_PADRAO = Path(__file__).resolve().parent.parent.parent.joinpath("data").joinpath("raw")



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

async def abrir_pagina(page: Page, reporter: ExtractionReporter | None = None):
    if reporter is None:
        reporter = ExtractionReporter()
    reporter.log("INFO", "Acessando catálogo de relatórios CVM...")
    await page.goto(url_cvm)

async def visualizar_recursos(page: Page):
    await page.get_by_text("Dicionário de DadosZIP").click()

async def acessar_relatorio(
    page: Page,
    reporter: ExtractionReporter | None = None,
    destino: Path | None = None,
):
    if reporter is None:
        reporter = ExtractionReporter()
    if destino is None:
        destino = DATA_DIR_PADRAO

    itens = page.locator("ul.nav-simple li.nav-item a").filter(has_not_text="Dicionário de Dados")
    elementos = await itens.all()
    links = []
    for el in elementos:
        href = await el.get_attribute("href")
        if href and href != "#" and href.startswith("/dataset/cia_aberta-doc-dfp/resource/"):
            links.append(href)

    total = len(links)
    reporter.log("INFO", f"{total} recursos encontrados")
    reporter.progress(0, total, "")

    indice = 0
    for href in links:
        url_completa = f"https://dados.cvm.gov.br{href}"
        await page.goto(url_completa)
        await baixar_recursos(page, reporter, destino, indice, total)
        indice = indice + 1

async def baixar_recursos(
    page: Page,
    reporter: ExtractionReporter | None = None,
    destino: Path | None = None,
    indice: int = 0,
    total: int = 1,
):
    if reporter is None:
        reporter = ExtractionReporter()
    if destino is None:
        destino = DATA_DIR_PADRAO

    async with page.expect_download() as download_info:
        await page.get_by_role("link", name=" Ir para recurso").click()
    download = await download_info.value
    nome = download.suggested_filename
    reporter.log("DOWNLOAD", f"Iniciado: {nome} -> {destino}")
    reporter.progress(indice, total, nome)
    destino.mkdir(parents=True, exist_ok=True)
    caminho_arquivo = destino.joinpath(nome)
    await download.save_as(caminho_arquivo)
    mb = caminho_arquivo.stat().st_size / 1_048_576
    reporter.log("SUCESSO", f"Concluído: {nome} ({mb:.1f} MB)")
    reporter.progress(indice + 1, total, nome)