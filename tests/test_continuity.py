import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / '.agents/skills'
STAGES = ('idea', 'spec', 'design', 'architecture', 'plan', 'build', 'verify', 'release')


def read(path):
    return path.read_text(encoding='utf-8')


class ContinuityInstructionTests(unittest.TestCase):
    def test_normal_work_continues_after_stage(self):
        text = read(SKILLS / 'factory-entry/SKILL.md')
        self.assertIn('Continue authorized work until the completion criteria pass', text)
        self.assertIn('checkable completion criteria', text)

    def test_removed_overlapping_skills_stay_removed(self):
        removed = (
            'factory-autonomous', 'factory-preferences', 'factory-eval',
            'factory-project-start', 'factory-recover', 'factory-route',
            'factory-visual-review', 'audit-visual', 'factory-security', 'audit-taste'
        )
        for name in removed:
            self.assertFalse((SKILLS / name).exists(), name)
        self.assertIn('~/.pi/agent/preferences/index.md', read(SKILLS / 'factory-taste/SKILL.md'))
        self.assertIn('approval or permission boundary', read(SKILLS / 'factory-learn/SKILL.md'))

    def test_failure_has_safe_recovery(self):
        text = read(SKILLS / 'factory-entry/SKILL.md')
        self.assertIn('Try another safe approach within scope', text)
        self.assertIn('Do not repeat unsafe external effects', text)
        self.assertIn('two attempts', text)

    def test_authorization_boundary_is_preserved(self):
        text = read(ROOT / 'AGENTS.md')
        self.assertIn('required authorization', text)
        self.assertIn('Never bypass safety gates or expand scope', text)

    def test_no_skill_shadows_an_extension_command(self):
        commands = {'factory', 'factory-status'}
        for path in SKILLS.glob('*/SKILL.md'):
            self.assertNotIn(path.parent.name, commands, f'{path.parent.name} shadows /{path.parent.name}')

    def test_single_entry_skill_restores_state(self):
        text = read(SKILLS / 'factory-entry/SKILL.md')
        self.assertIn('.factory/entry.json', text)
        self.assertIn('restore the saved goal', text)
        self.assertIn('Do not start a new goal when a saved goal exists', text)

    def test_every_stage_skill_names_its_audit(self):
        for stage in STAGES:
            audit = f'audit-{stage}'
            text = read(SKILLS / f'factory-{stage}/SKILL.md')
            self.assertIn(audit, text, f'factory-{stage} does not name {audit}')

    def test_every_audit_defines_the_verdict_contract(self):
        audits = list(SKILLS.glob('audit-*/SKILL.md'))
        self.assertEqual(len(audits), 8)
        for path in audits:
            text = read(path)
            self.assertIn('PASS: evidence', text, path)
            self.assertIn('REVISE: findings', text, path)
            self.assertIn('BLOCKED: reason', text, path)

    def test_stage_skills_do_not_advance_without_pass(self):
        for stage in ('idea', 'spec', 'design', 'architecture', 'plan', 'build', 'verify'):
            text = read(SKILLS / f'factory-{stage}/SKILL.md')
            self.assertRegex(text, r'Advance only after `PASS', f'factory-{stage}')

    def test_artifacts_have_a_default_contract(self):
        text = read(ROOT / 'AGENTS.md')
        for value in ('docs/factory/spec.md', 'docs/factory/plan.md', '.factory/state.json'):
            self.assertIn(value, text)

    def test_release_requires_security_state_and_untangle_evidence(self):
        audit_text = read(SKILLS / 'audit-release/SKILL.md')
        release_text = read(SKILLS / 'factory-release/SKILL.md')
        self.assertIn('security and privacy evidence', audit_text)
        self.assertIn('Security and privacy risks', release_text)
        self.assertIn('factory-state-gate', release_text)
        self.assertIn('untangle', release_text)

    def test_no_stray_semicolons_in_stage_skills(self):
        for path in SKILLS.glob('factory-*/SKILL.md'):
            body = read(path).split('---', 2)[2]
            self.assertNotIn(';', body, path)

    def test_all_factory_skills_pass_ste_linter(self):
        files = sorted(
            [str(p) for p in SKILLS.glob('*/SKILL.md') if p.parent.name != 'asd-ste100']
            + [str(p) for p in SKILLS.glob('*/references/*.md') if p.parent.parent.name != 'asd-ste100']
        )
        linter = SKILLS / 'asd-ste100/scripts/ste-lint.py'
        res = subprocess.run([sys.executable, str(linter), *files], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn('0 violations', res.stdout)

    def test_runtime_adapter_documented(self):
        text = read(ROOT / 'docs/runtime-adapters.md')
        for value in ('run_text', 'confirmed', 'Codex', 'Claude'):
            self.assertIn(value, text)


if __name__ == '__main__':
    unittest.main()
