"""Testes unitários para normalização, validação e mesclagem em src/parser.py."""

import unittest

from src.parser import _eh_jurisprudencia, parse_res_llm
from src.schema import FIELDS


class TestParser(unittest.TestCase):
    def test_limpa_oab_fake_e_cargos_genericos(self):
        bruto = {
            "nome": "Ministério Público Federal",
            "advogados": [
                "Leonardo Trevizani Caberlon (OAB/RO 000.000)",
                "Procurador da República (OAB/DF 000.000)",
                "Nome não explícito (OAB/DF não identificada)",
                "Maria Silva (OAB/SP 123.456)",
                "Ministério Público Federal",
            ],
            "polo_ativo": ["Ministério Público Federal"],
        }
        dados = parse_res_llm(bruto, FIELDS)
        self.assertEqual(
            dados["advogados"],
            ["Leonardo Trevizani Caberlon", "Maria Silva (OAB/SP 123.456)"],
        )

    def test_jurisprudencia_nao_da_falso_positivo_em_responsabilidade(self):
        cnj = "1001556-63.2026.4.01.4100"
        texto = (
            f"Processo nº {cnj}. Ação Civil Pública sobre responsabilidade civil "
            "e respeito aos direitos do consumidor."
        )
        self.assertFalse(_eh_jurisprudencia(cnj, texto=texto))

    def test_jurisprudencia_descarta_cnj_exclusivo_de_ementa(self):
        cnj = "0001735-05.2010.8.26.0136"
        texto = (
            "EMENTA: TJ-SP - APL: 0001735-05.2010.8.26.0136, Relator: Des. Fulano, "
            "julgado em 10/10/2015, DJe 15/10/2015."
        )
        self.assertTrue(_eh_jurisprudencia(cnj, texto=texto))

    def test_jurisprudencia_mantem_cnj_que_aparece_tambem_no_cabecalho(self):
        cnj = "1001556-63.2026.4.01.4100"
        texto = (
            f"PODER JUDICIÁRIO - Processo nº {cnj} - 1ª Vara Federal.\n"
            + ("Texto da petição. " * 60)
            + f"Relator citou o processo {cnj} na ementa."
        )
        self.assertFalse(_eh_jurisprudencia(cnj, texto=texto))

    def test_filtrar_polos_remove_rotulos_e_variacoes_curtas(self):
        bruto = {
            "polo_ativo": [
                "HSBC Bank Brasil S/A Banco Múltiplo",
                "Instituição Financeira Recorrente (Banco Comercial)",
            ],
            "polo_passivo": [
                "Concessionária de Rodovia Nova 364 S.A.",
                "Concessionária Nova 364",
                "Concessionária do sistema de pedágio em Rondônia",
                "Recorrida (Intermediária do Investimento)",
                "União Federal",
            ],
        }
        dados = parse_res_llm(bruto, FIELDS)
        self.assertEqual(dados["polo_ativo"], ["HSBC Bank Brasil S/A Banco Múltiplo"])
        self.assertEqual(
            dados["polo_passivo"],
            ["Concessionária de Rodovia Nova 364 S.A.", "União Federal"],
        )

    def test_mesclar_parciais_reconcilia_liminar_fase_e_pedidos(self):
        bloco1 = {
            "nome": "Ministério Público Federal",
            "numero_cnj": "10015566320264014100",
            "valor_causa": "R$ 1.000.000,00",
            "possui_liminar": True,
            "status_liminar": "pendente",
            "fase_atual": "Inicial",
            "pedidos": ["Suspensão da cobrança de pedágio"],
            "resumo_fatos": "O MPF ajuizou ação civil pública contra a cobrança.",
            "ultimo_andamento": "Petição inicial protocolada em 20 de janeiro de 2026",
        }
        bloco2 = {
            "status_liminar": "concedida",
            "fase_atual": "Recurso",
            "pedidos": [
                "Suspensão da cobrança de pedágio",
                "Devolução em dobro dos valores pagos",
            ],
            "resumo_fatos": "O juízo deferiu a liminar em 29 de janeiro de 2026.",
            "ultimo_andamento": "Tutela de urgência deferida em 29 de janeiro de 2026",
            "providencia_necessaria": "Citação dos réus em 15 dias",
        }
        dados = parse_res_llm([bloco1, bloco2], FIELDS)
        self.assertEqual(dados["numero_cnj"], "1001556-63.2026.4.01.4100")
        self.assertEqual(dados["valor_causa"], 1000000)
        self.assertTrue(dados["possui_liminar"])
        self.assertEqual(dados["status_liminar"], "deferida")
        self.assertEqual(dados["fase_atual"], "Recurso")
        self.assertEqual(
            dados["pedidos"],
            [
                "Suspensão da cobrança de pedágio",
                "Devolução em dobro dos valores pagos",
            ],
        )
        self.assertIn("O MPF ajuizou", dados["resumo_fatos"])
        self.assertIn("O juízo deferiu", dados["resumo_fatos"])
        self.assertEqual(
            dados["ultimo_andamento"],
            "Tutela de urgência deferida em 29 de janeiro de 2026",
        )


if __name__ == "__main__":
    unittest.main()
