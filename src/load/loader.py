import csv
import hashlib
import re
import unicodedata
from collections.abc import Iterable
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import pandas as pd

from extract.reporter import ExtractionReporter

DIRETORIO_PROCESSED_PADRAO = (
    Path(__file__).resolve().parent.parent.parent.joinpath("data").joinpath("processed")
)
ARQUIVO_SAIDA_PADRAO = DIRETORIO_PROCESSED_PADRAO / "relatorio_cvm_contas_01.csv"
DIRETORIO_EMPRESAS_PADRAO = DIRETORIO_PROCESSED_PADRAO / "empresas"


def sanitizar_nome_arquivo(nome: str, padrao: str = "SEM_NOME") -> str:
    """
    Converte um texto (ex: razão social ou demonstrativo) em um nome seguro
    para pastas e arquivos em qualquer sistema operacional.
    """
    texto = unicodedata.normalize("NFKD", str(nome).strip())
    texto = texto.encode("ascii", "ignore").decode("ascii")
    texto = re.sub(r"[^A-Za-z0-9]+", "_", texto).strip("_")
    return texto or padrao


def _identificar_coluna_empresa(df: pd.DataFrame) -> str:
    """
    Identifica a coluna de razão social da empresa, priorizando DENOM_CIA.
    """
    if "DENOM_CIA" in df.columns:
        return "DENOM_CIA"
    if "Empresa" in df.columns:
        return "Empresa"
    raise ValueError(
        "DataFrame não possui coluna de empresa ('DENOM_CIA' ou 'Empresa')."
    )


def _mapear_pastas_empresas(nomes_empresas: Iterable[str]) -> Dict[str, str]:
    """
    Mapeia cada razão social distinta para um nome de pasta sanitizado e único.
    Em caso de colisão (ex: nomes que diferem apenas por acento ou pontuação),
    adiciona um sufixo determinístico curto para evitar sobrescrita.
    """
    mapa: Dict[str, str] = {}
    usados_ci: Dict[str, str] = {}

    for nome in sorted(set(nomes_empresas)):
        base = sanitizar_nome_arquivo(nome, padrao="SEM_EMPRESA")
        chave_ci = base.lower()
        if chave_ci not in usados_ci:
            mapa[nome] = base
            usados_ci[chave_ci] = nome
        else:
            sufixo = hashlib.sha1(nome.encode("utf-8")).hexdigest()[:6].upper()
            candidato = f"{base}_{sufixo}"
            while candidato.lower() in usados_ci:
                sufixo = hashlib.sha1(candidato.encode("utf-8")).hexdigest()[:6].upper()
                candidato = f"{base}_{sufixo}"
            mapa[nome] = candidato
            usados_ci[candidato.lower()] = nome

    return mapa


def _extrair_anos(df: pd.DataFrame) -> List[str]:
    """
    Extrai o ano de referência (4 dígitos) para cada linha.
    Prioridade: DT_REFER -> sufixo '_AAAA' em Aba_Origem -> 'sem_ano'.
    """
    anos: Optional[pd.Series] = None

    if "DT_REFER" in df.columns:
        anos = df["DT_REFER"].astype("string").str.extract(r"(\d{4})", expand=False)

    if "Aba_Origem" in df.columns:
        extraido_aba = (
            df["Aba_Origem"].astype("string").str.extract(r"_(\d{4})$", expand=False)
        )
        anos = extraido_aba if anos is None else anos.fillna(extraido_aba)

    if anos is None:
        return ["sem_ano"] * len(df)

    return anos.fillna("sem_ano").tolist()


def _extrair_demonstrativos(df: pd.DataFrame) -> List[str]:
    """
    Extrai o identificador do demonstrativo (ex: BPA_con, DRE_ind, DFC_MI_con).
    Prioridade: Aba_Origem -> GRUPO_DFP -> 'demonstrativo'.
    """
    demos: Optional[pd.Series] = None

    if "Aba_Origem" in df.columns:
        aba = df["Aba_Origem"].astype("string").str.strip()
        extraido = aba.str.extract(r"^dfp_cia_aberta_(.+)_\d{4}$", expand=False)
        fallback_aba = aba.str.replace(r"_\d{4}$", "", regex=True)
        demos = extraido.fillna(fallback_aba)
        demos = demos.where(demos.notna() & (demos != ""), pd.NA)

    if "GRUPO_DFP" in df.columns:
        grupo = df["GRUPO_DFP"].astype("string").str.strip()
        grupo = grupo.where(grupo.notna() & (grupo != ""), pd.NA)
        demos = grupo if demos is None else demos.fillna(grupo)

    if demos is None:
        return ["demonstrativo"] * len(df)

    valores = demos.fillna("demonstrativo").tolist()
    cache_sanitizado = {
        valor: sanitizar_nome_arquivo(valor, padrao="demonstrativo")
        for valor in set(valores)
    }
    return [cache_sanitizado[valor] for valor in valores]


