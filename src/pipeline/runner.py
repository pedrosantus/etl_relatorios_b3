import argparse
import asyncio
from pathlib import Path
from typing import Optional
import pandas as pd

from extract import browser_session, abrir_pagina, acessar_relatorio, visualizar_recursos
from extract.pages import DATA_DIR_PADRAO
from extract.reporter import ExtractionReporter
from load import (
    ARQUIVO_SAIDA_PADRAO,
    DIRETORIO_EMPRESAS_PADRAO,
    carregar_consolidado,
    carregar_por_empresa,
)
from transformer import PADRAO_CONTA_PADRAO, consolidar_csvs, extrair_todos_zips


async def extrair_relatorios(
    headless: bool = True,
    destino: Path | None = None,
    reporter: ExtractionReporter | None = None,
) -> None:
    """
    Etapa 1: Download dos relatórios ZIP da CVM via Playwright.
    """
    if destino is None:
        destino = DATA_DIR_PADRAO
    if reporter is None:
        reporter = ExtractionReporter()

    reporter.log("INFO", "Inicializando sessão Playwright Chromium...")
    async with browser_session(headless=headless) as page:
        await abrir_pagina(page, reporter=reporter)
        await visualizar_recursos(page)
        await acessar_relatorio(page, reporter=reporter, destino=destino)


def transformar_e_carregar(
    diretorio_raw: Path | None = None,
    caminho_saida: Path | None = None,
    diretorio_empresas: Path | None = None,
    separar_por_empresa: bool = True,
    padrao_conta: str = PADRAO_CONTA_PADRAO,
    empresa: Optional[str] = None,
    reporter: ExtractionReporter | None = None,
) -> pd.DataFrame:
    """
    Etapas 2 e 3: Extrai os ZIPs, filtra os CSVs (contas sintéticas nível 1 e 2 por padrão),
    salva o grande CSV consolidado e separa os arquivos por empresa/ano/demonstrativo.
    """
    if diretorio_raw is None:
        diretorio_raw = DATA_DIR_PADRAO
    if caminho_saida is None:
        caminho_saida = ARQUIVO_SAIDA_PADRAO
    if reporter is None:
        reporter = ExtractionReporter()

    diretorio_raw = Path(diretorio_raw)
    caminho_saida = Path(caminho_saida)

    if diretorio_empresas is None:
        diretorio_empresas = (
            DIRETORIO_EMPRESAS_PADRAO
            if caminho_saida == ARQUIVO_SAIDA_PADRAO
            else caminho_saida.parent / "empresas"
        )
    else:
        diretorio_empresas = Path(diretorio_empresas)

    # 1. Extração dos zips
    reporter.log("INFO", f"Descompactando arquivos ZIP em {diretorio_raw.name}...")
    extrair_todos_zips(diretorio_raw, reporter=reporter)

    # 2. Processamento e filtro dos CSVs das pastas
    reporter.log(
        "INFO",
        f"Filtrando contas '{padrao_conta}' e descartando arquivos sem código contábil...",
    )
    df_consolidado = consolidar_csvs(
        diretorio_entrada=diretorio_raw,
        caminho_saida_csv=None,
        padrao_conta=padrao_conta,
        empresa=empresa,
        recursivo=True,
        reporter=reporter,
    )

    if df_consolidado.empty:
        reporter.log("AVISO", "Nenhum dado encontrado para consolidar.")
        return df_consolidado

    # 3. Carregamento do consolidado no destino final
    reporter.log("INFO", f"Salvando {len(df_consolidado)} registros em {caminho_saida}...")
    arquivo_salvo = carregar_consolidado(df_consolidado, caminho_saida=caminho_saida)
    reporter.log(
        "SUCESSO",
        f"Grande CSV gerado: {arquivo_salvo.name} ({len(df_consolidado)} registros)",
    )

    # 4. Separação por empresa / ano / demonstrativo
    if separar_por_empresa:
        carregar_por_empresa(
            df_consolidado,
            diretorio_saida=diretorio_empresas,
            reporter=reporter,
        )

    return df_consolidado


