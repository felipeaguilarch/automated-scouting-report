"""Phase 06 — report/text_engine.py. Skipped until generate_text is implemented.

Uses hand-built fake profiles (core/fakes.py), so you can build the text engine
before percentiles or build_profile exist.

Some tests lean on the example rules in config/text_rules.yaml
(deep_progressor, aerial_liability). If you rename those, update the tests.
"""

import re

from core.fakes import fake_profile
from report.text_engine import generate_text


def _families(cfg, text):
    by_id = {r.id: r for r in cfg.text_rules}
    return [by_id[i].family for i in text.rule_ids]


def _sentences(text):
    return [*text.style, *text.strengths, *text.risks, *text.fit]


def test_rule_fires_when_condition_met(cfg):
    p = fake_profile(cfg, "CM", default_pct=50,
                     percentiles={"progressive_passes": 92, "progressive_carries": 30})
    assert "deep_progressor" in generate_text(p, cfg).rule_ids


def test_position_filter(cfg):
    p = fake_profile(cfg, "AM", default_pct=50,
                     percentiles={"progressive_passes": 92, "progressive_carries": 30})
    assert "deep_progressor" not in generate_text(p, cfg).rule_ids


def test_always_at_least_one_risk(cfg):
    p = fake_profile(cfg, "CM", default_pct=92)          # nothing below par
    assert len(generate_text(p, cfg).risks) >= 1


def test_deterministic(cfg):
    p = fake_profile(cfg, "CB", seed=4)
    assert generate_text(p, cfg) == generate_text(p, cfg)


def test_limits_respected(cfg):
    limits = cfg.report.text_limits
    for seed in range(8):
        t = generate_text(fake_profile(cfg, "CF", seed=seed), cfg)
        assert len(t.style) <= limits["style"] and len(t.strengths) <= limits["strengths"]
        assert len(t.risks) <= limits["risks"] and len(t.fit) <= limits["fit"]


def test_one_sentence_per_family(cfg):
    for seed in range(8):
        fams = _families(cfg, generate_text(fake_profile(cfg, "CB", seed=seed), cfg))
        assert len(fams) == len(set(fams))


def test_sentences_are_clean(cfg):
    for seed in range(8):
        for s in _sentences(generate_text(fake_profile(cfg, "DM", seed=seed), cfg)):
            assert not re.search(r"[{}]|\bnan\b|\bNone\b", s), s
            assert s[0].isupper(), s


def test_withheld_percentiles_fire_no_rules(cfg):
    t = generate_text(fake_profile(cfg, "CB", withheld=True), cfg)
    assert t.rule_ids == ()
