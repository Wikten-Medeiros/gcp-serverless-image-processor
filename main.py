import os
import json
import functions_framework

from google.cloud import storage
from google.api_core.exceptions import NotFound, PreconditionFailed

from processamento import otimizar, ImagemInvalida, MAX_BYTES


# Registra informações no Cloud Logging
def registrar(status, nome, **detalhes):

    print(
        json.dumps({
            "status": status,
            "arquivo": nome,
            **detalhes
        }),
        flush=True
    )


# Função acionada pelo Eventarc
@functions_framework.cloud_event
def processar_imagem(evento):

    # 1. Recebe os dados do evento
    dados = evento.data

    nome = dados["name"]
    geracao = int(dados["generation"])

    # 2. Obtém as configurações do ambiente
    origem = os.environ["BUCKET_ENTRADA"]
    destino = os.environ["BUCKET_SAIDA"]

    # 3. Valida o bucket de origem
    if dados["bucket"] != origem or origem == destino:

        registrar(
            "ignorado",
            nome,
            motivo="Bucket inválido"
        )

        return

    # 4. Valida a extensão do arquivo
    extensoes = (".jpg", ".jpeg", ".png", ".webp")

    if not nome.lower().endswith(extensoes):

        registrar(
            "ignorado",
            nome,
            motivo="Formato não permitido"
        )

        return

    # 5. Valida o tamanho do arquivo
    tamanho = int(dados["size"])

    if tamanho <= 0 or tamanho > MAX_BYTES:

        registrar(
            "ignorado",
            nome,
            motivo="Tamanho de arquivo inválido"
        )

        return

    # 6. Cria o nome da imagem otimizada
    nome_saida = f"{nome}-{geracao}.webp"

    if len(nome_saida.encode("utf-8")) > 1024:
        registrar(
            "ignorado",
            nome,
            motivo="Nome de saída muito longo"
        )
        return

    # 7. Conecta ao Google Cloud Storage
    cliente = storage.Client()

    bucket_entrada = cliente.bucket(origem)
    bucket_saida = cliente.bucket(destino)

    # 8. Localiza a versão original da imagem
    arquivo = bucket_entrada.blob(
        nome,
        generation=geracao
    )

    # 9. Realiza o download da imagem
    try:

        conteudo = arquivo.download_as_bytes(
            raw_download=True,
            timeout=30
        )

    except NotFound:

        registrar(
            "ignorado",
            nome,
            motivo="Arquivo original não encontrado"
        )

        return

    # 10. Processa a imagem
    try:

        resultado, dimensoes = otimizar(conteudo)

    except ImagemInvalida as erro:

        registrar(
            "ignorado",
            nome,
            motivo=str(erro)
        )

        return

    # 11. Prepara o arquivo de saída
    arquivo_saida = bucket_saida.blob(nome_saida)

    # 12. Salva a imagem processada
    try:

        arquivo_saida.upload_from_string(
            resultado,
            content_type="image/webp",
            if_generation_match=0,
            timeout=30
        )

    except PreconditionFailed:

        registrar(
            "duplicado",
            nome,
            saida=nome_saida
        )

        return

    # 13. Calcula a redução percentual
    reducao = round(
        (1 - len(resultado) / len(conteudo)) * 100,
        2
    )

    # 14. Registra o resultado do processamento
    registrar(
        "processado",
        nome,
        saida=nome_saida,
        largura=dimensoes[0],
        altura=dimensoes[1],
        bytes_entrada=len(conteudo),
        bytes_saida=len(resultado),
        reducao_percentual=reducao
    )