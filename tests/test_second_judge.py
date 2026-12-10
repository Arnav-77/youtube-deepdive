"""evaluation/second_judge: pure parts only. No model call, no file written."""

from pathlib import Path

from evaluation.second_judge import TEMPLATE, parse_reply, render_prompt, rubric_text

ROOT = Path(__file__).resolve().parent.parent


def test_rubric_is_copied_from_grounding_md_without_the_refusal_rules():
    rubric = rubric_text((ROOT / "docs" / "grounding.md").read_text(encoding="utf-8"))
    assert rubric.startswith("## Judged against")
    assert "## Labels for a segment" in rubric and "Refusal" not in rubric


def test_render_prompt_is_single_pass():
    p = render_prompt("RUBRIC", "Q?", "A claim [1].", [(1, "text with {question} and {segment}")])
    assert "text with {question} and {segment}" in p
    assert p.count("Q?") == 1 and "<excerpt n=1>" in p


def test_render_prompt_for_an_uncited_segment():
    assert "cites nothing" in render_prompt("R", "Q", "uncited claim", [])


def test_prompt_template_carries_no_first_judge_label():
    # the only inputs are rubric, question, segment and excerpts
    for word in ("claude", "first judge", "ai judge", "agent"):
        assert word not in TEMPLATE.lower()


def test_parse_reply():
    assert parse_reply('{"label": "supported", "reason": "stated in [1]"}') == ("supported", "stated in [1]")
    assert parse_reply('```json\n{"label": "Partly supported", "reason": "x"}\n```')[0] == "partly"
    assert parse_reply('{"label": "maybe", "reason": "x"}')[0] is None
    assert parse_reply("no json here") == (None, "no JSON in reply")
    assert parse_reply("{not json}")[0] is None
