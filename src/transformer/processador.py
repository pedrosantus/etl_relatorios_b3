import os
import re
import zipfile
from pathlib import Path
from typing import List, Optional, Union
import pandas as pd

from extract.reporter import ExtractionReporter

PADRAO_CONTA_PADRAO = r"^\d+(\.\d{2})?$"
COLUNAS_CONTA_CANDIDATAS = (
    "CD_CONTA",
    "Codigo Conta",
    "cd_conta",
    "CODIGO_CONTA",
    "Cod_Conta",
)


def extrair_zip(
    caminho_zip: Union[str, Path],
    destino: Optional[Union[str, Path]] = None,
    reporter: Optional[ExtractionReporter] = None,
) -> Path:
    """
    Descompacta um arquivo .zip para um diretório de destino.
    Se o destino não for especificado, cria uma pasta com o mesmo nome do arquivo zip.
    """
    caminho_zip = Path(caminho_zip)
    if not caminho_zip.is_file():
        raise FileNotFoundError(f"Arquivo zip não encontrado: {caminho_zip}")

    if destino is None:
        destino = caminho_zip.parent / caminho_zip.stem
    else:
        destino = Path(destino)

    destino.mkdir(parents=True, exist_ok=True)

    if reporter:
        reporter.log("INFO", f"Descompactando {caminho_zip.name} -> {destino.name}/")

    with zipfile.ZipFile(caminho_zip, "r") as z:
        for info in z.infolist():
            if info.is_dir():
                continue

            caminho_arquivo = destino / info.filename
            caminho_arquivo.parent.mkdir(parents=True, exist_ok=True)

            if caminho_arquivo.suffix.lower() == ".csv":
                conteudo_bytes = z.read(info)
                try:
                    texto = conteudo_bytes.decode("utf-8")
                except UnicodeDecodeError:
                    texto = conteudo_bytes.decode("latin1")
                caminho_arquivo.write_text(texto, encoding="utf-8")
            else:
                z.extract(info, destino)

    return destino


def extrair_todos_zips(
    diretorio_origem: Union[str, Path],
    diretorio_destino: Optional[Union[str, Path]] = None,
    reporter: Optional[ExtractionReporter] = None,
) -> List[Path]:
    """
    Localiza e extrai todos os arquivos .zip presentes em um diretório.
    """
    diretorio_origem = Path(diretorio_origem)
    if not diretorio_origem.is_dir():
        raise NotADirectoryError(f"Diretório não encontrado: {diretorio_origem}")

    pastas_extraidas: List[Path] = []
    zips = sorted(diretorio_origem.glob("*.zip"))
    total = len(zips)

    if reporter:
        reporter.log("INFO", f"{total} arquivos ZIP encontrados em {diretorio_origem.name}")

    for idx, zip_path in enumerate(zips, start=1):
        if diretorio_destino:
            destino = Path(diretorio_destino) / zip_path.stem
        else:
            destino = diretorio_origem / zip_path.stem

        if reporter:
            reporter.progress(idx - 1, total, zip_path.name)

        pasta = extrair_zip(zip_path, destino=destino, reporter=reporter)
        pastas_extraidas.append(pasta)

        if reporter:
            reporter.progress(idx, total, zip_path.name)

    return pastas_extraidas


def _encontrar_coluna_conta(colunas: List[str]) -> Optional[str]:
    """
    Identifica o nome da coluna que contém o código da conta contábil.
    Compatível com os formatos da CVM (CD_CONTA) e Excel legados (Codigo Conta).
    """
    colunas_map = {c.strip().upper(): c for c in colunas}

    for cand in COLUNAS_CONTA_CANDIDATAS:
        if cand.upper() in colunas_map:
            return colunas_map[cand.upper()]
    return None


def processar_csv(
    caminho_csv: Union[str, Path],
    padrao_conta: str = PADRAO_CONTA_PADRAO,
    empresa: Optional[str] = None,
    sep: str = ";",
    encoding: str = "utf-8",
) -> Optional[pd.DataFrame]:
    """
    Processa um único arquivo CSV:
    - Ignora arquivos que não possuem coluna de conta contábil (ex: composição de capital, parecer).
    - Filtra as contas que correspondem ao padrão regex fornecido (por padrão, contas sintéticas de nível 1 e 2: 1, 1.01, 1.02, 3.01..3.99).
    - Adiciona metadados de rastreamento (Arquivo_Origem, Empresa).
    """
    caminho = Path(caminho_csv)
    if not caminho.is_file():
        return None

    dtype_contas = {col: str for col in COLUNAS_CONTA_CANDIDATAS}

    try:
        df = pd.read_csv(
            caminho, sep=sep, encoding=encoding, dtype=dtype_contas, low_memory=False
        )
    except UnicodeDecodeError:
        df = pd.read_csv(
            caminho, sep=sep, encoding="latin1", dtype=dtype_contas, low_memory=False
        )
    except Exception as e:
        print(f"Aviso: Erro ao ler '{caminho.name}': {e}")
        return None

    col_conta = _encontrar_coluna_conta(list(df.columns))
    if not col_conta:
        # Pula arquivos que não possuem contas contábeis (ex: composicao_capital, parecer)
        return None

    # Normaliza a coluna de conta para texto sem espaços extras
    df[col_conta] = df[col_conta].astype(str).str.strip()

    # Filtra as linhas conforme o padrão regex (ex: contas sintéticas nível 1 e 2)
    filtro = df[col_conta].str.match(padrao_conta, na=False)
    df_filtrado = df[filtro].copy()

    if df_filtrado.empty:
        return None

    # Metadados de rastreio
    df_filtrado["Arquivo_Origem"] = caminho.name
    df_filtrado["Aba_Origem"] = caminho.stem

    # Tratamento da empresa
    if empresa:
        if "DENOM_CIA" in df_filtrado.columns:
            df_filtrado = df_filtrado[
                df_filtrado["DENOM_CIA"].str.contains(empresa, case=False, na=False)
            ].copy()
        df_filtrado["Empresa"] = empresa
    elif "DENOM_CIA" in df_filtrado.columns:
        df_filtrado["Empresa"] = df_filtrado["DENOM_CIA"]

    return df_filtrado if not df_filtrado.empty else None


