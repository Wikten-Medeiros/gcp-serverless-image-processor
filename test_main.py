"""Testes do fluxo de eventos. Execute com python -m unittest -v test_main."""
import os
import unittest
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock, patch

from google.api_core.exceptions import NotFound, PreconditionFailed, ServiceUnavailable
from PIL import Image

from main import processar_imagem


class TestEventos(unittest.TestCase):
    def setUp(self):
        # Cada teste recebe um ambiente isolado. Os nomes são fictícios.
        self.enterContext(patch.dict(os.environ, {
            "BUCKET_ENTRADA": "entrada-teste",
            "BUCKET_SAIDA": "saida-teste",
        }))

        # Substituímos o acesso à nuvem, mantendo a transformação real da Pillow.
        self.cliente = self.enterContext(patch("main.storage.Client"))
        self.log = self.enterContext(patch("main.registrar"))
        self.entrada = Mock()
        self.saida = Mock()
        buckets = {"entrada-teste": self.entrada, "saida-teste": self.saida}
        self.cliente.return_value.bucket.side_effect = buckets.__getitem__

        # Simula a imagem que o Storage devolveria ao receber o download.
        memoria = BytesIO()
        Image.new("RGB", (2400, 1600), "blue").save(memoria, format="JPEG")
        self.jpeg = memoria.getvalue()
        self.download = self.entrada.blob.return_value.download_as_bytes
        self.download.return_value = self.jpeg
        self.upload = self.saida.blob.return_value.upload_from_string

        # O código lê os metadados do evento por meio de evento.data.
        self.evento = SimpleNamespace(data={
            "bucket": "entrada-teste",
            "name": "produtos/tenis.jpg",
            "size": str(len(self.jpeg)),
            "generation": "123",
        })

    def test_upload_webp(self):
        processar_imagem(self.evento)

        # Confere a versão lida, o nome de destino e a proteção contra sobrescrita.
        self.entrada.blob.assert_called_once_with("produtos/tenis.jpg", generation=123)
        self.download.assert_called_once()
        self.saida.blob.assert_called_once_with("produtos/tenis.jpg-123.webp")
        self.upload.assert_called_once()
        chamada = self.upload.call_args
        self.assertEqual(chamada.kwargs["content_type"], "image/webp")
        self.assertEqual(chamada.kwargs["if_generation_match"], 0)

        # Abre os bytes enviados e verifica se a imagem realmente pode ser lida.
        with Image.open(BytesIO(chamada.args[0])) as foto:
            foto.load()
            self.assertEqual(foto.format, "WEBP")
            self.assertEqual(foto.size, (1200, 800))
        self.assertEqual(self.log.call_args.args[0], "processado")

    def test_bucket_errado(self):
        self.evento.data["bucket"] = "saida-teste"
        processar_imagem(self.evento)
        self.cliente.assert_not_called()
        self.assertEqual(self.log.call_args.args[0], "ignorado")

    def test_extensao_recusada(self):
        self.evento.data["name"] = "manual.pdf"
        processar_imagem(self.evento)
        self.cliente.assert_not_called()
        self.assertEqual(self.log.call_args.args[0], "ignorado")

    def test_acima_de_10_mib(self):
        self.evento.data["size"] = str(10 * 1024 * 1024 + 1)
        processar_imagem(self.evento)
        self.cliente.assert_not_called()
        self.assertEqual(self.log.call_args.args[0], "ignorado")

    def test_jpeg_corrompido(self):
        self.download.return_value = b"arquivo invalido"
        processar_imagem(self.evento)
        self.upload.assert_not_called()
        self.assertEqual(self.log.call_args.args[0], "ignorado")

    def test_original_removido(self):
        self.download.side_effect = NotFound("Versão removida")
        processar_imagem(self.evento)
        self.upload.assert_not_called()
        self.assertEqual(self.log.call_args.args[0], "ignorado")

    def test_resultado_ja_existe(self):
        # Simula a resposta HTTP 412 do Storage se o arquivo já existir.
        self.upload.side_effect = PreconditionFailed("Já existe")
        processar_imagem(self.evento)
        self.upload.assert_called_once()
        self.assertEqual(self.upload.call_args.kwargs["if_generation_match"], 0)
        self.assertEqual(self.log.call_args.args[0], "duplicado")

    def test_falha_temporaria(self):
        # Uma indisponibilidade deve chegar ao chamador para permitir nova tentativa.
        self.download.side_effect = ServiceUnavailable("Falha temporária")
        with self.assertRaises(ServiceUnavailable):
            processar_imagem(self.evento)
        self.upload.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
