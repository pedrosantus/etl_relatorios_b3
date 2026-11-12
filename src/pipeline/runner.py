import asyncio
from pathlib import Path

from extract import browser_session, abrir_pagina, acessar_relatorio, visualizar_recursos
from extract.pages import DATA_DIR_PADRAO
from extract.reporter import ExtractionReporter


async def extrair_relatorios(
    headless: bool = True,
    destino: Path | None = None,
    reporter: ExtractionReporter | None = None,
) -> None:
    if destino is None:
        destino = DATA_DIR_PADRAO
    if reporter is None:
        reporter = ExtractionReporter()

    reporter.log("INFO", "Inicializando sessão Playwright Chromium...")
    async with browser_session(headless=headless) as page:
        await abrir_pagina(page, reporter=reporter)
        await visualizar_recursos(page)
        await acessar_relatorio(page, reporter=reporter, destino=destino)

if __name__ == "__main__":
    asyncio.run(extrair_relatorios())