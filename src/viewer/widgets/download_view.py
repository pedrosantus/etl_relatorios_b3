from datetime import datetime
from pathlib import Path
import threading

from rich.text import Text
from textual import events, on, work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Input, Label, RichLog, Static
from textual.worker import Worker, WorkerState

from extract.pages import DATA_DIR_PADRAO, url_cvm
from extract.reporter import ExtractionReporter
from pipeline.runner import executar_pipeline
from viewer.messages import COR_STATUS, EM_EXECUCAO, ROTULO_STATUS, Status

CORES_NIVEL = {
    "INFO": "cyan",
    "DOWNLOAD": "yellow",
    "SUCESSO": "green",
    "AVISO": "magenta",
    "ERRO": "bold red",
}

LARGURA_BARRA = 40


def linha_campo(nome: str, valor) -> Horizontal:
    return Horizontal(Label(nome, classes="campo"), valor, classes="linha")


class DownloadView(Vertical):
    def __init__(self) -> None:
        super().__init__()
        self.status_atual = Status.OCIOSO
        self.headless = True
        self.worker_extracao: Worker | None = None

    def compose(self) -> ComposeResult:
        yield linha_campo("Fonte", Static(url_cvm, markup=False))
        yield linha_campo(
            "Destino", Input(value=str(DATA_DIR_PADRAO), id="input-destino", compact=True)
        )
        yield linha_campo("Headless", Static("", id="valor-headless", markup=False))
        yield linha_campo("Status", Static("", id="valor-status", markup=False))
        yield linha_campo("Progresso", Static("", id="valor-medidor", markup=False))
        yield linha_campo("Arquivo", Static("-", id="valor-arquivo", markup=False))

        yield Static(" HORA     NÍVEL     MENSAGEM", id="cabecalho-log", markup=False)
        yield RichLog(id="log", wrap=True, markup=False)

    def on_mount(self) -> None:
        self.mostrar_headless()
        self.mostrar_status()
        self.desenhar_medidor(0, 0)

    def alternar_headless(self) -> None:
        if self.status_atual in EM_EXECUCAO:
            return
        self.headless = not self.headless
        self.mostrar_headless()

    @on(events.Click, "#valor-headless")
    def ao_clicar_headless(self) -> None:
        self.alternar_headless()

    def alternar_extracao(self) -> None:
        if self.status_atual in EM_EXECUCAO:
            self.cancelar_extracao()
        else:
            self.iniciar_extracao()

    def iniciar_extracao(self) -> None:
        if self.status_atual in EM_EXECUCAO:
            return

        texto = self.query_one("#input-destino", Input).value.strip()
        destino = DATA_DIR_PADRAO
        if texto != "":
            destino = Path(texto).expanduser()

        try:
            destino.mkdir(parents=True, exist_ok=True)
        except OSError as erro:
            self.escrever_log("ERRO", f"Diretório inválido '{destino}': {erro}")
            self.definir_status(Status.ERRO)
            return

        self.desenhar_medidor(0, 0)
        self.query_one("#valor-arquivo", Static).update("-")
        self.definir_status(Status.CONECTANDO)

        reporter = ExtractionReporter(
            on_log=self._notificar_log,
            on_progress=self._notificar_progresso,
        )
        self.worker_extracao = self.executar_extracao(destino, self.headless, reporter)

    def cancelar_extracao(self) -> None:
        if self.worker_extracao is not None and self.worker_extracao.is_running:
            self.worker_extracao.cancel()

    @work(exclusive=True, group="extracao", exit_on_error=False)
    async def executar_extracao(
        self, destino: Path, headless: bool, reporter: ExtractionReporter
    ) -> None:
        await executar_pipeline(headless=headless, diretorio_raw=destino, reporter=reporter)

    @on(Worker.StateChanged)
    def ao_mudar_estado_do_worker(self, event: Worker.StateChanged) -> None:
        if event.worker is not self.worker_extracao:
            return

        if event.state == WorkerState.SUCCESS:
            self.escrever_log("SUCESSO", "Pipeline concluída.")
            self.definir_status(Status.CONCLUIDO)
        elif event.state == WorkerState.ERROR:
            erro = event.worker.error
            self.escrever_log("ERRO", f"{type(erro).__name__}: {erro}")
            self.definir_status(Status.ERRO)
        elif event.state == WorkerState.CANCELLED:
            self.escrever_log("AVISO", "Extração cancelada pelo usuário.")
            self.definir_status(Status.OCIOSO)

    def _notificar_log(self, nivel: str, texto: str) -> None:
        thread_principal = getattr(self.app, "_thread_id", None)
        if thread_principal is not None and threading.get_ident() != thread_principal:
            try:
                self.app.call_from_thread(self.escrever_log, nivel, texto)
            except RuntimeError:
                pass
        else:
            self.escrever_log(nivel, texto)

    def _notificar_progresso(self, atual: int, total: int, arquivo: str) -> None:
        thread_principal = getattr(self.app, "_thread_id", None)
        if thread_principal is not None and threading.get_ident() != thread_principal:
            try:
                self.app.call_from_thread(self.atualizar_progresso, atual, total, arquivo)
            except RuntimeError:
                pass
        else:
            self.atualizar_progresso(atual, total, arquivo)

    def escrever_log(self, nivel: str, texto: str) -> None:
        linha = Text()
        linha.append(datetime.now().strftime("%H:%M:%S") + " ")
        linha.append(nivel.ljust(10), style=CORES_NIVEL.get(nivel, ""))
        linha.append(texto)
        self.query_one("#log", RichLog).write(linha)

    def atualizar_progresso(self, atual: int, total: int, arquivo: str) -> None:
        if self.status_atual == Status.CONECTANDO:
            self.definir_status(Status.BAIXANDO)

        self.desenhar_medidor(atual, total)
        if arquivo != "":
            self.query_one("#valor-arquivo", Static).update(arquivo)

    def definir_status(self, novo: str) -> None:
        self.status_atual = novo
        self.mostrar_status()

        rodando = novo in EM_EXECUCAO
        self.query_one("#input-destino", Input).disabled = rodando

    def mostrar_headless(self) -> None:
        texto = Text()
        if self.headless:
            texto.append("[x] ", style="bold green")
            texto.append("sim")
        else:
            texto.append("[ ] ", style="bold yellow")
            texto.append("não")
        self.query_one("#valor-headless", Static).update(texto)

    def mostrar_status(self) -> None:
        texto = Text(ROTULO_STATUS[self.status_atual], style=COR_STATUS[self.status_atual])
        self.query_one("#valor-status", Static).update(texto)

    def desenhar_medidor(self, atual: int, total: int) -> None:
        cheios = 0
        if total > 0:
            cheios = int(LARGURA_BARRA * atual / total)
        vazios = LARGURA_BARRA - cheios

        medidor = Text()
        medidor.append("[")
        medidor.append("|" * cheios, style="green")
        medidor.append(" " * vazios)
        medidor.append("]")
        medidor.append(f" {atual}/{total}")
        self.query_one("#valor-medidor", Static).update(medidor)
