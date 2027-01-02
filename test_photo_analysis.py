"""Tests fonctionnels sur images PIL en mémoire et services simulés."""
import importlib.util
from io import BytesIO
import sys
import types
import unittest
from unittest.mock import Mock, patch

from PIL import Image, ImageDraw
from schemas import VisualObservation
from test_multimodal_integration import module_overrides
from test_rerank_integration import node


def _photo_fixture():
    """Image synthétique non uniforme pour les appels VLM simulés."""
    image = Image.new("RGB", (32, 32), "white")
    ImageDraw.Draw(image).rectangle((4, 4, 20, 20), fill="black")
    return image


class PhotoTests(unittest.TestCase):
    def test_numbered_repetitions_do_not_confirm_family(self):
        payload = {"observations": [
            "Le composant numéroté 3 est un moteur de traction.",
            "Le composant numéroté 4 est un moteur de traction.",
            "Le composant numéroté 5 est un moteur de traction."],
            "family": "pompe", "uncertain": False}
        import json
        photo = self.load_photo(Mock(return_value={"message": {"content": json.dumps(payload)}}))
        with _photo_fixture() as image:
            result = photo.observe_photo(image)
        self.assertEqual(len(result.observations), 1)
        self.assertEqual(result.family, "indetermine")
        self.assertTrue(result.uncertain)

    def test_unverified_material_and_mounting_are_not_asserted(self):
        chat = Mock(return_value={"message": {"content":
            '{"observations":["Carter blanc","Carter en métal","Moteur est fixé au carter",'
            '"Rotor en forme de disque"],'
            '"family":"pompe","uncertain":false}'}})
        photo = self.load_photo(chat)
        with _photo_fixture() as image:
            result = photo.observe_photo(image)
        self.assertEqual(result.observations, ["Carter blanc"])
        self.assertTrue(result.uncertain)

    def test_uniform_image_does_not_invent_equipment(self):
        chat = Mock()
        photo = self.load_photo(chat)
        with Image.new("RGB", (64, 64), "white") as image:
            result = photo.observe_photo(image)
        self.assertEqual(result.observations, [])
        self.assertEqual(result.family, "indetermine")
        self.assertTrue(result.uncertain)
        chat.assert_not_called()

    def test_repeated_and_diagnostic_claims_are_excluded(self):
        chat = Mock(return_value={"message": {"content":
            '{"observations":["Carter visible","Carter visible","Panne interne confirmée",'
            '"Bride circulaire"],"family":"pompe","uncertain":false}'}})
        photo = self.load_photo(chat)
        with _photo_fixture() as image:
            result = photo.observe_photo(image)
        self.assertEqual(result.observations, ["Carter visible", "Bride circulaire"])
        self.assertTrue(result.uncertain)

    def test_vlm_environment_overrides(self):
        with patch.dict("os.environ", {
            "VLM_MODEL": "moondream:1.8b",
            "VLM_TEMPERATURE": "0",
            "VLM_NUM_PREDICT": "150",
            "VLM_TIMEOUT": "37",
        }, clear=False):
            spec = importlib.util.spec_from_file_location("isolated_vlm_config", "vlm_config.py")
            config = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(config)
        self.assertEqual(config.VLM_MODEL, "moondream:1.8b")
        self.assertEqual(config.generation_options(), {"temperature": 0.0, "num_predict": 150})
        self.assertEqual(config.VLM_TIMEOUT, 37.0)

    def test_other_model_does_not_inherit_moondream_defaults(self):
        with patch.dict("os.environ", {"VLM_MODEL": "autre-vlm:latest"}, clear=True):
            spec = importlib.util.spec_from_file_location("isolated_other_vlm_config", "vlm_config.py")
            config = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(config)
        self.assertEqual(config.generation_options(), {})

    def test_qwen3_vl_instruct_defaults_to_384_generated_tokens(self):
        with patch.dict("os.environ", {
            "VLM_MODEL": "qwen3-vl:2b-instruct",
        }, clear=True):
            spec = importlib.util.spec_from_file_location("isolated_qwen_vlm_config", "vlm_config.py")
            config = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(config)
        self.assertEqual(config.generation_options(), {"temperature": 0.0, "num_predict": 384,
                                                        "num_ctx": 4096, "num_gpu": 0})

    def test_qwen3_vl_instruct_num_predict_can_be_overridden(self):
        with patch.dict("os.environ", {
            "VLM_MODEL": "qwen3-vl:2b-instruct",
            "VLM_NUM_PREDICT": "220",
        }, clear=True):
            spec = importlib.util.spec_from_file_location("isolated_qwen_override_config", "vlm_config.py")
            config = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(config)
        self.assertEqual(config.generation_options(), {"temperature": 0.0, "num_predict": 220,
                                                        "num_ctx": 4096, "num_gpu": 0})

    def load_photo(self, chat, response_error_type=None, model="moondream:1.8b", options=None):
        ingest = types.ModuleType("ingest")
        ingest.VLM_MODEL = "vlm-simule"
        config = types.ModuleType("vlm_config")
        config.VLM_MODEL = model
        config.VLM_TIMEOUT = 120.0
        config.VLM_IMAGE_MAX_SIDE = 1280
        config.VLM_KEEP_ALIVE = "0"
        config.generation_options = lambda: (
            options if options is not None else {"temperature": 0.0, "num_predict": 150}
        )
        ollama = types.ModuleType("ollama")
        ollama.Client = Mock(return_value=types.SimpleNamespace(chat=chat))
        ollama.ResponseError = response_error_type or type("ResponseError", (Exception,), {})
        with module_overrides({"ingest": ingest, "vlm_config": config, "ollama": ollama}):
            spec = importlib.util.spec_from_file_location("isolated_photo", "photo_analysis.py")
            photo = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(photo)
        return photo

    def load_agent(self):
        common = types.ModuleType("common")
        common.text_embed = common.text_store = common.clip_store = None
        common.get_clip_text = lambda: None
        with module_overrides({"common": common}):
            spec = importlib.util.spec_from_file_location("isolated_photo_agent", "agent.py")
            agent = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(agent)
        return agent

    def test_image_is_bounded_jpeg_without_mutating_input(self):
        photo = self.load_photo(Mock())
        photo.VLM_IMAGE_MAX_SIDE = 64
        with Image.new("RGBA", (200, 100), "white") as original:
            data = photo._image_bytes(original)
            self.assertEqual(original.size, (200, 100))
            with Image.open(BytesIO(data)) as encoded:
                self.assertEqual(encoded.format, "JPEG")
                self.assertEqual(encoded.size, (64, 32))
                self.assertEqual(encoded.mode, "RGB")

    def test_observation_in_memory(self):
        observations = ["Corps métallique circulaire", "Bride visible à l'avant"]
        chat = Mock(return_value=types.SimpleNamespace(message=types.SimpleNamespace(content=
            '{"observations":["Corps métallique circulaire","Bride visible à l\'avant"],'
            '"family":"pompe","uncertain":false}')))
        photo = self.load_photo(chat)
        result = photo.observe_photo(_photo_fixture())
        self.assertEqual(result.observations, observations)
        self.assertEqual(result.family, "indetermine")
        self.assertIsInstance(chat.call_args.kwargs["messages"][0]["images"][0], bytes)
        prompt = chat.call_args.kwargs["messages"][0]["content"]
        for required in ("observations", "family", "uncertain", "liste", "répète", "supposition"):
            self.assertIn(required, prompt)

    def test_explicit_empty_observations_remain_empty(self):
        chat = Mock(return_value={"message": {"content":
            '{"observations":[],"family":"indetermine","uncertain":true}'}})
        photo = self.load_photo(chat)
        result = photo.observe_photo(_photo_fixture())
        self.assertEqual(result.observations, [])

    def test_unverified_plate_transcription_is_not_returned(self):
        chat = Mock(return_value={"message": {"content":
            '{"observations":["Carter circulaire","Inscription WARMAN FOODM 021"],'
            '"family":"pompe","uncertain":false}'}})
        photo = self.load_photo(chat)
        result = photo.observe_photo(_photo_fixture())
        self.assertEqual(result.observations, ["Carter circulaire"])

    def test_missing_observations_uses_pydantic_default(self):
        chat = Mock(return_value={"message": {"content":
            '{"family":"pompe","uncertain":true}'}})
        photo = self.load_photo(chat)
        result = photo.observe_photo(_photo_fixture())
        self.assertEqual(result.observations, [])
        self.assertEqual(result.family, "indetermine")
        self.assertTrue(result.uncertain)

    def test_empty_content_with_thinking_does_not_create_observations(self):
        chat = Mock(return_value=types.SimpleNamespace(
            message=types.SimpleNamespace(content="", thinking="Corps métallique visible")))
        photo = self.load_photo(chat)
        self.assertIsNone(photo.observe_photo(_photo_fixture()))

    def test_model_and_timeout_are_configured(self):
        ollama_client = Mock(return_value=types.SimpleNamespace(
            chat=Mock(return_value={"message": {"content":
                '{"observations":[],"family":"indetermine","uncertain":true}'}})))
        config = types.ModuleType("vlm_config")
        config.VLM_MODEL = "moondream:1.8b"
        config.VLM_TIMEOUT = 37.0
        config.VLM_IMAGE_MAX_SIDE = 1280
        config.VLM_KEEP_ALIVE = "0"
        config.generation_options = lambda: {"temperature": 0.0, "num_predict": 150}
        ollama = types.ModuleType("ollama")
        ollama.Client = ollama_client
        with module_overrides({"vlm_config": config, "ollama": ollama}):
            spec = importlib.util.spec_from_file_location("isolated_photo_config", "photo_analysis.py")
            photo = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(photo)
            photo.observe_photo(_photo_fixture())
        ollama_client.assert_called_once_with(timeout=37.0)
        ollama_client.return_value.chat.assert_called_once()
        self.assertEqual(ollama_client.return_value.chat.call_args.kwargs["model"], "moondream:1.8b")
        self.assertEqual(ollama_client.return_value.chat.call_args.kwargs["keep_alive"], "0")

    def test_generation_options_are_sent(self):
        chat = Mock(return_value={"message": {"content":
            '{"observations":["Carter"],"family":"pompe","uncertain":false}'}})
        photo = self.load_photo(chat, model="qwen3-vl:2b-instruct", options={"num_predict": 384})
        photo.observe_photo(_photo_fixture())
        self.assertEqual(chat.call_args.kwargs["options"], {"num_predict": 384})

    def test_empty_response(self):
        photo = self.load_photo(Mock(return_value={"message": {"content": "  "}}))
        self.assertIsNone(photo.observe_photo(_photo_fixture()))

    def test_invalid_json(self):
        photo = self.load_photo(Mock(return_value={"message": {"content": "not-json"}}))
        self.assertIsNone(photo.observe_photo(_photo_fixture()))

    def test_truncated_json_is_rejected(self):
        response = types.SimpleNamespace(
            message=types.SimpleNamespace(
                content='{"observations":["Corps métallique visible',
                thinking="",),
            done_reason="length",
            eval_count=160,
        )
        photo = self.load_photo(Mock(return_value=response))
        self.assertIsNone(photo.observe_photo(_photo_fixture()))

    def test_invalid_schema(self):
        photo = self.load_photo(Mock(return_value={"message": {"content":
            '{"observations":"Carter","family":"pompe","uncertain":false}'}}))
        self.assertIsNone(photo.observe_photo(_photo_fixture()))

    def test_timeout_is_handled(self):
        photo = self.load_photo(Mock(side_effect=TimeoutError("secret detail")))
        self.assertIsNone(photo.observe_photo(_photo_fixture()))

    def test_vlm_unavailable(self):
        photo = self.load_photo(Mock(side_effect=RuntimeError("indisponible")))
        self.assertIsNone(photo.observe_photo(_photo_fixture()))

    def test_response_error_details_are_logged_without_image_payload(self):
        error_type = type("ResponseError", (Exception,), {})
        error = error_type("Ollama returned an error")
        error.status_code = 500
        base64_payload = "A" * 300
        error.error = f"runner failed: out of memory {base64_payload}"
        error.response = types.SimpleNamespace(text=f'{{"error":"runner failed: out of memory {base64_payload}"}}')
        photo = self.load_photo(Mock(side_effect=error), error_type)
        with self.assertLogs(photo.logger, level="ERROR") as captured:
            result = photo.observe_photo(_photo_fixture())
        output = "\n".join(captured.output)
        self.assertIsNone(result)
        self.assertIn("ResponseError", output)
        self.assertIn("code_http=500", output)
        self.assertIn("runner failed: out of memory", output)
        self.assertIn('{"error":"runner failed: out of memory [contenu base64 omis]"}', output)
        self.assertNotIn(base64_payload, output)

    def test_uncertain_requests_clarification(self):
        agent = self.load_agent()
        photo = types.ModuleType("photo_analysis")
        photo.observe_photo = Mock(return_value=VisualObservation(observations=["Carter"]))
        with module_overrides({"photo_analysis": photo}), patch.object(agent, "_search_text_scored") as search:
            result = agent.ask_photo(_photo_fixture())
        self.assertTrue(result.clarification_needed)
        self.assertEqual(result.uncertainty, "elevee")
        search.assert_not_called()

    def test_unavailable_vlm_requests_clarification(self):
        agent = self.load_agent()
        photo = types.ModuleType("photo_analysis")
        photo.observe_photo = Mock(return_value=None)
        with module_overrides({"photo_analysis": photo}):
            result = agent.ask_photo(_photo_fixture())
        self.assertTrue(result.clarification_needed)
        self.assertFalse(result.citations)

    def test_manual_description_bypasses_vlm_and_searches_without_family_filter(self):
        agent = self.load_agent()
        photo = types.ModuleType("photo_analysis")
        photo.observe_photo = Mock(side_effect=AssertionError("VLM ne doit pas être appelé"))
        from llama_index.core.schema import TextNode
        candidate = TextNode(text="Carter métallique. Inspection périodique du carter.",
                             metadata={"source": "manuel.pdf", "page": 2,
                                       "version": "1.0", "access": "public"})
        agent.llm = Mock()
        agent.llm.invoke.return_value = types.SimpleNamespace(
            content="DOCUMENTATION: Inspection périodique du carter. [S1]")
        with module_overrides({"photo_analysis": photo}), \
             patch.object(agent, "_search_text_scored", return_value=[(candidate, 0.9)]) as text_search, \
             patch.object(agent, "USE_CLIP", False), \
             patch.object(agent.rerank_module, "rerank_with_fallback", side_effect=lambda q, p, **kw: p), \
             patch.object(agent, "_answer_evidence", side_effect=lambda pairs, answer: (answer, pairs)):
            result = agent.ask_photo(_photo_fixture(), "Quel contrôle ?", "public",
                                     "Carter métallique avec dépôts visibles")
        photo.observe_photo.assert_not_called()
        self.assertIn("Carter métallique avec dépôts visibles", text_search.call_args.args[0])
        self.assertIsNone(text_search.call_args.kwargs["family"])
        self.assertEqual(result.citations[0].page, 2)
        self.assertIn("description manuelle", result.mode)
        self.assertEqual(result.visual_observations, ["Carter métallique avec dépôts visibles"])
        self.assertEqual(result.visual_family, "indetermine")

    def test_document_search_rrf_rerank_and_citations(self):
        agent = self.load_agent()
        photo = types.ModuleType("photo_analysis")
        photo.observe_photo = Mock(return_value=VisualObservation(
            observations=["Carter métallique"], family="pompe", uncertain=False))
        from llama_index.core.schema import TextNode
        a = TextNode(text="Autre information sur la pompe.", metadata={
            "source": "manuel.pdf", "version": "2.0", "page": 2,
            "path": "data/images/a.png", "type": "image", "access": "public", "family": "pompe"})
        b = TextNode(text="Inspection périodique du carter.", metadata={
            "source": "manuel.pdf", "version": "2.0", "page": 3,
            "type": "text", "access": "public", "family": "pompe"})
        agent.llm = Mock()
        agent.llm.invoke.return_value = types.SimpleNamespace(
            content="OBSERVATION VISUELLE: carter métallique.\nDOCUMENTATION: Inspection périodique du carter. [S1]")
        with module_overrides({"photo_analysis": photo}), \
             patch.object(agent, "_search_text_scored", return_value=[(a, 0.8), (b, 0.7)]) as text, \
             patch.object(agent, "_search_image_scored", return_value=[(b, None)]) as images, \
             patch.object(agent.rerank_module, "rerank_with_fallback", side_effect=lambda q, p, **kw: p) as rank, \
             patch.object(agent, "USE_CLIP", True):
            result = agent.ask_photo(_photo_fixture(), "Quelle inspection ?")
        text.assert_called_once()
        images.assert_called_once()
        rank.assert_called_once()
        self.assertEqual(result.citations[0].page, 3)
        self.assertEqual(result.citations[0].document, "manuel.pdf")
        self.assertEqual(result.visual_observations, ["Carter métallique"])
        self.assertEqual(result.uncertainty, "moyenne")

    def test_warman_unknown_reference_does_not_cite_p200_or_transformer(self):
        agent = self.load_agent()
        photo = types.ModuleType("photo_analysis")
        photo.observe_photo = Mock(return_value=VisualObservation(
            observations=["Pompe Warman visible"], family="pompe", uncertain=True))
        from llama_index.core.schema import TextNode
        p200 = TextNode(text="P-200 : débit nominal de 40 m3/h.", metadata={
            "source": "manuel_pompe_p200.pdf", "version": "1.0", "page": 1,
            "access": "public", "family": "pompe", "type": "text"})
        transformer = TextNode(text="Architecture Transformer, encodeur et décodeur.", metadata={
            "source": "testMain.pdf", "version": "1.0", "page": 3,
            "path": "data/images/transformer.png", "access": "public",
            "family": "general", "type": "image"})
        agent.llm = Mock()
        with module_overrides({"photo_analysis": photo}), \
             patch.object(agent, "_search_text_scored", return_value=[(p200, .9)]), \
             patch.object(agent, "_search_image_scored", return_value=[(transformer, None)]), \
             patch.object(agent, "USE_CLIP", True), \
             patch.object(agent.rerank_module, "rerank_with_fallback", side_effect=lambda q, p, **kw: p):
            result = agent.ask_photo(_photo_fixture(), "La référence exacte est inconnue.")
        self.assertFalse(result.clarification_needed)
        self.assertEqual(result.uncertainty, "elevee")
        self.assertEqual(result.citations, [])
        self.assertEqual(result.visual_observations, ["Pompe Warman visible"])
        self.assertIn("OBSERVATIONS VISUELLES (non confirmées par la documentation)", result.answer)
        self.assertIn("Pompe Warman visible", result.answer)
        self.assertIn("ne permet pas d'identifier précisément", result.answer)
        self.assertNotIn("Pouvez-vous préciser", result.answer)
        agent.llm.invoke.assert_not_called()

    def test_confirmed_p200_can_be_retrieved_and_cited(self):
        agent = self.load_agent()
        photo = types.ModuleType("photo_analysis")
        photo.observe_photo = Mock(return_value=VisualObservation(
            observations=["Pompe centrifuge"], family="pompe", uncertain=False))
        from llama_index.core.schema import TextNode
        p200 = TextNode(text="P-200. Débit nominal : 40 m³/h.", metadata={
            "source": "manuel_pompe_p200.pdf", "version": "1.0", "page": 1,
            "access": "public", "family": "pompe", "type": "text"})
        agent.llm = Mock()
        agent.llm.invoke.return_value = types.SimpleNamespace(
            content="DOCUMENTATION: Débit nominal : 40 m³/h. [S1]")
        with module_overrides({"photo_analysis": photo}), \
             patch.object(agent, "_search_text_scored", return_value=[(p200, .9)]), \
             patch.object(agent, "_search_image_scored", return_value=[]), \
             patch.object(agent, "USE_CLIP", False), \
             patch.object(agent.rerank_module, "rerank_with_fallback", side_effect=lambda q, p, **kw: p):
            result = agent.ask_photo(_photo_fixture(), "Quel est le débit nominal de la pompe P-200 ?")
        self.assertFalse(result.clarification_needed)
        self.assertEqual([(c.document, c.version, c.page) for c in result.citations],
                         [("manuel_pompe_p200.pdf", "1.0", 1)])
        self.assertIn("40 m³/h", result.answer)

    def test_vlm_model_guess_cannot_authorize_model_specific_manual(self):
        agent = self.load_agent()
        photo = types.ModuleType("photo_analysis")
        photo.observe_photo = Mock(return_value=VisualObservation(
            observations=["Inscription P-200 supposée"], family="pompe", uncertain=False))
        from llama_index.core.schema import TextNode
        p200 = TextNode(text="P-200 : débit nominal 40 m3/h.", metadata={
            "source": "manuel_pompe_p200.pdf", "version": "1.0", "page": 1,
            "access": "public", "family": "pompe", "type": "text"})
        agent.llm = Mock()
        with module_overrides({"photo_analysis": photo}), \
             patch.object(agent, "_search_text_scored", return_value=[(p200, .9)]), \
             patch.object(agent, "_search_image_scored", return_value=[]), \
             patch.object(agent, "USE_CLIP", False), \
             patch.object(agent.rerank_module, "rerank_with_fallback", side_effect=lambda q, p, **kw: p):
            result = agent.ask_photo(_photo_fixture(), "Peux-tu identifier la référence de cette pompe ?")
        self.assertTrue(result.clarification_needed)
        self.assertEqual(result.citations, [])
        agent.llm.invoke.assert_not_called()

    def test_photo_question_without_supporting_document_clarifies(self):
        agent = self.load_agent()
        photo = types.ModuleType("photo_analysis")
        photo.observe_photo = Mock(return_value=VisualObservation(
            observations=["Pompe centrifuge"], family="pompe", uncertain=False))
        from llama_index.core.schema import TextNode
        candidate = TextNode(text="Instructions de sécurité générales.", metadata={
            "source": "securite.pdf", "version": "1.0", "page": 1,
            "access": "public", "family": "pompe", "type": "text"})
        agent.llm = Mock()
        agent.llm.invoke.return_value = types.SimpleNamespace(
            content="DOCUMENTATION: INFORMATION_ABSENTE")
        with module_overrides({"photo_analysis": photo}), \
             patch.object(agent, "_search_text_scored", return_value=[(candidate, .9)]), \
             patch.object(agent, "_search_image_scored", return_value=[]), \
             patch.object(agent, "USE_CLIP", False), \
             patch.object(agent.rerank_module, "rerank_with_fallback", side_effect=lambda q, p, **kw: p):
            result = agent.ask_photo(_photo_fixture(), "Quelle est la pression de service ?")
        self.assertTrue(result.clarification_needed)
        self.assertEqual(result.citations, [])

    def test_image_search_filters_other_equipment_family(self):
        agent = self.load_agent()
        from llama_index.core.schema import TextNode
        pump_figure = TextNode(text="Pompe centrifuge.", metadata={
            "source": "pompe.pdf", "page": 1, "access": "public", "family": "pompe", "type": "image"})
        transformer_figure = TextNode(text="Architecture Transformer.", metadata={
            "source": "testMain.pdf", "page": 3, "access": "public", "family": "general", "type": "image"})
        agent.text_embed = types.SimpleNamespace(get_query_embedding=lambda q: [0.1] * 1024)
        agent.clip_store = object()
        agent.get_clip_text = lambda: types.SimpleNamespace(encode=lambda q: [0.1] * 512)
        with patch.object(agent, "_query", side_effect=[
                [(pump_figure, .8), (transformer_figure, .9)],
                [(transformer_figure, .99), (pump_figure, .5)]
        ]):
            result = agent._search_image_scored("figure pompe", "public", family="pompe")
        self.assertTrue(result)
        self.assertTrue(all(n.metadata["family"] == "pompe" for n, _ in result))

    def test_photo_search_requires_explicit_access_and_matching_family(self):
        agent = self.load_agent()
        from llama_index.core.schema import TextNode
        def node(source, **metadata):
            return TextNode(text="Figure", metadata={"source": source, "page": 1, **metadata})
        public = node("a.pdf", access="public", family="pompe")
        restricted = node("b.pdf", access="responsable", family="pompe")
        unknown = node("c.pdf", family="pompe")
        other = node("d.pdf", access="public", family="compresseur")
        with patch.object(agent.common, "encode_photo", return_value=[0.1] * 512, create=True), \
             patch.object(agent, "_query", return_value=[(n, .9) for n in (public, restricted, unknown, other)]):
            result = agent._search_photo_scored(_photo_fixture(), "public", family="pompe")
        self.assertEqual([n.metadata["source"] for n, _ in result], ["a.pdf"])

    def test_visual_description_alone_cannot_support_documentary_claim(self):
        agent = self.load_agent()
        photo = types.ModuleType("photo_analysis")
        photo.observe_photo = Mock(return_value=VisualObservation(
            observations=["Pompe centrifuge"], family="pompe", uncertain=False))
        from llama_index.core.schema import TextNode
        figure = TextNode(text="Pression de service : 8 bar.", metadata={
            "source": "figure.pdf", "page": 1, "access": "public", "family": "pompe", "type": "image"})
        agent.llm = Mock()
        agent.llm.invoke.return_value = types.SimpleNamespace(content="DOCUMENTATION: Pression de service : 8 bar. [S1]")
        with module_overrides({"photo_analysis": photo}), \
             patch.object(agent, "_search_text_scored", return_value=[(figure, .9)]), \
             patch.object(agent, "USE_CLIP", False), \
             patch.object(agent.rerank_module, "rerank_with_fallback", side_effect=lambda q, p, **kw: p):
            result = agent.ask_photo(_photo_fixture(), "Quelle pression de service ?")
        self.assertTrue(result.clarification_needed)
        self.assertFalse(result.citations)


if __name__ == "__main__":
    unittest.main()
