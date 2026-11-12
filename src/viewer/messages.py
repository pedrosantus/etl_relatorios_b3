class Status:
    OCIOSO = "ocioso"
    CONECTANDO = "conectando"
    BAIXANDO = "baixando"
    CONCLUIDO = "concluido"
    ERRO = "erro"


ROTULO_STATUS = {
    Status.OCIOSO: "ocioso",
    Status.CONECTANDO: "conectando",
    Status.BAIXANDO: "baixando",
    Status.CONCLUIDO: "concluído",
    Status.ERRO: "erro",
}

COR_STATUS = {
    Status.OCIOSO: "bold",
    Status.CONECTANDO: "bold yellow",
    Status.BAIXANDO: "bold cyan",
    Status.CONCLUIDO: "bold green",
    Status.ERRO: "bold red",
}

EM_EXECUCAO = (Status.CONECTANDO, Status.BAIXANDO)