async def executar_pipeline(
    headless: bool = True,
    diretorio_raw: Path | None = None,
    caminho_saida: Path | None = None,
    diretorio_empresas: Path | None = None,
    separar_por_empresa: bool = True,
    baixar: bool = True,
    padrao_conta: str = PADRAO_CONTA_PADRAO,
    empresa: Optional[str] = None,
    reporter: ExtractionReporter | None = None,
) -> pd.DataFrame:
    """
    Pipeline completa de ponta a ponta:
    1. Download dos arquivos ZIP da CVM (se baixar=True).
    2. Extração de cada ZIP em suas pastas.
    3. Leitura de cada CSV, ignorando arquivos sem CD_CONTA.
    4. Filtragem de contas conforme o padrão definido (por padrão, níveis 1 e 2).
    5. Consolidação e gravação do grande CSV em data/processed.
    6. Separação em data/processed/empresas/<EMPRESA>/<ANO>/<DEMONSTRATIVO>.csv.
    """
    if diretorio_raw is None:
        diretorio_raw = DATA_DIR_PADRAO
    if caminho_saida is None:
        caminho_saida = ARQUIVO_SAIDA_PADRAO
    if reporter is None:
        reporter = ExtractionReporter()

    if baixar:
        reporter.log("INFO", ">>> Iniciando Etapa 1/3: Download dos dados CVM...")
        await extrair_relatorios(headless=headless, destino=diretorio_raw, reporter=reporter)
    else:
        reporter.log("INFO", ">>> Pulando download: utilizando arquivos existentes.")

    reporter.log("INFO", ">>> Iniciando Etapas 2 e 3: Extração, Transformação e Carga...")
    # Executa o processamento pesado em thread separada para não travar event loop assíncrono
    df_resultado = await asyncio.to_thread(
        transformar_e_carregar,
        diretorio_raw=diretorio_raw,
        caminho_saida=caminho_saida,
        diretorio_empresas=diretorio_empresas,
        separar_por_empresa=separar_por_empresa,
        padrao_conta=padrao_conta,
        empresa=empresa,
        reporter=reporter,
    )

    reporter.log("SUCESSO", ">>> Pipeline ETL concluída com sucesso!")
    return df_resultado


def main() -> None:
    parser = argparse.ArgumentParser(description="Pipeline ETL de Relatórios CVM / B3")
    parser.add_argument(
        "--sem-download",
        action="store_true",
        help="Pula o download via browser e processa os zips/pastas existentes em data/raw",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        default=True,
        help="Executa o browser em modo headless (padrão: True)",
    )
    parser.add_argument(
        "--empresa",
        type=str,
        default=None,
        help="Filtra por empresa específica (ex: 'PETROBRAS')",
    )
    parser.add_argument(
        "--conta",
        type=str,
        default=PADRAO_CONTA_PADRAO,
        help=f"Padrão regex para CD_CONTA (padrão: '{PADRAO_CONTA_PADRAO}')",
    )
    parser.add_argument(
        "--saida",
        type=str,
        default=None,
        help="Caminho do CSV consolidado de saída (padrão: data/processed/relatorio_cvm_contas_01.csv)",
    )
    parser.add_argument(
        "--saida-empresas",
        type=str,
        default=None,
        help="Pasta de saída separada por empresa/ano/demonstrativo (padrão: data/processed/empresas)",
    )
    parser.add_argument(
        "--sem-separar-empresas",
        action="store_true",
        help="Gera apenas o CSV consolidado, sem separar por empresa",
    )

    args = parser.parse_args()

    caminho_saida = Path(args.saida) if args.saida else ARQUIVO_SAIDA_PADRAO
    diretorio_empresas = Path(args.saida_empresas) if args.saida_empresas else None

    asyncio.run(
        executar_pipeline(
            headless=args.headless,
            baixar=not args.sem_download,
            padrao_conta=args.conta,
            empresa=args.empresa,
            caminho_saida=caminho_saida,
            diretorio_empresas=diretorio_empresas,
            separar_por_empresa=not args.sem_separar_empresas,
        )
    )


if __name__ == "__main__":
    main()
