"""Validation ciblée de la justification et des conversations, sans services."""
import importlib.util
import types
import unittest
from unittest.mock import patch

from llama_index.core.schema import TextNode
from test_multimodal_integration import module_overrides


class ValidationL14Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        common = types.ModuleType("common")
        common.text_embed = common.text_store = common.clip_store = None
        common.get_clip_text = lambda: None
        with module_overrides({"common": common}):
            spec = importlib.util.spec_from_file_location("validation_l14_agent", "agent.py")
            cls.agent = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(cls.agent)

    def pairs(self, *texts):
        return [(TextNode(text=text, metadata={"source": "guide.pdf", "page": i}), .9)
                for i, text in enumerate(texts, 1)]

    @staticmethod
    def equipment_pair(text, *, source="manuel_compresseur_c310.pdf", page=1, family="compresseur"):
        node = TextNode(text=text, metadata={"source": source, "page": page,
                                             "version": "1.0", "access": "public",
                                             "family": family})
        return node, .7409797

    def test_short_numeric_answer_is_contextualized_from_matching_evidence(self):
        pair = self.equipment_pair("Pression de service : 8 bar.")
        question = "Quelle est la pression de fonctionnement du compresseur C-310 ?"
        with patch.object(self.agent, "retrieve", return_value=("routeur → search_text", [pair])), \
             patch.object(self.agent, "llm") as model:
            model.invoke.return_value = types.SimpleNamespace(content="8 bar. [S1]")
            result = self.agent.ask_structured(question, role="technicien")
        self.assertEqual(result.answer, "La pression de service du compresseur C-310 est de 8 bar.")
        self.assertEqual([(c.document, c.page) for c in result.citations],
                         [("manuel_compresseur_c310.pdf", 1)])

    def test_numeric_fallback_rejects_wrong_value_and_unit(self):
        pair = self.equipment_pair("Pression de service : 8 bar.")
        question = "Quelle est la pression de fonctionnement du compresseur C-310 ?"
        self.assertIsNone(self.agent._extract_numeric_answer(question, [pair], "9 bar. [S1]"))
        self.assertIsNone(self.agent._extract_numeric_answer(question, [pair], "8 psi. [S1]"))

    def test_numeric_fallback_rejects_another_equipment(self):
        pair = self.equipment_pair(
            "Compresseur C-311. Pression de service : 8 bar.",
            source="manuel_compresseur_c311.pdf")
        question = "Quelle est la pression de fonctionnement du compresseur C-310 ?"
        self.assertIsNone(self.agent._extract_numeric_answer(question, [pair], "8 bar. [S1]"))

    def test_numeric_fallback_rejects_another_pressure_characteristic(self):
        pair = self.equipment_pair("Pression maximale : 8 bar.")
        question = "Quelle est la pression de fonctionnement du compresseur C-310 ?"
        self.assertIsNone(self.agent._extract_numeric_answer(question, [pair], "8 bar. [S1]"))

    def test_numeric_fallback_without_documentary_evidence_abstains(self):
        question = "Quelle est la pression de fonctionnement du compresseur C-310 ?"
        self.assertIsNone(self.agent._extract_numeric_answer(question, [], "8 bar. [S1]"))

    def test_numeric_fallback_cites_only_the_supporting_passage(self):
        wrong_feature = self.equipment_pair("Pression maximale : 8 bar.", page=2)
        support = self.equipment_pair("Pression de service : 8 bar.", page=1)
        question = "Quelle est la pression de fonctionnement du compresseur C-310 ?"
        with patch.object(self.agent, "retrieve", return_value=("routeur → search_text",
                                                                 [wrong_feature, support])), \
             patch.object(self.agent, "llm") as model:
            model.invoke.return_value = types.SimpleNamespace(content="8 bar. [S2]")
            result = self.agent.ask_structured(question, role="technicien")
        self.assertEqual([(c.document, c.page) for c in result.citations],
                         [("manuel_compresseur_c310.pdf", 1)])

    def test_shared_words_do_not_support_different_action(self):
        pairs = self.pairs("Le filtre doit être remplacé chaque mois.")
        self.assertFalse(self.agent._answer_evidence(
            pairs, "Le filtre doit être nettoyé chaque mois. [S1]")[1])

    def test_each_claim_needs_support(self):
        pairs = self.pairs("Le débit nominal est de 40 m3/h. La température maximale est de 90 °C.")
        self.assertFalse(self.agent._answer_evidence(
            pairs, "Le débit nominal est de 40 m3/h. La pression maximale est de 90 bar. [S1]")[1])

    def test_numbers_cannot_be_swapped_between_claims(self):
        pairs = self.pairs("Le débit nominal est de 40 m3/h. La pression nominale est de 6 bar.")
        self.assertFalse(self.agent._answer_evidence(
            pairs, "Le débit nominal est de 6 m3/h. La pression nominale est de 40 bar.")[1])

    def test_negation_is_not_supported(self):
        pairs = self.pairs("Le moteur ne doit pas fonctionner à sec.")
        self.assertFalse(self.agent._answer_evidence(
            pairs, "Le moteur doit fonctionner à sec.")[1])

    def test_reversed_relationship_is_not_supported(self):
        pairs = self.pairs("La pression entrée est de 4 bar et la pression sortie est de 8 bar.")
        self.assertFalse(self.agent._answer_evidence(
            pairs, "La pression entrée est de 8 bar et la pression sortie est de 4 bar.")[1])

    def test_supported_claims_keep_distinct_pages(self):
        pairs = self.pairs("Le débit nominal est de 40 m3/h.",
                           "La pression nominale est de 6 bar.")
        evidence = self.agent._answer_evidence(
            pairs, "Le débit nominal est de 40 m3/h. La pression nominale est de 6 bar.")[1]
        self.assertEqual({n.metadata["page"] for n, _ in evidence}, {1, 2})

    def test_repeated_model_label_does_not_hide_supporting_page(self):
        pairs = self.pairs("Débit nominal : 40 m3/h.", "Arrêt : fermer lentement la vanne.")
        _, evidence = self.agent._answer_evidence(
            pairs, "Débit nominal : 40 m3/h [S1]. Arrêt : fermer lentement la vanne [S1].")
        self.assertEqual({n.metadata["page"] for n, _ in evidence}, {1, 2})

    def test_section_label_can_precede_procedure(self):
        pairs = self.pairs("Débit nominal : 40 m3/h.",
                           "3. Arrêt\nFermer lentement la vanne de refoulement, puis couper le moteur.")
        _, evidence = self.agent._answer_evidence(
            pairs, "Débit nominal : 40 m3/h [S1]. Arrêt : Fermer lentement la vanne de refoulement, puis couper le moteur [S1].")
        self.assertEqual({n.metadata["page"] for n, _ in evidence}, {1, 2})

    def test_conjoined_claims_are_checked_separately(self):
        pairs = self.pairs("Pression de service : 8 bar. Température de refoulement normale : 85 °C.")
        self.assertTrue(self.agent._answer_evidence(
            pairs, "La pression de service est de 8 bar et la température de refoulement normale est de 85 °C.")[1])
        self.assertFalse(self.agent._answer_evidence(
            pairs, "La pression de service est de 8 bar et la température de refoulement normale est de 99 °C.")[1])

    def test_inverted_question_is_not_a_followup(self):
        question = "Quelle énergie électrique le compresseur consomme-t-il en une heure ?"
        self.assertEqual(self.agent._resolve_question(question, []), question)

    def test_extract_label_with_equipment_in_header(self):
        pairs = self.pairs("Compresseur C-310\nPuissance du moteur : 30 kW.")
        result = self.agent._extract_numeric_answer(
            "Quelle puissance est indiquée pour le moteur du compresseur C-310 ?", pairs)
        self.assertEqual(result[0], "Puissance du moteur : 30 kW.")

    def test_extract_explicit_numeric_label_without_rewriting(self):
        pairs = self.pairs("Pression de service : 8 bar. Puissance du moteur : 30 kW.")
        result = self.agent._extract_numeric_answer("Quelle est sa puissance moteur ? (contexte précédent : compresseur)", pairs)
        self.assertEqual(result[0], "Puissance du moteur : 30 kW.")
        self.assertEqual(result[1][0][0].metadata["page"], 1)

    def test_extract_rejects_ambiguous_or_incomplete_labels(self):
        pairs = self.pairs("Puissance du moteur : 30 kW.", "Puissance du moteur : 45 kW.")
        self.assertIsNone(self.agent._extract_numeric_answer("Quelle est la puissance du moteur ?", pairs))
        self.assertIsNone(self.agent._extract_numeric_answer("Quelle est la puissance maximale du moteur ?", pairs))
        self.assertIsNone(self.agent._extract_numeric_answer("Quelle est la puissance et la pression ?", pairs))
        self.assertIsNone(self.agent._extract_numeric_answer(
            "Quelle est sa puissance moteur ? (contexte précédent : moteur M-450)",
            self.pairs("Moteur M-120. Puissance du moteur : 30 kW.")))

    def test_topic_change_does_not_restore_old_equipment(self):
        history = [
            {"role": "user", "content": "Quel est le débit de la pompe P-200 ?"},
            {"role": "assistant", "content": "40 m3/h."},
            {"role": "user", "content": "Quel est le régime du moteur M-450 ?"},
            {"role": "assistant", "content": "1500 tr/min."},
        ]
        resolved = self.agent._resolve_question("Quelle est sa puissance ?", history)
        self.assertNotIn("P-200", resolved)
        self.assertIn("M-450", resolved)

    def test_pronoun_and_explicit_new_topic(self):
        history = [{"role": "user", "content": "Quel est le débit de la pompe ?"},
                   {"role": "assistant", "content": "40 m3/h."}]
        self.assertIn("pompe", self.agent._resolve_question("Quelle est sa pression ?", history))
        question = "Comment régler le moteur électrique ?"
        self.assertEqual(self.agent._resolve_question(question, history), question)

    def test_prompt_uses_only_latest_topic(self):
        history = [
            {"role": "user", "content": "Quel est le débit de la pompe P-200 ?"},
            {"role": "assistant", "content": "40 m3/h."},
            {"role": "user", "content": "Quelle est la pression du moteur M-450 ?"},
            {"role": "assistant", "content": "6 bar."},
        ]
        with patch.object(self.agent, "retrieve", return_value=("test", self.pairs("Puissance du moteur : 30 kW."))), \
             patch.object(self.agent, "llm") as model:
            model.invoke.return_value = types.SimpleNamespace(content="Puissance du moteur : 30 kW.")
            self.agent.ask_structured("Quelle est sa puissance ?", history)
        prompt = model.invoke.call_args.args[0]
        self.assertIn("M-450", prompt)
        self.assertNotIn("P-200", prompt)

    def test_no_history_and_missing_information(self):
        self.assertIsNone(self.agent._resolve_question("Peux-tu détailler ?", []))
        with patch.object(self.agent, "retrieve", return_value=("test", [])), \
             patch.object(self.agent, "llm") as model:
            answer = self.agent.ask_structured("Quelle est la couleur du moteur ?")
        self.assertFalse(answer.citations)
        self.assertEqual(answer.uncertainty, "elevee")
        model.invoke.assert_not_called()

    def test_llm_failure_is_handled(self):
        with patch.object(self.agent, "retrieve", return_value=("test", self.pairs("Débit nominal : 40 m3/h."))), \
             patch.object(self.agent, "llm") as model:
            model.invoke.side_effect = TimeoutError("délai")
            answer = self.agent.ask_structured("Quel est le débit nominal ?")
        self.assertFalse(answer.citations)
        self.assertEqual(answer.uncertainty, "elevee")

    def test_llm_failure_only_returns_explicit_matching_measurement(self):
        question = "Quelle est la pression de fonctionnement du compresseur C-310 ?"
        pair = self.equipment_pair("Pression de service : 8 bar.")
        with patch.object(self.agent, "retrieve", return_value=("test", [pair])), \
             patch.object(self.agent, "llm") as model:
            model.invoke.side_effect = TimeoutError("délai")
            answer = self.agent.ask_structured(question)
        self.assertEqual(answer.answer, "La pression de service du compresseur C-310 est de 8 bar.")
        self.assertEqual([(c.document, c.page) for c in answer.citations],
                         [("manuel_compresseur_c310.pdf", 1)])

    def test_llm_failure_cannot_use_another_equipment(self):
        pair = self.equipment_pair("Pression de service : 8 bar.",
                                   source="manuel_compresseur_c311.pdf")
        with patch.object(self.agent, "retrieve", return_value=("test", [pair])), \
             patch.object(self.agent, "llm") as model:
            model.invoke.side_effect = TimeoutError("délai")
            answer = self.agent.ask_structured(
                "Quelle est la pression de fonctionnement du compresseur C-310 ?")
        self.assertFalse(answer.citations)
        self.assertEqual(answer.uncertainty, "elevee")


if __name__ == "__main__":
    unittest.main()
