"""Testes unitários para src/extractor.py, src/service.py, src/storage.py e api/index.py (FastAPI/Vercel)."""

import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from api.index import app as fastapi_app
from src.extractor import EmptyPDFTextError, extract_doc
from src.llm import AVAILABLE_MODELS, GeminiInteractionsLLM, create_llm
from src.schema import ProcessoJudicial
from src.service import MAX_UPLOAD_BYTES, ValidationError, extrair_pdf_bytes
from src.storage import build_markdown_filename, show_process_result


class TestExtractorAndService(unittest.TestCase):
    def test_extract_doc_rejeita_pdf_sem_texto(self):
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(b"%PDF-1.4\n")
            tmp_path = tmp.name

        try:
            with patch("src.extractor.parse_doc", return_value="   \n  "):
                with self.assertRaises(EmptyPDFTextError):
                    extract_doc("{}", None, None, tmp_path)
        finally:
            os.remove(tmp_path)

    def test_show_process_result_inclui_campos_principais(self):
        dados = {
            "nome": "Autor Teste",
            "documento": "123.456.789-00",
            "numero_cnj": "1001556-63.2026.4.01.4100",
            "orgao_julgador": "1ª Vara Cível",
            "classe_processual": "Ação Civil Pública",
            "valor_causa": 250000.5,
            "polo_ativo": ["Autor Teste"],
            "polo_passivo": ["Réu Teste S.A."],
            "advogados": ["Dra. Ana (OAB/SP 111.222)"],
            "resumo_fatos": "Resumo completo dos fatos.",
            "pedidos": ["Pedido 1", "Pedido 2"],
            "possui_liminar": True,
            "status_liminar": "deferida",
            "fase_atual": "Inicial",
            "ultimo_andamento": "Liminar deferida.",
            "providencia_necessaria": "Aguardar citação.",
        }
        md = show_process_result(dados, display_output=False)
        self.assertIn("R$ 250.000,50", md)
        self.assertIn("1ª Vara Cível", md)
        self.assertIn("Réu Teste S.A.", md)
        self.assertIn("Dra. Ana (OAB/SP 111.222)", md)
        self.assertIn("Resumo completo dos fatos.", md)
        self.assertIn("Sim (deferida)", md)

    def test_build_markdown_filename(self):
        self.assertEqual(
            build_markdown_filename({"numero_cnj": "1001556-63.2026.4.01.4100"}),
            "1001556-63.2026.4.01.4100.md",
        )
        self.assertEqual(
            build_markdown_filename({"numero_cnj": None}, fallback="peticao_inicial.pdf"),
            "sem_cnj_peticao_inicial.md",
        )

    def test_service_rejeita_pdf_invalido(self):
        with self.assertRaises(ValidationError) as ctx:
            extrair_pdf_bytes(
                pdf_bytes=b"nao e um pdf",
                filename="falso.pdf",
                provider="gemini",
                api_key="chave-teste",
            )
        self.assertIn("PDF válido", str(ctx.exception))

    def test_service_exige_api_key_do_usuario(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "chave-do-servidor"}):
            with self.assertRaises(ValidationError) as ctx:
                extrair_pdf_bytes(
                    pdf_bytes=b"%PDF-1.4\nconteudo",
                    filename="ok.pdf",
                    provider="gemini",
                    model="gemini-4-hydrogen",
                    api_key="",
                )
        self.assertIn("API Key", str(ctx.exception))

    def test_create_llm_nao_usa_env_quando_desabilitado(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "chave-do-servidor"}):
            with self.assertRaises(EnvironmentError):
                create_llm(provider="gemini", api_key="", allow_env_fallback=False)

    def test_service_rejeita_provedor_e_modelo_invalidos(self):
        with self.assertRaises(ValidationError):
            extrair_pdf_bytes(
                pdf_bytes=b"%PDF-1.4\nconteudo",
                filename="ok.pdf",
                provider="desconhecido",
                api_key="chave-teste",
            )

        with self.assertRaises(ValidationError):
            extrair_pdf_bytes(
                pdf_bytes=b"%PDF-1.4\nconteudo",
                filename="ok.pdf",
                provider="gemini",
                model="modelo-inexistente",
                api_key="chave-teste",
            )

    def test_service_repassa_provider_model_api_key_sem_fallback_env(self):
        captured = {}

        def fake_create_llm(**kwargs):
            captured.update(kwargs)
            return object()

        fake_raw = {
            "nome": "Autor Teste",
            "numero_cnj": "1001556-63.2026.4.01.4100",
            "classe_processual": "Ação Civil Pública",
        }

        with (
            patch("src.service.create_llm", side_effect=fake_create_llm),
            patch(
                "src.service.extract_doc",
                return_value=(fake_raw, "Processo 1001556-63.2026.4.01.4100"),
            ),
        ):
            res = extrair_pdf_bytes(
                pdf_bytes=b"%PDF-1.4\nconteudo",
                filename="peticao.pdf",
                provider="groq",
                model="llama-3.3-70b-versatile",
                api_key="gsk_minha_chave_teste",
            )

        self.assertEqual(captured["provider"], "groq")
        self.assertEqual(captured["model"], "llama-3.3-70b-versatile")
        self.assertEqual(captured["api_key"], "gsk_minha_chave_teste")
        self.assertFalse(captured["allow_env_fallback"])
        self.assertEqual(res["filename"], "1001556-63.2026.4.01.4100.md")
        self.assertIn("Autor Teste", res["markdown"])

    def test_gemini_llm_structured_output_mock(self):
        fake_json = (
            '{"nome": "Autor Mock", "numero_cnj": "1001556-63.2026.4.01.4100", '
            '"possui_liminar": true, "status_liminar": "deferida"}'
        )
        fake_client = SimpleNamespace(
            interactions=SimpleNamespace(
                create=lambda **kwargs: SimpleNamespace(output_text=fake_json)
            )
        )
        with patch("src.llm.genai.Client", return_value=fake_client):
            llm = GeminiInteractionsLLM(api_key="fake-key").with_structured_output(ProcessoJudicial)
            res = llm.invoke("Teste")
            self.assertIsInstance(res, ProcessoJudicial)
            self.assertEqual(res.nome, "Autor Mock")
            self.assertEqual(res.numero_cnj, "1001556-63.2026.4.01.4100")
            self.assertTrue(res.possui_liminar)

    def test_api_health_config_e_frontend_estatico(self):
        client = TestClient(fastapi_app)

        health_res = client.get("/api/health")
        self.assertEqual(health_res.status_code, 200)
        self.assertEqual(health_res.json(), {"status": "ok"})

        config_res = client.get("/api/config")
        self.assertEqual(config_res.status_code, 200)
        config_data = config_res.json()
        self.assertEqual(config_data["max_upload_bytes"], MAX_UPLOAD_BYTES)
        provider_ids = [p["id"] for p in config_data["providers"]]
        self.assertEqual(provider_ids, list(AVAILABLE_MODELS.keys()))

        index_res = client.get("/")
        self.assertEqual(index_res.status_code, 200)
        self.assertIn("Análise Processual", index_res.text)

    def test_api_extract_valida_e_retorna_resultado_mockado(self):
        client = TestClient(fastapi_app)

        # Arquivo inválido retorna HTTP 400
        bad_res = client.post(
            "/api/extract",
            files={"file": ("falso.pdf", b"nao e pdf", "application/pdf")},
            data={"provider": "gemini", "model": "gemini-4-hydrogen", "api_key": "chave-teste"},
        )
        self.assertEqual(bad_res.status_code, 400)
        self.assertIn("PDF válido", bad_res.json()["detail"])

        # Extração mockada retorna HTTP 200 com Markdown e JSON
        fake_raw = {
            "nome": "Autor API Teste",
            "numero_cnj": "1001556-63.2026.4.01.4100",
            "classe_processual": "Ação Civil Pública",
        }
        with (
            patch("src.service.create_llm", return_value=object()),
            patch(
                "src.service.extract_doc",
                return_value=(fake_raw, "Processo 1001556-63.2026.4.01.4100"),
            ),
        ):
            ok_res = client.post(
                "/api/extract",
                files={"file": ("peticao.pdf", b"%PDF-1.4\nconteudo", "application/pdf")},
                data={"provider": "gemini", "model": "gemini-4-hydrogen", "api_key": "chave-teste"},
            )

        self.assertEqual(ok_res.status_code, 200)
        body = ok_res.json()
        self.assertEqual(body["filename"], "1001556-63.2026.4.01.4100.md")
        self.assertEqual(body["provider"], "gemini")
        self.assertEqual(body["model"], "gemini-4-hydrogen")
        self.assertIn("Autor API Teste", body["markdown"])


if __name__ == "__main__":
    unittest.main()
