from rich.text import Text
from textual import events, on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal
from textual.widgets import Input, Static

from viewer.widgets.download_view import DownloadView

VERSAO = "0.1.0"


def tecla_rotulo(tecla: str, rotulo: str) -> Text:
    texto = Text()
    texto.append(tecla, style="reverse bold")
    texto.append(" " + rotulo)
    return texto


class EtlApp(App):
    CSS_PATH = "styles.tcss"
    AUTO_FOCUS = None

    BINDINGS = [
        Binding("h", "alternar_headless", "Headless"),
        Binding("space", "alternar_extracao", "Iniciar/Parar"),
        Binding("q", "quit", "Sair"),
        Binding("escape", "sair_ou_desfocar", "Sair", show=False),
        Binding("f2", "alternar_headless", "Headless", show=False),
        Binding("f5", "alternar_extracao", "Iniciar/Parar", show=False),
        Binding("f10", "quit", "Sair", show=False),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.theme = "ansi-dark"

    def compose(self) -> ComposeResult:
        yield Horizontal(
            Static(f" etl-relatorios-b3 {VERSAO}", id="topo-titulo", markup=False),
            Static("CVM / DFP ", id="topo-direita", markup=False),
            id="topo",
        )
        yield DownloadView()
        yield Horizontal(
            Static(tecla_rotulo("H", "Headless"), id="btn-rodape-headless", classes="item-rodape"),
            Static(tecla_rotulo("Espaço", "Iniciar/Parar"), id="btn-rodape-iniciar", classes="item-rodape"),
            Static(tecla_rotulo("Q", "Sair"), id="btn-rodape-sair", classes="item-rodape"),
            id="rodape",
        )

    def action_alternar_headless(self) -> None:
        self.query_one(DownloadView).alternar_headless()

    def action_alternar_extracao(self) -> None:
        self.query_one(DownloadView).alternar_extracao()

    def action_sair_ou_desfocar(self) -> None:
        if self.focused is not None:
            self.set_focus(None)
        else:
            self.exit()

    @on(Input.Submitted, "#input-destino")
    def ao_confirmar_destino(self) -> None:
        self.set_focus(None)

    @on(events.Click, "#btn-rodape-headless")
    def ao_clicar_rodape_headless(self) -> None:
        self.action_alternar_headless()

    @on(events.Click, "#btn-rodape-iniciar")
    def ao_clicar_rodape_iniciar(self) -> None:
        self.action_alternar_extracao()

    @on(events.Click, "#btn-rodape-sair")
    def ao_clicar_rodape_sair(self) -> None:
        self.exit()


def main() -> None:
    EtlApp().run()
