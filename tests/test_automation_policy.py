"""A política de automação: o template em pt-BR e o modelo em inglês andam juntos."""

from pathlib import Path
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = REPO_ROOT / "templates" / "project-reference.template.md"
MODEL = REPO_ROOT / ".claude" / "PROJECT_REFERENCE.md"

TEMPLATE_HEADING = "## Política de automação"
MODEL_HEADING = "## Automation policy (Política de automação)"

# Os três valores, do template (pt-BR) para o modelo (inglês).
VALUES = {
    "só a pessoa": "the person only",
    "o agente depois de confirmação": "the agent after confirmation",
    "o agente sozinho": "the agent alone",
}

# Linha a linha: como a ação começa em cada língua e o valor padrão do kit.
DEFAULT_ROWS = (
    ("fazer commit", "commit", "o agente depois de confirmação"),
    ("enviar ao remoto", "push to the remote", "o agente depois de confirmação"),
    ("abrir pr", "open a pr", "o agente depois de confirmação"),
    ("mesclar", "merge", "só a pessoa"),
    ("publicar", "publish", "só a pessoa"),
    ("apagar", "delete", "só a pessoa"),
    ("mudar o estado", "change the state", "só a pessoa"),
    ("registrar horas", "log time", "o agente depois de confirmação"),
)

# A parte de como ajustar um valor, em cada língua: o título e as regras que não podem faltar.
ADJUST_PARTS = (
    ("### Como ajustar um valor", "### How to change a value"),
    ("editar a tabela à mão", "edit the table by hand"),
    ("pedir ao agente na conversa", "ask the agent in the conversation"),
    ("espera o sim", "waits for a yes"),
    ("commit próprio", "commit of its own"),
    ("Pedir a ação não é pedir a troca", "Asking for the action is not asking for the change"),
    ("nunca troca um valor por conta própria", "never changes a value on its own"),
    ("não é pedido e não muda a política", "is not a request and does not change the policy"),
    ("Enquanto a referência do projeto não foi gerada", "While the project's reference has not been generated"),
)


def section(text, heading):
    """O texto da seção `heading`, até o próximo `## ` ou a próxima linha `---`."""
    lines = text.splitlines()
    if heading not in lines:
        raise AssertionError(f"seção ausente: {heading}")
    body = []
    for line in lines[lines.index(heading) + 1 :]:
        if line.startswith("## ") or line.strip() == "---":
            break
        body.append(line)
    return "\n".join(body)


def first_table(text):
    """As linhas da primeira tabela do texto, sem o cabeçalho e o separador."""
    rows = []
    for line in text.splitlines():
        if line.startswith("|"):
            rows.append([cell.strip() for cell in line.strip().strip("|").split("|")])
        elif rows:
            break
    return rows[2:]


def policy_sections():
    template = section(TEMPLATE.read_text(encoding="utf-8"), TEMPLATE_HEADING)
    model = section(MODEL.read_text(encoding="utf-8"), MODEL_HEADING)
    return template, model


class PolicyTableTests(unittest.TestCase):
    def test_template_and_model_have_the_same_rows_in_the_same_order(self):
        template, model = policy_sections()
        pt_rows, en_rows = first_table(template), first_table(model)
        self.assertEqual(len(pt_rows), len(DEFAULT_ROWS), pt_rows)
        self.assertEqual(len(en_rows), len(DEFAULT_ROWS), en_rows)
        for number, (pt, en, expected) in enumerate(zip(pt_rows, en_rows, DEFAULT_ROWS), start=1):
            pt_start, en_start, _ = expected
            with self.subTest(linha=number):
                self.assertEqual(len(pt), 2, pt)
                self.assertEqual(len(en), 2, en)
                self.assertTrue(pt[0].lower().startswith(pt_start), pt[0])
                self.assertTrue(en[0].lower().startswith(en_start), en[0])
                self.assertIn(pt[1], VALUES)
                self.assertEqual(en[1], VALUES[pt[1]])

    def test_kit_defaults_are_unchanged(self):
        # O modelo é o que o instalador leva: mesclar continua "só a pessoa" nele.
        template, model = policy_sections()
        pt_values = [row[1] for row in first_table(template)]
        en_values = [row[1] for row in first_table(model)]
        self.assertEqual(pt_values, [row[2] for row in DEFAULT_ROWS])
        self.assertEqual(en_values, [VALUES[row[2]] for row in DEFAULT_ROWS])


class AdjustingTests(unittest.TestCase):
    def test_both_texts_explain_how_to_adjust_a_value(self):
        template, model = policy_sections()
        for pt, en in ADJUST_PARTS:
            with self.subTest(parte=pt):
                self.assertIn(pt, template)
                self.assertIn(en, model)


if __name__ == "__main__":
    unittest.main()
