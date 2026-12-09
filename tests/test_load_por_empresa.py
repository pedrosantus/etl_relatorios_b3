import asyncio
import tempfile
import unittest
import zipfile
from pathlib import Path

import pandas as pd

from extract.reporter import ExtractionReporter
from load import carregar_consolidado, carregar_por_empresa, sanitizar_nome_arquivo
from pipeline import transformar_e_carregar
from viewer.app import EtlApp
from viewer.widgets.download_view import DownloadView


class TestCarregarPorEmpresa(unittest.TestCase):
    def test_sanitizar_nome_arquivo(self) -> None:
        self.assertEqual(sanitizar_nome_arquivo("LWSA S/A"), "LWSA_S_A")
        self.assertEqual(
            sanitizar_nome_arquivo("COMPANHIA ENERGÉTICA DE BRASÍLIA - CEB"),
            "COMPANHIA_ENERGETICA_DE_BRASILIA_CEB",
        )
        self.assertEqual(sanitizar_nome_arquivo("   ///   "), "SEM_NOME")

    def test_estrutura_empresa_ano_demonstrativo(self) -> None:
        df = pd.DataFrame(
            [
                {
                    "CNPJ_CIA": "33.000.167/0001-01",
                    "DT_REFER": "2023-12-31",
                    "DENOM_CIA": "PETROLEO BRASILEIRO S.A. PETROBRAS",
                    "GRUPO_DFP": "DF Consolidado - Balanço Patrimonial Ativo",
                    "CD_CONTA": "1.01",
                    "DS_CONTA": "Ativo Circulante",
                    "VL_CONTA": 100.5,
                    "Arquivo_Origem": "dfp_cia_aberta_BPA_con_2023.csv",
                    "Aba_Origem": "dfp_cia_aberta_BPA_con_2023",
                    "Empresa": "PETROLEO BRASILEIRO S.A. PETROBRAS",
                    "COLUNA_DF": None,
                },
                {
                    "CNPJ_CIA": "33.000.167/0001-01",
                    "DT_REFER": "2023-12-31",
                    "DENOM_CIA": "PETROLEO BRASILEIRO S.A. PETROBRAS",
                    "GRUPO_DFP": "DF Consolidado - Demonstração do Resultado",
                    "CD_CONTA": "3.01",
                    "DS_CONTA": "Receita de Venda",
                    "VL_CONTA": 500.0,
                    "Arquivo_Origem": "dfp_cia_aberta_DRE_con_2023.csv",
                    "Aba_Origem": "dfp_cia_aberta_DRE_con_2023",
                    "Empresa": "PETROLEO BRASILEIRO S.A. PETROBRAS",
                    "COLUNA_DF": None,
                },
                {
                    "CNPJ_CIA": "00.000.000/0001-91",
                    "DT_REFER": "2024-12-31",
                    "DENOM_CIA": "BCO BRASIL S.A.",
                    "GRUPO_DFP": "DF Consolidado - Balanço Patrimonial Ativo",
                    "CD_CONTA": "1.01",
                    "DS_CONTA": "Caixa e Equivalentes",
                    "VL_CONTA": 250.0,
                    "Arquivo_Origem": "dfp_cia_aberta_BPA_con_2024.csv",
                    "Aba_Origem": "dfp_cia_aberta_BPA_con_2024",
                    "Empresa": "BCO BRASIL S.A.",
                    "COLUNA_DF": None,
                },
            ]
        )

        logs: list[tuple[str, str]] = []
        progressos: list[tuple[int, int, str]] = []
        reporter = ExtractionReporter(
            on_log=lambda nivel, msg: logs.append((nivel, msg)),
            on_progress=lambda atual, total, arq: progressos.append((atual, total, arq)),
        )

        with tempfile.TemporaryDirectory() as tmp:
            dir_saida = Path(tmp) / "empresas"
            arquivos = carregar_por_empresa(df, diretorio_saida=dir_saida, reporter=reporter)

            esperados = {
                dir_saida / "PETROLEO_BRASILEIRO_S_A_PETROBRAS" / "2023" / "BPA_con.csv",
                dir_saida / "PETROLEO_BRASILEIRO_S_A_PETROBRAS" / "2023" / "DRE_con.csv",
                dir_saida / "BCO_BRASIL_S_A" / "2024" / "BPA_con.csv",
            }
            self.assertEqual(set(arquivos), esperados)
            for arq in esperados:
                self.assertTrue(arq.is_file())

            # Confere paridade byte a byte com carregar_consolidado
            bpa_petro = dir_saida / "PETROLEO_BRASILEIRO_S_A_PETROBRAS" / "2023" / "BPA_con.csv"
            ref_consolidado = carregar_consolidado(
                df.iloc[[0]], caminho_saida=Path(tmp) / "ref.csv"
            )
            self.assertEqual(bpa_petro.read_bytes(), ref_consolidado.read_bytes())

            lido = pd.read_csv(bpa_petro, sep=";", encoding="utf-8-sig")
            self.assertEqual(len(lido), 1)
            self.assertEqual(lido.loc[0, "CD_CONTA"], 1.01)
            self.assertTrue(pd.isna(lido.loc[0, "COLUNA_DF"]))

            # Progresso reportado por empresa (0/2, 1/2, 2/2)
            self.assertEqual(progressos[0], (0, 2, ""))
            self.assertEqual(progressos[-1][0], 2)
            self.assertEqual(progressos[-1][1], 2)
            self.assertTrue(any(nivel == "SUCESSO" for nivel, _ in logs))

    def test_colisao_sanitizacao_nao_sobrescreve(self) -> None:
        df = pd.DataFrame(
            [
                {
                    "DT_REFER": "2024-12-31",
                    "DENOM_CIA": "EMPRESA EXEMPLO S.A.",
                    "Aba_Origem": "dfp_cia_aberta_BPA_con_2024",
                    "VL_CONTA": 10.0,
                },
                {
                    "DT_REFER": "2024-12-31",
                    "DENOM_CIA": "EMPRESA EXEMPLO S/A",
                    "Aba_Origem": "dfp_cia_aberta_BPA_con_2024",
                    "VL_CONTA": 20.0,
                },
            ]
        )

        with tempfile.TemporaryDirectory() as tmp:
            dir_saida = Path(tmp) / "empresas"
            arquivos = carregar_por_empresa(df, diretorio_saida=dir_saida)
            self.assertEqual(len(arquivos), 2)
            pastas = {arq.parents[1].name for arq in arquivos}
            self.assertEqual(len(pastas), 2)

            total_linhas = sum(len(pd.read_csv(arq, sep=";")) for arq in arquivos)
            self.assertEqual(total_linhas, 2)

    def test_prioriza_denom_cia_mesmo_com_filtro_empresa(self) -> None:
        df = pd.DataFrame(
            [
                {
                    "DT_REFER": "2024-12-31",
                    "DENOM_CIA": "BCO BRASIL S.A.",
                    "Empresa": "BANCO",
                    "Aba_Origem": "dfp_cia_aberta_BPA_con_2024",
                },
                {
                    "DT_REFER": "2024-12-31",
                    "DENOM_CIA": "BANCO INTER S.A.",
                    "Empresa": "BANCO",
                    "Aba_Origem": "dfp_cia_aberta_BPA_con_2024",
                },
            ]
        )

        with tempfile.TemporaryDirectory() as tmp:
            dir_saida = Path(tmp) / "empresas"
            arquivos = carregar_por_empresa(df, diretorio_saida=dir_saida)
            pastas = {arq.parents[1].name for arq in arquivos}
            self.assertEqual(pastas, {"BCO_BRASIL_S_A", "BANCO_INTER_S_A"})

    def test_fallbacks_sem_aba_origem_e_caracteres_especiais_csv(self) -> None:
        df = pd.DataFrame(
            [
                {
                    "Empresa": "COMPANHIA ALPHA",
                    "GRUPO_DFP": "DF Consolidado - Balanço Patrimonial Ativo",
                    "DS_CONTA": 'Texto com "aspas"; ponto e virgula\ne quebra de linha',
                    "VL_CONTA": 42.0,
                }
            ]
        )

        with tempfile.TemporaryDirectory() as tmp:
            dir_saida = Path(tmp) / "empresas"
            arquivos = carregar_por_empresa(df, diretorio_saida=dir_saida)
            self.assertEqual(len(arquivos), 1)
            esperado = (
                dir_saida
                / "COMPANHIA_ALPHA"
                / "sem_ano"
                / "DF_Consolidado_Balanco_Patrimonial_Ativo.csv"
            )
            self.assertEqual(arquivos[0], esperado)

            lido = pd.read_csv(esperado, sep=";", encoding="utf-8-sig")
            self.assertEqual(
                lido.loc[0, "DS_CONTA"],
                'Texto com "aspas"; ponto e virgula\ne quebra de linha',
            )

    def test_dataframe_vazio(self) -> None:
        logs: list[tuple[str, str]] = []
        reporter = ExtractionReporter(on_log=lambda nivel, msg: logs.append((nivel, msg)))
        with tempfile.TemporaryDirectory() as tmp:
            arquivos = carregar_por_empresa(
                pd.DataFrame(), diretorio_saida=Path(tmp) / "empresas", reporter=reporter
            )
            self.assertEqual(arquivos, [])
            self.assertTrue(any(nivel == "AVISO" for nivel, _ in logs))

    def test_transformar_e_carregar_end_to_end(self) -> None:
        csv_bpa = (
            "CNPJ_CIA;DT_REFER;DENOM_CIA;GRUPO_DFP;CD_CONTA;DS_CONTA;VL_CONTA\n"
            "00.000.000/0001-91;2024-12-31;BCO BRASIL S.A.;DF Consolidado - BPA;1;Ativo Total;1099.0\n"
            "00.000.000/0001-91;2024-12-31;BCO BRASIL S.A.;DF Consolidado - BPA;1.01;Ativo Circulante;100.0\n"
            "00.000.000/0001-91;2024-12-31;BCO BRASIL S.A.;DF Consolidado - BPA;1.01.01;Caixa;40.0\n"
            "00.000.000/0001-91;2024-12-31;BCO BRASIL S.A.;DF Consolidado - BPA;1.02;Ativo Nao Circulante;999.0\n"
            "33.000.167/0001-01;2024-12-31;LWSA S/A;DF Consolidado - BPA;1.01;Ativo Circulante;50.0\n"
        )
        csv_dre = (
            "CNPJ_CIA;DT_REFER;DENOM_CIA;GRUPO_DFP;CD_CONTA;DS_CONTA;VL_CONTA\n"
            "33.000.167/0001-01;2024-12-31;LWSA S/A;DF Consolidado - DRE;3.01;Receita;200.0\n"
            "33.000.167/0001-01;2024-12-31;LWSA S/A;DF Consolidado - DRE;3.02;Custo;-80.0\n"
            "33.000.167/0001-01;2024-12-31;LWSA S/A;DF Consolidado - DRE;3.04.01;Despesas com Vendas;-20.0\n"
            "33.000.167/0001-01;2024-12-31;LWSA S/A;DF Consolidado - DRE;3.10;Op Descontinuadas;0.0\n"
            "33.000.167/0001-01;2024-12-31;LWSA S/A;DF Consolidado - DRE;3.11;Lucro Liquido;100.0\n"
        )
        csv_parecer = "CNPJ_CIA;DENOM_CIA;PARECER\n00.000.000/0001-91;BCO BRASIL S.A.;Sem ressalvas\n"

        with tempfile.TemporaryDirectory() as tmp:
            raw_dir = Path(tmp) / "raw"
            out_dir = Path(tmp) / "processed"
            raw_dir.mkdir(parents=True)

            zip_path = raw_dir / "dfp_cia_aberta_2024.zip"
            with zipfile.ZipFile(zip_path, "w") as zf:
                zf.writestr("dfp_cia_aberta_BPA_con_2024.csv", csv_bpa.encode("latin1"))
                zf.writestr("dfp_cia_aberta_DRE_con_2024.csv", csv_dre.encode("latin1"))
                zf.writestr("dfp_cia_aberta_parecer_2024.csv", csv_parecer.encode("latin1"))

            caminho_consolidado = out_dir / "relatorio_cvm_contas_01.csv"
            df_res = transformar_e_carregar(
                diretorio_raw=raw_dir,
                caminho_saida=caminho_consolidado,
                reporter=ExtractionReporter(on_log=lambda *_: None, on_progress=lambda *_: None),
            )

            # Consolidado mantido com 8 registros (1.01.01, 3.04.01 e parecer ignorados)
            self.assertEqual(len(df_res), 8)
            self.assertTrue(caminho_consolidado.is_file())
            df_cons = pd.read_csv(
                caminho_consolidado, sep=";", encoding="utf-8-sig", dtype={"CD_CONTA": str}
            )
            self.assertEqual(len(df_cons), 8)

            # Arquivos separados por empresa/ano/demonstrativo
            dir_empresas = out_dir / "empresas"
            bpa_bb = dir_empresas / "BCO_BRASIL_S_A" / "2024" / "BPA_con.csv"
            bpa_lwsa = dir_empresas / "LWSA_S_A" / "2024" / "BPA_con.csv"
            dre_lwsa = dir_empresas / "LWSA_S_A" / "2024" / "DRE_con.csv"
            self.assertTrue(bpa_bb.is_file())
            self.assertTrue(bpa_lwsa.is_file())
            self.assertTrue(dre_lwsa.is_file())

            df_bpa_bb = pd.read_csv(bpa_bb, sep=";", encoding="utf-8-sig", dtype={"CD_CONTA": str})
            self.assertEqual(df_bpa_bb["CD_CONTA"].tolist(), ["1", "1.01", "1.02"])

            df_dre_lwsa = pd.read_csv(dre_lwsa, sep=";", encoding="utf-8-sig", dtype={"CD_CONTA": str})
            self.assertEqual(df_dre_lwsa["CD_CONTA"].tolist(), ["3.01", "3.02", "3.10", "3.11"])

            # Modo sem separação
            out_dir_sem = Path(tmp) / "processed_sem"
            transformar_e_carregar(
                diretorio_raw=raw_dir,
                caminho_saida=out_dir_sem / "consolidado.csv",
                separar_por_empresa=False,
                reporter=ExtractionReporter(on_log=lambda *_: None, on_progress=lambda *_: None),
            )
            self.assertTrue((out_dir_sem / "consolidado.csv").is_file())
            self.assertFalse((out_dir_sem / "empresas").exists())

    def test_download_view_reporter_thread_safe(self) -> None:
        async def _executar() -> None:
            app = EtlApp()
            async with app.run_test() as pilot:
                view = app.query_one(DownloadView)

                def _trabalho_em_thread() -> None:
                    view._notificar_log("INFO", "Mensagem de thread secundária")
                    view._notificar_progresso(1, 2, "PETROLEO_BRASILEIRO_S_A_PETROBRAS")

                await asyncio.to_thread(_trabalho_em_thread)
                await pilot.pause()

                arquivo_texto = str(view.query_one("#valor-arquivo").render())
                self.assertEqual(arquivo_texto, "PETROLEO_BRASILEIRO_S_A_PETROBRAS")

        asyncio.run(_executar())


if __name__ == "__main__":
    unittest.main()