def processar_pasta_csvs(
    diretorio: Union[str, Path],
    padrao_conta: str = PADRAO_CONTA_PADRAO,
    empresa: Optional[str] = None,
    recursivo: bool = True,
    sep: str = ";",
    encoding: str = "utf-8",
    reporter: Optional[ExtractionReporter] = None,
) -> List[pd.DataFrame]:
    """
    Percorre uma pasta (e opcionalmente subpastas), processando todos os CSVs encontrados.
    Retorna a lista de retalhos (DataFrames filtrados).
    """
    diretorio = Path(diretorio)
    if not diretorio.is_dir():
        raise NotADirectoryError(f"Diretório não encontrado: {diretorio}")

    padrao_busca = "**/*.csv" if recursivo else "*.csv"
    arquivos_csv = sorted(diretorio.glob(padrao_busca))
    total = len(arquivos_csv)

    if reporter:
        reporter.log("INFO", f"Analisando {total} arquivos CSV para filtragem de contas...")

    retalhos: List[pd.DataFrame] = []

    for idx, arq in enumerate(arquivos_csv, start=1):
        if reporter:
            reporter.progress(idx, total, arq.name)

        df_filtrado = processar_csv(
            caminho_csv=arq,
            padrao_conta=padrao_conta,
            empresa=empresa,
            sep=sep,
            encoding=encoding,
        )
        if df_filtrado is not None and not df_filtrado.empty:
            retalhos.append(df_filtrado)

    return retalhos


def consolidar_csvs(
    diretorio_entrada: Union[str, Path],
    caminho_saida_csv: Optional[Union[str, Path]] = None,
    padrao_conta: str = PADRAO_CONTA_PADRAO,
    empresa: Optional[str] = None,
    recursivo: bool = True,
    sep_saida: str = ";",
    encoding_saida: str = "utf-8-sig",
    reporter: Optional[ExtractionReporter] = None,
) -> pd.DataFrame:
    """
    Lê os CSVs das pastas, filtra apenas as contas selecionadas (por padrão, níveis 1 e 2),
    concatena tudo em um grande DataFrame e opcionalmente salva em um grande CSV consolidado.
    """
    retalhos = processar_pasta_csvs(
        diretorio=diretorio_entrada,
        padrao_conta=padrao_conta,
        empresa=empresa,
        recursivo=recursivo,
        reporter=reporter,
    )

    if not retalhos:
        msg = "Nenhum dado encontrado para os critérios fornecidos."
        if reporter:
            reporter.log("AVISO", msg)
        else:
            print(msg)
        return pd.DataFrame()

    if reporter:
        reporter.log("INFO", f"Concatenando {len(retalhos)} demonstrativos contábeis...")

    df_consolidado = pd.concat(retalhos, ignore_index=True)

    if caminho_saida_csv:
        caminho_saida = Path(caminho_saida_csv)
        caminho_saida.parent.mkdir(parents=True, exist_ok=True)
        df_consolidado.to_csv(
            caminho_saida,
            sep=sep_saida,
            index=False,
            encoding=encoding_saida,
        )
        msg_sucesso = (
            f"Consolidado salvo em: {caminho_saida.name} ({len(df_consolidado)} linhas)"
        )
        if reporter:
            reporter.log("SUCESSO", msg_sucesso)
        else:
            print(msg_sucesso)

    return df_consolidado


def extrair_e_consolidar(
    diretorio_zips: Union[str, Path],
    diretorio_extracao: Optional[Union[str, Path]] = None,
    caminho_saida_csv: Optional[Union[str, Path]] = None,
    padrao_conta: str = PADRAO_CONTA_PADRAO,
    empresa: Optional[str] = None,
    reporter: Optional[ExtractionReporter] = None,
) -> pd.DataFrame:
    """
    Pipeline de transformação:
    1. Extrai todos os arquivos .zip de um diretório.
    2. Lê os CSVs dentro das pastas extraídas, ignorando os sem CD_CONTA.
    3. Filtra contas conforme o padrão definido (por padrão, níveis 1 e 2).
    4. Junta tudo em um grande CSV.
    """
    diretorio_zips = Path(diretorio_zips)
    if diretorio_extracao is None:
        diretorio_extracao = diretorio_zips

    if reporter:
        reporter.log("INFO", f"Extraindo ZIPs em {diretorio_zips}...")
    else:
        print(f"Extraindo zips em {diretorio_zips}...")

    extrair_todos_zips(
        diretorio_zips, diretorio_destino=diretorio_extracao, reporter=reporter
    )

    if reporter:
        reporter.log("INFO", f"Processando CSVs e filtrando contas em {diretorio_extracao}...")
    else:
        print(f"Processando e consolidando CSVs de {diretorio_extracao}...")

    return consolidar_csvs(
        diretorio_entrada=diretorio_extracao,
        caminho_saida_csv=caminho_saida_csv,
        padrao_conta=padrao_conta,
        empresa=empresa,
        reporter=reporter,
    )
