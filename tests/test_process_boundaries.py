"""Os limites que pedem a palavra da pessoa continuam escritos nos processos, sem ordem em maiúsculas."""

from pathlib import Path
import re
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]

# O processo, o título da seção e as frases que ela tem de ter. Mudar uma destas frases é
# mudar o limite: mude o texto e este teste juntos.
BOUNDARIES = (
    (
        "processes/integrar.md",
        "## Modo de operação: interativo (detectar → plano → aplicar)",
        ("Antes de gravar qualquer arquivo, apresente o plano e espere a confirmação explícita do usuário.",),
    ),
    (
        "processes/simbiose.md",
        "## Criar um projeto novo",
        (
            "Antes de gerar qualquer coisa, confirme com o usuário todas as escolhas (stack, nome, local) e mostre o plano.",
            "Num diretório que não está vazio, gere só com a confirmação explícita dele",
        ),
    ),
    (
        "processes/full-setup.md",
        "## Regras do setup",
        (
            "Configure só as integrações declaradas pelo projeto ou confirmadas pelo usuário.",
            "Pergunte ao usuário antes de instalar qualquer ferramenta do sistema",
        ),
    ),
    (
        "processes/spec-builder.md",
        "## Regras da especificação",
        (
            "Não comece a implementar",
            "Não leve a spec para o plano antes da revisão fria (Etapa 13)",
        ),
    ),
)


def section(text, heading):
    """O texto da seção `heading`, até o próximo título de nível 2."""
    lines = text.splitlines()
    if heading not in lines:
        raise AssertionError(f"seção ausente: {heading}")
    body = []
    for line in lines[lines.index(heading) + 1 :]:
        if line.startswith("## "):
            break
        body.append(line)
    return "\n".join(body).replace("**", "")


class ProcessBoundaryTests(unittest.TestCase):
    def test_each_process_keeps_its_boundaries(self):
        for name, heading, sentences in BOUNDARIES:
            body = section((REPO_ROOT / name).read_text(encoding="utf-8"), heading)
            for sentence in sentences:
                with self.subTest(processo=name, frase=sentence):
                    self.assertIn(sentence, body)

    def test_boundaries_have_no_order_in_capitals(self):
        for name, heading, _ in BOUNDARIES:
            body = section((REPO_ROOT / name).read_text(encoding="utf-8"), heading)
            with self.subTest(processo=name):
                self.assertEqual(re.findall(r"\b(?:NUNCA|SEMPRE|NÃO|APENAS|TODAS|TODOS|PLANO|IMPORTANTE|OBRIGATÓRI[AO])\b", body), [])

    def test_no_process_has_a_hard_gate_block(self):
        paths = sorted((REPO_ROOT / "processes").glob("*.md"))
        self.assertTrue(paths)
        found = [path.name for path in paths if re.search(r"hard[- ]gate", path.read_text(encoding="utf-8"), re.IGNORECASE)]
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
