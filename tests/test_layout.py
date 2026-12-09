"""The template and PDF plumbing. These pass now and should keep passing."""

import pytest
from pypdf import PdfReader

from core.fakes import fake_profile
from core.models import ReportText
from data.aggregate_profile import build_bio
from report import charts
from report.layout import render_html, write_html
from report.pdf import find_browser, html_to_pdf
from report.pipeline import CHARTS, build_context, generate_report
from report.plotting import apply_style, fig_to_svg


def test_skeleton_report_renders(mock, cfg, tmp_path):
    pid = mock.player_seasons().query("season == @cfg.season and minutes > 1500").iloc[0]["player_id"]
    result = generate_report(mock, cfg, player_id=pid, out_dir=tmp_path, pdf=False)
    html = result.html_path.read_text(encoding="utf-8")
    assert result.bio.name in html
    assert "MOCK DATA" in html


def test_full_profile_branches_render(mock, cfg):
    """Every 'data present' branch of the template, before any stub exists."""
    apply_style()
    profile = fake_profile(cfg, "CB", with_space=True)
    svgs = {"availability": fig_to_svg(charts.availability_strip(profile, cfg))}
    text = ReportText(style=("Plays it long.",), strengths=("Strong in the air.",),
                      risks=("Slow on the turn.",), fit=("Suits a back three.",), rule_ids=("x",))
    pending = {n: "TODO(test)" for n, _ in CHARTS if n != "availability"}
    html = render_html(build_context(profile.bio, profile, svgs, text, pending, cfg, mock), cfg)
    for expected in ("Jonas Lindqvist", "Strong in the air.", "Suits a back three.", "n=142", "<svg"):
        assert expected in html


def test_withheld_percentiles_are_flagged(mock, cfg):
    profile = fake_profile(cfg, "DM", withheld=True)
    html = render_html(build_context(profile.bio, profile, {}, None, {}, cfg, mock), cfg)
    assert "Percentiles withheld" in html


def test_example_chart_returns_svg(cfg):
    apply_style()
    svg = fig_to_svg(charts.availability_strip(fake_profile(cfg), cfg))
    assert svg.startswith("<svg") and 'width="' not in svg[:200]


def test_bio_age_is_computed_at_mid_season(mock, cfg):
    row = mock.player_seasons().iloc[0]
    bio = build_bio(row["player_id"], row["season"], mock)
    assert bio.age is None or 16 <= bio.age <= 40


@pytest.mark.skipif(find_browser() is None, reason="no Edge/Chrome available")
def test_pdf_is_two_a4_pages(mock, cfg, tmp_path):
    profile = fake_profile(cfg)
    html = render_html(build_context(profile.bio, profile, {}, None, {}, cfg, mock), cfg)
    pdf = html_to_pdf(write_html(html, tmp_path / "r.html"), tmp_path / "r.pdf", cfg.pdf)
    reader = PdfReader(pdf)
    assert len(reader.pages) == 2
    box = reader.pages[0].mediabox
    assert abs(float(box.width) - 595) < 2 and abs(float(box.height) - 842) < 2
