import unittest
from io import BytesIO
from PIL import Image

from processamento import otimizar, ImagemInvalida


class TestProcessamento(unittest.TestCase):

    def criar_imagem(self, largura, altura):
        imagem = Image.new(
            "RGB",
            (largura, altura),
            color="blue"
        )

        buffer = BytesIO()
        imagem.save(buffer, format="JPEG")

        return buffer.getvalue()

    # Teste 1 - Redimensionamento
    def test_redimensionamento(self):
        original = self.criar_imagem(2400, 1600)

        resultado, dimensoes = otimizar(original)

        self.assertEqual(dimensoes, (1200, 800))

        print("\nDimensões originais: 2400 x 1600")
        print("Dimensões finais:", dimensoes)

    # Teste 2 - Conversão para WebP
    def test_formato_webp(self):
        original = self.criar_imagem(2000, 1000)

        resultado, dimensoes = otimizar(original)

        with Image.open(BytesIO(resultado)) as imagem:
            self.assertEqual(imagem.format, "WEBP")

    # Teste 3 - Preservar imagem pequena
    def test_imagem_pequena(self):
        original = self.criar_imagem(600, 400)

        resultado, dimensoes = otimizar(original)

        self.assertEqual(dimensoes, (600, 400))

    # Teste 4 - Arquivo inválido
    def test_arquivo_invalido(self):
        arquivo = b"Isso nao e uma imagem"

        with self.assertRaises(ImagemInvalida):
            otimizar(arquivo)

    # Teste 5 - Imagem vertical
    def test_imagem_vertical(self):
        original = self.criar_imagem(1600, 2400)

        resultado, dimensoes = otimizar(original)

        self.assertEqual(dimensoes, (800, 1200))


if __name__ == "__main__":
    unittest.main()