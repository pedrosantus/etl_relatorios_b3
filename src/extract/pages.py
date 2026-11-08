from playwright.async_api import Page

from extract.scrapper import api_tracker

def page_runner(page:Page):
    page.goto("https://www.b3.com.br/pt_br/produtos-e-servicos/negociacao/renda-variavel/acoes/consultas/informacoes-por-periodo/relatorios-estruturados/")
    page.locator("#bvmf_iframe").content_frame.get_by_role("combobox", name="Categoria do documento").click()
    page.get_by_role("button", name="ACEITAR TODOS OS COOKIES").click()
    page.locator("#bvmf_iframe").content_frame.get_by_role("option", name="DFP-Demonstrações Financeiras").click()
    page.on('response', api_tracker)
    page.locator("#bvmf_iframe").content_frame.locator("#endDate").click()
    page.locator("#bvmf_iframe").content_frame.locator("#initialDate").click()
    page.locator("#bvmf_iframe").content_frame.get_by_role("row", name="2025 - FRE-Formulário de").get_by_label("Download").click()
    page.locator("#bvmf_iframe").content_frame.locator("b3-button").filter(has_text="Buscar").click()
    page.locator("#bvmf_iframe").content_frame.locator("#endDate").click()
    page.locator("#bvmf_iframe").content_frame.get_by_role("textbox", name="Digite uma data no formato DD", description=" O período deve ser menor ou igual a 30 dias.").click()
    page.locator("#bvmf_iframe").content_frame.locator("b3-button").filter(has_text="Buscar").click()
    page.locator("#bvmf_iframe").content_frame.locator("#initialDate").click()
    page.locator("#bvmf_iframe").content_frame.get_by_label("segunda-feira, 28 de setembro de").click()
    page.locator("#bvmf_iframe").content_frame.get_by_role("button", name="Buscar").click()