import asyncio
from extract import browser_session, abrir_pagina, acessar_relatorio, visualizar_recursos

async def extrair_relatorios():
    async with browser_session() as page:
        await abrir_pagina(page)
        await visualizar_recursos(page)
        await acessar_relatorio(page)

if __name__ == "__main__":
    asyncio.run(extrair_relatorios())