def carregar_consolidado(
    df: pd.DataFrame,
    caminho_saida: Optional[Union[str, Path]] = None,
    sep: str = ";",
    encoding: str = "utf-8-sig",
    index: bool = False,
) -> Path:
    """
    Salva o DataFrame consolidado no diretório final (data/processed por padrão).
    """
    if caminho_saida is None:
        caminho_saida = ARQUIVO_SAIDA_PADRAO
    else:
        caminho_saida = Path(caminho_saida)

    caminho_saida.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(caminho_saida, sep=sep, encoding=encoding, index=index)
    return caminho_saida


def carregar_por_empresa(
    df: pd.DataFrame,
    diretorio_saida: Optional[Union[str, Path]] = None,
    coluna_empresa: Optional[str] = None,
    sep: str = ";",
    encoding: str = "utf-8-sig",
    reporter: Optional[ExtractionReporter] = None,
) -> List[Path]:
    """
    Separa e salva o DataFrame consolidado na estrutura:
    <diretorio_saida>/<EMPRESA>/<ANO>/<DEMONSTRATIVO>.csv

    Agrupa por razão social (DENOM_CIA por padrão), mantendo um arquivo CSV
    por ano e demonstrativo dentro da pasta de cada empresa.
    """
    if diretorio_saida is None:
        diretorio_saida = DIRETORIO_EMPRESAS_PADRAO
    else:
        diretorio_saida = Path(diretorio_saida)

    if df.empty:
        if reporter:
            reporter.log("AVISO", "Nenhum registro disponível para separar por empresa.")
        return []

    if coluna_empresa is not None:
        if coluna_empresa not in df.columns:
            raise ValueError(
                f"Coluna de empresa '{coluna_empresa}' não encontrada no DataFrame."
            )
        col_empresa = coluna_empresa
    else:
        col_empresa = _identificar_coluna_empresa(df)

    empresas_raw = (
        df[col_empresa]
        .astype("string")
        .str.strip()
        .fillna("SEM_EMPRESA")
        .replace("", "SEM_EMPRESA")
        .tolist()
    )
    mapa_pastas = _mapear_pastas_empresas(empresas_raw)
    anos = _extrair_anos(df)
    demonstrativos = _extrair_demonstrativos(df)

    colunas = list(df.columns)
    linhas = df.astype(object).where(pd.notna(df), "").to_numpy().tolist()

    por_empresa: Dict[str, Dict[Tuple[str, str], List[List[object]]]] = {}
    for empresa_raw, ano, demo, linha in zip(empresas_raw, anos, demonstrativos, linhas):
        pasta_empresa = mapa_pastas[empresa_raw]
        por_empresa.setdefault(pasta_empresa, {}).setdefault((ano, demo), []).append(linha)

    del linhas

    total_empresas = len(por_empresa)
    if reporter:
        reporter.log(
            "INFO",
            f"Separando dados em {total_empresas} empresas ({diretorio_saida})...",
        )
        reporter.progress(0, total_empresas, "")

    diretorio_saida.mkdir(parents=True, exist_ok=True)
    arquivos_salvos: List[Path] = []

    for idx, pasta_empresa in enumerate(sorted(por_empresa.keys()), start=1):
        grupos = por_empresa[pasta_empresa]
        dir_empresa = diretorio_saida / pasta_empresa
        anos_criados: set[Path] = set()

        for (ano, demo), registros in sorted(grupos.items()):
            dir_ano = dir_empresa / ano
            if dir_ano not in anos_criados:
                dir_ano.mkdir(parents=True, exist_ok=True)
                anos_criados.add(dir_ano)

            caminho_arquivo = dir_ano / f"{demo}.csv"
            with open(caminho_arquivo, "w", encoding=encoding, newline="") as arquivo:
                escritor = csv.writer(arquivo, delimiter=sep, lineterminator="\n")
                escritor.writerow(colunas)
                escritor.writerows(registros)

            arquivos_salvos.append(caminho_arquivo)

        if reporter:
            reporter.progress(idx, total_empresas, pasta_empresa)

    if reporter:
        reporter.log(
            "SUCESSO",
            f"Arquivos por empresa gerados: {len(arquivos_salvos)} CSVs "
            f"em {total_empresas} empresas ({diretorio_saida})",
        )

    return arquivos_salvos
