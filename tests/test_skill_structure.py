from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

from scripts.build_codex_marketplace import build_codex_marketplace
from scripts.render_opencode import parse_skill_frontmatter
from tests.build_cache import shared_artifact


ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "expskill"
SKILLS = PLUGIN / "content" / "skills"
ADAPTERS = PLUGIN / "codex" / "skill-adapters"
MANIFESTS = (
    ".codex-plugin/plugin.json",
    "antigravity/plugin.json",
    "claude/.claude-plugin/plugin.json",
    "hermes/plugin.json",
    "hermes/plugin.yaml",
    "opencode/package.json",
)
SKILL_NAMES = ["autonomous-run", "book-to-vault", "grill-me", "proposals", "roast", "roast-loop", "unslop"]


def _files(root: Path) -> list[str]:
    return sorted(
        path.relative_to(root).as_posix() for path in root.rglob("*") if not path.is_dir()
    )


def _skill_tokens(contents: str) -> set[str]:
    contents = contents.replace('"$schema"', "")
    return set(re.findall(r"\$(?:expskill:)?([a-z][a-z0-9-]*)", contents))


def _missing_links(skill: Path) -> list[str]:
    contents = skill.read_text(encoding="utf-8")
    links = re.findall(r"\]\(([^)\s]+)\)", contents)
    links += re.findall(r"(?:\.\./)+[\w./-]*\w", contents)
    relative = {
        link.split("#", 1)[0] for link in links if not re.match(r"[a-z]+:|#", link)
    }
    return sorted(link for link in relative if not (skill.parent / link).is_file())


class SkillStructureTests(unittest.TestCase):
    def test_every_skill_is_one_entrypoint_with_one_codex_adapter(self) -> None:
        self.assertEqual(sorted(path.name for path in SKILLS.iterdir()), SKILL_NAMES)
        self.assertEqual(sorted(path.name for path in ADAPTERS.iterdir()), SKILL_NAMES)
        for name in SKILL_NAMES:
            with self.subTest(skill=name):
                self.assertEqual(_files(SKILLS / name), ["SKILL.md"])
                self.assertEqual(_files(ADAPTERS / name), ["agents/openai.yaml"])
                adapter = (ADAPTERS / name / "agents/openai.yaml").read_text(encoding="utf-8")
                self.assertIn(name, _skill_tokens(adapter))
                self.assertIn("allow_implicit_invocation: false", adapter)
                contents = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")
                frontmatter = parse_skill_frontmatter(contents, name)
                self.assertEqual(set(frontmatter), {"name", "description"})
                self.assertEqual(frontmatter["name"], name)
                self.assertTrue(20 <= len(frontmatter["description"]) <= 160)
                if name != "unslop":
                    self.assertIn(name, _skill_tokens(frontmatter["description"]))
                self.assertNotIn("references/", contents)
                lines = contents.splitlines()
                body = lines[lines.index("---", 1) + 1 :]
                self.assertTrue(any(line.strip() for line in body))
                self.assertLess(len(body), 500)

    def test_every_skill_link_and_token_resolves(self) -> None:
        for name in SKILL_NAMES:
            with self.subTest(skill=name):
                self.assertEqual(_missing_links(SKILLS / name / "SKILL.md"), [])
        sources = [SKILLS / name / "SKILL.md" for name in SKILL_NAMES]
        sources += [ADAPTERS / name / "agents/openai.yaml" for name in SKILL_NAMES]
        sources += [PLUGIN / relative for relative in MANIFESTS]
        for source in sources:
            with self.subTest(source=source.relative_to(PLUGIN).as_posix()):
                tokens = _skill_tokens(source.read_text(encoding="utf-8"))
                self.assertEqual(tokens - set(SKILL_NAMES), set())

    def test_host_builds_carry_every_skill_byte_for_byte_with_working_links(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            packages = {
                host: shared_artifact(host)
                for host in ("antigravity", "claude", "hermes", "opencode")
            }
            packages["codex"] = build_codex_marketplace(ROOT, Path(temporary) / "marketplace")
            for host, package in packages.items():
                with self.subTest(host=host):
                    built = sorted(package.rglob("skills/*/SKILL.md"))
                    self.assertEqual([path.parent.name for path in built], SKILL_NAMES)
                    for path in built:
                        source = SKILLS / path.parent.name / "SKILL.md"
                        self.assertEqual(path.read_bytes(), source.read_bytes(), path)
                        self.assertEqual(_missing_links(path), [], path)


if __name__ == "__main__":
    unittest.main()
