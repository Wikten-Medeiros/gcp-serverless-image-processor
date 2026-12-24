from io import BytesIO
from PIL import Image, ImageOps


# Configurações do processamento
LADO_MAXIMO = 1200
QUALIDADE = 82
MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 20_000_000


# Exceção personalizada
class ImagemInvalida(ValueError):
    pass


def otimizar(conteudo: bytes) -> tuple[bytes, tuple[int, int]]:

    # Valida o tamanho do arquivo
    if len(conteudo) > MAX_BYTES:
        raise ImagemInvalida("Arquivo acima de 10 MiB")

    try:
        # Abre a imagem diretamente na memória
        with Image.open(
            BytesIO(conteudo),
            formats=["JPEG", "PNG", "WEBP"]
        ) as original:

            # Valida a resolução
            if original.width * original.height > MAX_PIXELS:
                raise ImagemInvalida(
                    "Imagem acima de 20 megapixels"
                )

            # Impede o processamento de imagens animadas
            if getattr(original, "is_animated", False):
                raise ImagemInvalida(
                    "Imagens animadas não são permitidas"
                )

            # Corrige a orientação da fotografia
            foto = ImageOps.exif_transpose(original)

            # Verifica se existe transparência
            transparente = (
                "A" in foto.getbands()
                or "transparency" in foto.info
            )

            # Define o modo de cores
            foto = foto.convert(
                "RGBA" if transparente else "RGB"
            )

            # Redimensiona mantendo a proporção
            foto.thumbnail(
                (LADO_MAXIMO, LADO_MAXIMO),
                Image.Resampling.LANCZOS
            )

    except (
        OSError,
        SyntaxError,
        Image.DecompressionBombError
    ) as erro:

        raise ImagemInvalida(
            "Imagem inválida ou corrompida"
        ) from erro

    # Cria um espaço na memória para a imagem final
    saida = BytesIO()

    # Converte e comprime a imagem
    foto.save(
        saida,
        format="WEBP",
        quality=QUALIDADE,
        method=4
    )

    # Retorna a imagem e suas dimensões
    return saida.getvalue(), foto.size