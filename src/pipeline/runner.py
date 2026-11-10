from playwright.async_api import Page
from extract import abrir_pagina, acessar_relatorio, visualizar_recursos
from extract.browser import browser_session

async def extrair_relatorios(page: Page):
    async with browser_session() as page:
        await abrir_pagina(page)
        await visualizar_recursos(page)
        await acessar_relatorio(page)
   
    
extrair_relatorios()